#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 GlintAir Contributors
"""
Quantitative CIE DE2000 color-probe evaluator for 3D photomatch LookDev.
Implements exact Sharma, Wu & Dalal (2005) CIEDE2000 with startup Table-1
self-verification, inner-60% clean median RGB sampling, noisy-box (`suspect`)
flagging, and optional CI threshold gating (`--max-de 5.0`).
"""

import argparse
import json
import math
import os
import sys
from PIL import Image

from barrel_register import compute_inverse_affine_render_to_photo, make_egrid_mapper


def hex_to_rgb(h):
    h = h.lstrip("#")
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def rgb_to_hex(rgb):
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, int(round(rgb[0])))),
        max(0, min(255, int(round(rgb[1])))),
        max(0, min(255, int(round(rgb[2])))),
    )


def srgb_to_linear(c):
    v = c / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def srgb_luma(rgb):
    return (0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]) / 255.0


def srgb_to_lab(rgb):
    r = srgb_to_linear(rgb[0])
    g = srgb_to_linear(rgb[1])
    b = srgb_to_linear(rgb[2])
    x = r * 0.4124564 + g * 0.3575761 + b * 0.1804375
    y = r * 0.2126729 + g * 0.7151522 + b * 0.0721750
    z = r * 0.0193339 + g * 0.1191920 + b * 0.9503041
    xn, yn, zn = 0.95047, 1.00000, 1.08883

    def f(t):
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)

    fx, fy, fz = f(x / xn), f(y / yn), f(z / zn)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b_lab = 200.0 * (fy - fz)
    return (L, a, b_lab)


def ciede2000_lab(lab1, lab2):
    """Exact Sharma, Wu & Dalal (2005) CIEDE2000 color difference in CIE Lab."""
    L1, a1, b1 = lab1
    L2, a2, b2 = lab2

    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    C_bar = 0.5 * (C1 + C2)
    C_bar7 = C_bar**7
    G = 0.5 * (1.0 - math.sqrt(C_bar7 / (C_bar7 + 25.0**7)))

    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2
    C1p = math.hypot(a1p, b1)
    C2p = math.hypot(a2p, b2)

    def hp_fn(ap, bp):
        if abs(ap) < 1e-12 and abs(bp) < 1e-12:
            return 0.0
        deg = math.degrees(math.atan2(bp, ap))
        return deg + 360.0 if deg < 0.0 else deg

    h1p = hp_fn(a1p, b1)
    h2p = hp_fn(a2p, b2)
    dLp = L2 - L1
    dCp = C2p - C1p

    if C1p * C2p == 0.0:
        dhp = 0.0
    else:
        diff = h2p - h1p
        if abs(diff) <= 180.0:
            dhp = diff
        elif diff > 180.0:
            dhp = diff - 360.0
        else:
            dhp = diff + 360.0

    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp * 0.5))
    Lp_bar = 0.5 * (L1 + L2)
    Cp_bar = 0.5 * (C1p + C2p)

    if C1p * C2p == 0.0:
        hp_bar = h1p + h2p
    else:
        if abs(h1p - h2p) <= 180.0:
            hp_bar = 0.5 * (h1p + h2p)
        elif (h1p + h2p) < 360.0:
            hp_bar = 0.5 * (h1p + h2p + 360.0)
        else:
            hp_bar = 0.5 * (h1p + h2p - 360.0)

    T = (
        1.0
        - 0.17 * math.cos(math.radians(hp_bar - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * hp_bar))
        + 0.32 * math.cos(math.radians(3.0 * hp_bar + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * hp_bar - 63.0))
    )
    d_theta = 30.0 * math.exp(-(((hp_bar - 275.0) / 25.0) ** 2))
    Cp_bar7 = Cp_bar**7
    RC = 2.0 * math.sqrt(Cp_bar7 / (Cp_bar7 + 25.0**7))
    Lp_m50_sq = (Lp_bar - 50.0) ** 2
    SL = 1.0 + (0.015 * Lp_m50_sq) / math.sqrt(20.0 + Lp_m50_sq)
    SC = 1.0 + 0.045 * Cp_bar
    SH = 1.0 + 0.015 * Cp_bar * T
    RT = -math.sin(math.radians(2.0 * d_theta)) * RC

    termL = dLp / SL
    termC = dCp / SC
    termH = dHp / SH
    return math.sqrt(termL**2 + termC**2 + termH**2 + RT * termC * termH)


def ciede2000(rgb1, rgb2):
    return ciede2000_lab(srgb_to_lab(rgb1), srgb_to_lab(rgb2))


def verify_ciede2000_reference():
    """Startup assertions against Sharma (2005) Table 1 reference pairs."""
    d1 = ciede2000_lab((50.0, 2.6772, -79.7751), (50.0, 0.0, -82.7485))
    assert abs(d1 - 2.0425) <= 0.0005, f"CIEDE2000 ref1 failed: got {d1:.6f}"
    d2 = ciede2000_lab((50.0, 2.5, 0.0), (73.0, 25.0, -18.0))
    assert abs(d2 - 27.1492) <= 0.0005, f"CIEDE2000 ref2 failed: got {d2:.6f}"
    return d1, d2


def lab_hue_diff_deg(rgb1, rgb2):
    _, a1, b1 = srgb_to_lab(rgb1)
    _, a2, b2 = srgb_to_lab(rgb2)
    if math.hypot(a1, b1) < 12.0 or math.hypot(a2, b2) < 12.0:
        return None
    h1 = math.degrees(math.atan2(b1, a1)) % 360.0
    h2 = math.degrees(math.atan2(b2, a2)) % 360.0
    d = abs(h1 - h2)
    return min(d, 360.0 - d)


def inner_60_range(rng):
    lo, hi = float(rng[0]), float(rng[1])
    mid = 0.5 * (lo + hi)
    half = 0.30 * abs(hi - lo)
    return (mid - half, mid + half)


def sample_box(im, render_pt, x_range, zn_range, target_rgb=None, use_inner_60=True):
    xr = inner_60_range(x_range) if use_inner_60 else x_range
    zr = inner_60_range(zn_range) if use_inner_60 else zn_range
    pts = [
        render_pt(xr[0], zr[0]),
        render_pt(xr[1], zr[0]),
        render_pt(xr[0], zr[1]),
        render_pt(xr[1], zr[1]),
    ]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0 = max(0, min(im.width - 1, int(round(min(xs)))))
    x1 = max(x0 + 1, min(im.width, int(round(max(xs)))))
    y0 = max(0, min(im.height - 1, int(round(min(ys)))))
    y1 = max(y0 + 1, min(im.height, int(round(max(ys)))))
    px = im.load()
    samples = [px[x, y] for y in range(y0, y1) for x in range(x0, x1)]
    rs = sorted(s[0] for s in samples)
    gs = sorted(s[1] for s in samples)
    bs = sorted(s[2] for s in samples)
    mid = len(samples) // 2
    med = (rs[mid], gs[mid], bs[mid])
    lumas = [srgb_luma(s) for s in samples]
    mean_l = sum(lumas) / len(lumas)
    sd = math.sqrt(sum((l - mean_l) ** 2 for l in lumas) / len(lumas))
    hdiff = lab_hue_diff_deg(med, target_rgb) if target_rgb is not None else None
    reasons = []
    if sd > 0.03:
        reasons.append(f"stddev_luma={sd:.4f}>0.03")
    if hdiff is not None and hdiff > 25.0:
        reasons.append(f"hue_diff={hdiff:.1f}deg>25deg")
    return {
        "rgb": med,
        "hex": rgb_to_hex(med),
        "srgb_luma": round(srgb_luma(med), 4),
        "stddev_luma": round(sd, 4),
        "hue_diff_deg": round(hdiff, 1) if hdiff is not None else None,
        "suspect": len(reasons) > 0,
        "suspect_reasons": reasons,
        "px_box": [x0, y0, x1, y1],
        "n_pixels": len(samples),
    }


def main():
    d1, d2 = verify_ciede2000_reference()
    p = argparse.ArgumentParser(
        description="Evaluate Sharma (2005) CIEDE2000 color probes on 3D renders."
    )
    p.add_argument("--selftest", action="store_true", help="Run Table-1 math self-test")
    p.add_argument("--anchors", help="Photo anchors JSON path")
    p.add_argument("--render", help="Render PNG/JPG path")
    p.add_argument("--render-json", help="Render anchor metadata JSON path")
    p.add_argument("--probes", help="Probes JSON array path")
    p.add_argument("--colors", help="Target palette JSON object path")
    p.add_argument("--out", help="Output metrics JSON path")
    p.add_argument(
        "--max-de",
        type=float,
        default=None,
        help="Optional CI gate: exit non-zero if any probe de00_vs_target > max-de",
    )
    p.add_argument(
        "--full-box",
        action="store_true",
        help="Sample full probe box instead of inner 60%%",
    )
    args = p.parse_args()

    if args.selftest:
        print(
            f"CIEDE2000 SELFTEST PASS: pair1={d1:.4f} (want 2.0425), "
            f"pair2={d2:.4f} (want 27.1492)"
        )
        return

    required = ("anchors", "render", "render_json", "probes", "colors", "out")
    missing = [k for k in required if not getattr(args, k)]
    if missing:
        raise SystemExit(f"Missing required arguments: {', '.join(missing)}")

    with open(args.anchors, "r", encoding="utf-8") as f:
        p_anc = json.load(f)
    with open(args.render_json, "r", encoding="utf-8") as f:
        r_meta = json.load(f)
    with open(args.probes, "r", encoding="utf-8") as f:
        probes = json.load(f)
    with open(args.colors, "r", encoding="utf-8") as f:
        palette = json.load(f)

    r_anc = r_meta["anchors"]
    photo_path = p_anc["file"]
    if not os.path.isabs(photo_path):
        photo_path = os.path.join(
            os.path.dirname(os.path.abspath(args.anchors)), photo_path
        )

    photo = Image.open(photo_path).convert("RGB")
    render = Image.open(args.render).convert("RGB")
    rw, rh = render.size
    coeffs, _, _ = compute_inverse_affine_render_to_photo(p_anc, r_anc)
    warped = photo.transform(
        (rw, rh), Image.Transform.AFFINE, coeffs, resample=Image.Resampling.BICUBIC
    )
    _, render_pt, _, _, _ = make_egrid_mapper(p_anc, r_anc)

    out_probes = {}
    de_target_vals = []
    de_photo_vals = []
    failures = []

    print(
        "| Probe | Color Key | Target Hex | Render Hex | Photo Hex | ΔE00 vs Target | ΔE00 vs Photo | Status |"
    )
    print("|---|---|---|---|---|---:|---:|---|")
    for pr in probes:
        name = pr["name"]
        ckey = pr["colorKey"]
        t_hex = palette[ckey]
        t_rgb = hex_to_rgb(t_hex)
        r_s = sample_box(
            render,
            render_pt,
            pr["x"],
            pr["zn"],
            target_rgb=t_rgb,
            use_inner_60=not args.full_box,
        )
        p_s = sample_box(
            warped,
            render_pt,
            pr["x"],
            pr["zn"],
            target_rgb=t_rgb,
            use_inner_60=not args.full_box,
        )
        de_t = round(ciede2000(r_s["rgb"], t_rgb), 2)
        de_p = round(ciede2000(r_s["rgb"], p_s["rgb"]), 2)
        de_target_vals.append(de_t)
        de_photo_vals.append(de_p)

        status = "WARN(suspect)" if r_s["suspect"] else "OK"
        if args.max_de is not None and de_t > args.max_de:
            status = f"FAIL(>{args.max_de})"
            failures.append((name, de_t))

        out_probes[name] = {
            "colorKey": ckey,
            "target_hex": t_hex,
            "render_hex": r_s["hex"],
            "render_luma": r_s["srgb_luma"],
            "render_sd": r_s["stddev_luma"],
            "render_suspect": r_s["suspect"],
            "render_suspect_reasons": r_s["suspect_reasons"],
            "photo_hex": p_s["hex"],
            "photo_luma": p_s["srgb_luma"],
            "photo_sd": p_s["stddev_luma"],
            "de00_vs_target": de_t,
            "de00_vs_photo": de_p,
            "px_box": r_s["px_box"],
            "n_pixels": r_s["n_pixels"],
        }
        print(
            f"| `{name}` | `{ckey}` | `{t_hex}` | `{r_s['hex']}` | `{p_s['hex']}` "
            f"| {de_t:.2f} | {de_p:.2f} | {status} |"
        )

    mean_t = round(sum(de_target_vals) / max(1, len(de_target_vals)), 2)
    mean_p = round(sum(de_photo_vals) / max(1, len(de_photo_vals)), 2)
    max_t = max(de_target_vals) if de_target_vals else 0.0
    result = {
        "probes": out_probes,
        "summary": {
            "mean_de00_vs_target": mean_t,
            "max_de00_vs_target": max_t,
            "mean_de00_vs_photo": mean_p,
            "gate_max_de": args.max_de,
            "gate_passed": len(failures) == 0,
        },
    }
    out_dir = os.path.dirname(os.path.abspath(args.out))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)

    print(
        f"\nSummary: mean ΔE00 vs target = {mean_t:.2f} (max {max_t:.2f}), "
        f"mean ΔE00 vs photo = {mean_p:.2f}"
    )
    print(f"Wrote {args.out}")
    if failures:
        sys.stderr.write(
            f"CIEDE2000 GATE FAILED (max-de={args.max_de}): {failures}\n"
        )
        sys.exit(1)


if __name__ == "__main__":
    main()
