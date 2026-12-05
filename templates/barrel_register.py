#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 GlintAir Contributors
"""
Barrel-axis inverse-affine registration toolkit for 1:1 photo-to-render
alignment:
  - `--pixelgrid`: draws a pixel-coordinate picking grid over a reference photo
  - `--egrid`: overlays a normalized body-frame (x, zn) grid warped from render
    pixel space using barrel-crown (`crown` + `crown2`) registration
  - `--selftest`: runs numerical identity, similarity-rotation, and drooped-tip
    accuracy assertions (<= 1.5 px error)
"""

import argparse
import json
import math
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


def load_font(size=16):
    candidates = (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
        "C:/Windows/Fonts/arialbd.ttf",
    )
    for p in candidates:
        if os.path.exists(p):
            try:
                return ImageFont.truetype(p, size)
            except Exception:
                pass
    return ImageFont.load_default()


def save_capped_jpeg(img, out_path, max_w=2000, quality=85):
    im = img.convert("RGB")
    if im.width > max_w:
        nh = max(1, int(round(im.height * max_w / im.width)))
        im = im.resize((max_w, nh), Image.Resampling.LANCZOS)
    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    im.save(out_path, "JPEG", quality=quality, optimize=True)
    return im.size


def compute_photo_basis(anchors):
    nx, ny = anchors["nose"]
    tx, ty = anchors["tail"]
    cx, cy = anchors["crown"]
    kx, ky = anchors["keel"]

    crown2 = anchors.get("crown2")
    keel2 = anchors.get("keel2")

    if crown2 is not None:
        mode = "barrel"
        c2x, c2y = crown2
        ux, uy = c2x - cx, c2y - cy
        dc = math.hypot(ux, uy)
        if dc < 1e-6:
            raise ValueError("crown and crown2 anchors coincide")
        ex, ey = ux / dc, uy / dc
        # Flip longitudinal basis e to point toward the tail
        if (tx - nx) * ex + (ty - ny) * ey < 0:
            ex, ey = -ex, -ey
        L = (tx - nx) * ex + (ty - ny) * ey
        if L < 1e-6:
            raise ValueError(
                "nose and tail anchors have non-positive projection along barrel axis"
            )
    else:
        mode = "legacy"
        ux, uy = tx - nx, ty - ny
        L = math.hypot(ux, uy)
        if L < 1e-6:
            raise ValueError("nose and tail anchors coincide")
        ex, ey = ux / L, uy / L

    # Perpendicular pointing toward crown (from keel to crown)
    px, py = -ey, ex
    if (cx - kx) * px + (cy - ky) * py < 0:
        px, py = -px, -py

    h_crown = (cx - nx) * px + (cy - ny) * py
    h_keel = (kx - nx) * px + (ky - ny) * py
    zc = 0.5 * (h_crown + h_keel)
    R = max(1e-3, 0.5 * (h_crown - h_keel))

    if crown2 is not None and keel2 is not None:
        c2x, c2y = crown2
        k2x, k2y = keel2
        h_crown2 = (c2x - nx) * px + (c2y - ny) * py
        h_keel2 = (k2x - nx) * px + (k2y - ny) * py
        zc2 = 0.5 * (h_crown2 + h_keel2)
        R2 = max(1e-3, 0.5 * (h_crown2 - h_keel2))
        zc = 0.5 * (zc + zc2)
        R = max(1e-3, 0.5 * (R + R2))

    return {
        "mode": mode,
        "nose": (nx, ny),
        "tail": (tx, ty),
        "e": (ex, ey),
        "p": (px, py),
        "L": L,
        "zc": zc,
        "R": R,
    }


def compute_inverse_affine_render_to_photo(photo_anchors, render_anchors):
    """
    Returns affine coefficients (ax, bx, cx, ay, by, cy) mapping render pixel
    (xr, yr) -> photo pixel (xp, yp). Uses barrel-crown registration on BOTH
    sides when photo has `crown2` and render has `crown066`, else falls back to
    nose->tail registration.
    """
    use_barrel = (
        photo_anchors.get("crown2") is not None
        and render_anchors.get("crown066") is not None
    )

    if use_barrel:
        p_in = {
            "nose": photo_anchors["nose"],
            "tail": photo_anchors["tail"],
            "crown": photo_anchors["crown"],
            "keel": photo_anchors["keel"],
            "crown2": photo_anchors["crown2"],
        }
        r_in = {
            "nose": render_anchors["nose"],
            "tail": render_anchors["tail"],
            "crown": render_anchors["crown022"],
            "keel": render_anchors["keel022"],
            "crown2": render_anchors["crown066"],
        }
        if (
            photo_anchors.get("keel2") is not None
            and render_anchors.get("keel066") is not None
        ):
            p_in["keel2"] = photo_anchors["keel2"]
            r_in["keel2"] = render_anchors["keel066"]
    else:
        p_in = {
            "nose": photo_anchors["nose"],
            "tail": photo_anchors["tail"],
            "crown": photo_anchors["crown"],
            "keel": photo_anchors["keel"],
        }
        r_in = {
            "nose": render_anchors["nose"],
            "tail": render_anchors["tail"],
            "crown": render_anchors["crown022"],
            "keel": render_anchors["keel022"],
        }

    bp = compute_photo_basis(p_in)
    br = compute_photo_basis(r_in)

    rnx, rny = br["nose"]
    rex, rey = br["e"]
    rpx, rpy = br["p"]
    Lr, zcr, Rr = br["L"], br["zc"], br["R"]

    pnx, pny = bp["nose"]
    pex, pey = bp["e"]
    ppx, ppy = bp["p"]
    Lp, zcp, Rp = bp["L"], bp["zc"], bp["R"]

    s_scale = Lp / Lr
    z_scale = Rp / Rr

    ax = s_scale * rex * pex + z_scale * rpx * ppx
    bx = s_scale * rey * pex + z_scale * rpy * ppx
    cx = pnx + (zcp - zcr * z_scale) * ppx - ax * rnx - bx * rny

    ay = s_scale * rex * pey + z_scale * rpx * ppy
    by = s_scale * rey * pey + z_scale * rpy * ppy
    cy = pny + (zcp - zcr * z_scale) * ppy - ay * rnx - by * rny
    return (ax, bx, cx, ay, by, cy), bp, br


def make_egrid_mapper(photo_anchors, render_anchors):
    """
    Defines normalized side-elevation (x, zn) space in render pixels (horizontal
    axis noseAxis->tailAxis, zn = +/-1 at crown022/keel022) and maps any point
    into photo pixels via `compute_inverse_affine_render_to_photo`.
    """
    coeffs, bp, br = compute_inverse_affine_render_to_photo(
        photo_anchors, render_anchors
    )
    ax, bx, cx_a, ay, by, cy_a = coeffs

    nax, nay = render_anchors["noseAxis"]
    tax, tay = render_anchors["tailAxis"]
    axis_y = 0.5 * (nay + tay)
    c0x, c0y = render_anchors["crown022"]
    k0x, k0y = render_anchors["keel022"]
    r_px = 0.5 * math.hypot(c0x - k0x, c0y - k0y)

    def render_pt(x_frac, zn):
        xr = nax + x_frac * (tax - nax)
        yr = axis_y - zn * r_px
        return (xr, yr)

    def photo_pt(x_frac, zn):
        xr, yr = render_pt(x_frac, zn)
        return (ax * xr + bx * yr + cx_a, ay * xr + by * yr + cy_a)

    return photo_pt, render_pt, coeffs, bp, br


def validate_side_consistency(photo_anchors, render_meta):
    view = render_meta.get("view", "")
    side = (photo_anchors.get("side") or "").lower().strip()
    if side in ("port", "left") and view == "side_stbd":
        raise ValueError(
            "Side mismatch: anchors.side is port, but render JSON is side_stbd"
        )
    if side in ("stbd", "starboard", "right") and view == "side_port":
        raise ValueError(
            "Side mismatch: anchors.side is stbd, but render JSON is side_port"
        )

    r_anc = render_meta["anchors"]
    p_dx = photo_anchors["tail"][0] - photo_anchors["nose"][0]
    r_dx = r_anc["tail"][0] - r_anc["nose"][0]
    if p_dx * r_dx < 0:
        raise ValueError(
            f"Orientation mismatch between photo anchors (tail.x-nose.x={p_dx:.1f}) "
            f"and render JSON '{view}' (tail.x-nose.x={r_dx:.1f})."
        )


def cmd_pixelgrid(photo_path, out_path, step=50):
    im = Image.open(photo_path).convert("RGB")
    w, h = im.size
    draw = ImageDraw.Draw(im)
    font = load_font(max(12, min(20, w // 110)))

    for x in range(0, w, step):
        major = x % 200 == 0
        col = (255, 60, 60) if major else (0, 220, 255)
        draw.line([(x, 0), (x, h)], fill=col, width=2 if major else 1)
        if major or x % 100 == 0:
            draw.rectangle([x + 2, 2, x + 52, 22], fill=(0, 0, 0))
            draw.text((x + 4, 3), str(x), fill=(255, 255, 0), font=font)
            draw.rectangle([x + 2, h - 22, x + 52, h - 2], fill=(0, 0, 0))
            draw.text((x + 4, h - 21), str(x), fill=(255, 255, 0), font=font)

    for y in range(0, h, step):
        major = y % 200 == 0
        col = (255, 60, 60) if major else (0, 220, 255)
        draw.line([(0, y), (w, y)], fill=col, width=2 if major else 1)
        if major or y % 100 == 0:
            draw.rectangle([2, y + 2, 52, y + 22], fill=(0, 0, 0))
            draw.text((4, y + 3), str(y), fill=(255, 255, 0), font=font)

    sz = save_capped_jpeg(im, out_path, max_w=2000, quality=85)
    file_url = Path(out_path).resolve().as_uri()
    print(f"Saved pixelgrid {out_path} (orig {w}x{h}, saved {sz[0]}x{sz[1]}) | url={file_url}")


def draw_egrid_on_image(im, anchors, render_anchors, crop_range=None):
    w, h = im.size
    draw = ImageDraw.Draw(im)
    font = load_font(max(12, min(18, w // 120)))

    pt, _rpt, _coeffs, bp, br = make_egrid_mapper(anchors, render_anchors)

    x_min_draw = crop_range[0] if crop_range else -0.02
    x_max_draw = crop_range[1] if crop_range else 1.02

    step_num = 40 if crop_range else 20
    for i in range(0, step_num + 1):
        xf = i / float(step_num)
        if crop_range and (xf < crop_range[0] - 0.03 or xf > crop_range[1] + 0.03):
            continue
        is_end = i in (0, step_num)
        is_010 = abs((xf * 10) - round(xf * 10)) < 1e-6
        is_005 = abs((xf * 20) - round(xf * 20)) < 1e-6
        col = (
            (0, 255, 80)
            if is_end
            else (
                (255, 220, 0)
                if is_010
                else ((0, 210, 255) if is_005 else (90, 170, 220))
            )
        )
        width = 3 if is_end else (2 if is_010 else 1)
        draw.line([pt(xf, -1.5), pt(xf, 4.0)], fill=col, width=width)
        if is_010 or is_end or (crop_range and is_005):
            lp = pt(xf, -1.45)
            lx, ly = int(round(lp[0])), int(round(lp[1]))
            draw.rectangle([lx - 20, ly - 10, lx + 24, ly + 10], fill=(0, 0, 0))
            draw.text((lx - 18, ly - 8), f"{xf:.2f}", fill=col, font=font)

    zn_label_x = (crop_range[0] + 0.01) if crop_range else -0.01
    for k in range(-6, 17):
        zn = k * 0.25
        is_key = k in (-4, 0, 4)
        is_int = k % 4 == 0
        col = (
            (0, 255, 80)
            if is_key
            else ((255, 160, 40) if is_int else (255, 80, 200))
        )
        draw.line(
            [pt(x_min_draw, zn), pt(x_max_draw, zn)],
            fill=col,
            width=3 if is_key else (2 if is_int else 1),
        )
        if is_int or k in (-6, -2, 2, 6, 10, 14) or crop_range:
            lp = pt(zn_label_x, zn)
            lx, ly = int(round(lp[0])), int(round(lp[1]))
            draw.rectangle([lx - 28, ly - 9, lx + 28, ly + 9], fill=(0, 0, 0))
            draw.text((lx - 26, ly - 8), f"{zn:+.2f}", fill=col, font=font)

    for key, col in [
        ("nose", (255, 0, 0)),
        ("tail", (255, 0, 0)),
        ("crown", (0, 255, 0)),
        ("keel", (0, 255, 0)),
        ("crown2", (0, 255, 255)),
        ("keel2", (0, 255, 255)),
    ]:
        if anchors.get(key) is not None:
            ax, ay = anchors[key]
            r = 7
            draw.ellipse([ax - r, ay - r, ax + r, ay + r], outline=col, width=3)

    if crop_range:
        corners = [
            pt(crop_range[0], -1.65),
            pt(crop_range[1], -1.65),
            pt(crop_range[0], 4.15),
            pt(crop_range[1], 4.15),
        ]
        xs = [c[0] for c in corners]
        ys = [c[1] for c in corners]
        pad = 36
        cx0 = max(0, int(math.floor(min(xs))) - pad)
        cy0 = max(0, int(math.floor(min(ys))) - pad)
        cx1 = min(w, int(math.ceil(max(xs))) + pad)
        cy1 = min(h, int(math.ceil(max(ys))) + pad)
        if cx1 > cx0 + 40 and cy1 > cy0 + 40:
            im = im.crop((cx0, cy0, cx1, cy1))

    return im, bp, br


def cmd_egrid(anchors_path, render_json_path, out_path, crop_str=None):
    if not render_json_path:
        raise SystemExit("--egrid requires --render-json <side render json>")
    with open(anchors_path, "r", encoding="utf-8") as f:
        anchors = json.load(f)
    with open(render_json_path, "r", encoding="utf-8") as f:
        render_meta = json.load(f)

    validate_side_consistency(anchors, render_meta)

    photo_path = anchors["file"]
    if not os.path.isabs(photo_path):
        photo_path = os.path.join(
            os.path.dirname(os.path.abspath(anchors_path)), photo_path
        )

    crop_range = None
    if crop_str:
        parts = [float(s.strip()) for s in crop_str.split(",")]
        if len(parts) != 2 or parts[1] <= parts[0]:
            raise SystemExit("--crop must be x0,x1 with x0 < x1")
        crop_range = (parts[0], parts[1])

    im = Image.open(photo_path).convert("RGB")
    annotated, bp, br = draw_egrid_on_image(
        im, anchors, render_meta["anchors"], crop_range=crop_range
    )
    sz = save_capped_jpeg(annotated, out_path, max_w=2000, quality=85)
    file_url = Path(out_path).resolve().as_uri()
    print(
        f"Saved egrid {out_path} (mode={bp['mode']}, "
        f"photo L/D={bp['L']/(2*bp['R']):.2f}, render L/D={br['L']/(2*br['R']):.2f}, "
        f"saved {sz[0]}x{sz[1]}) | url={file_url}"
    )


def cmd_selftest(render_png_path=None, render_json_path=None, out_path=None):
    if render_json_path:
        with open(render_json_path, "r", encoding="utf-8") as f:
            render_meta = json.load(f)
    else:
        # Built-in synthetic benchmark anchors (2400x800 side_port frame)
        render_meta = {
            "modelId": "synthetic_selftest",
            "view": "side_port",
            "anchors": {
                "nose": [140.0, 445.0],
                "tail": [2260.0, 395.0],
                "noseAxis": [140.0, 420.0],
                "tailAxis": [2260.0, 420.0],
                "crown022": [606.4, 310.0],
                "keel022": [606.4, 530.0],
                "crown066": [1539.2, 310.0],
                "keel066": [1539.2, 530.0],
            },
        }

    r_anc = render_meta["anchors"]
    view = render_meta.get("view", "side_port")
    side = "stbd" if "stbd" in view else "port"

    legacy_anchors = {
        "file": render_png_path or "",
        "side": side,
        "nose": r_anc["nose"],
        "tail": r_anc["tail"],
        "crown": r_anc["crown022"],
        "keel": r_anc["keel022"],
    }
    validate_side_consistency(legacy_anchors, render_meta)
    pt_leg, _, _, bp_leg, _ = make_egrid_mapper(legacy_anchors, r_anc)
    assert bp_leg["mode"] == "legacy"

    max_err = 0.0
    for label, got, want in [
        ("(0,0)->noseAxis", pt_leg(0.0, 0.0), r_anc["noseAxis"]),
        ("(1,0)->tailAxis", pt_leg(1.0, 0.0), r_anc["tailAxis"]),
        ("(0.22,+1)->crown022", pt_leg(0.22, 1.0), r_anc["crown022"]),
        ("(0.22,-1)->keel022", pt_leg(0.22, -1.0), r_anc["keel022"]),
    ]:
        err = math.hypot(got[0] - want[0], got[1] - want[1])
        max_err = max(max_err, err)
        if err > 1.5:
            raise AssertionError(f"Legacy identity failed on {label}: {err:.3f}px")

    if r_anc.get("crown066") is None:
        raise AssertionError("Render JSON missing crown066 for barrel selftest")

    barrel_anchors = dict(legacy_anchors)
    barrel_anchors["crown2"] = r_anc["crown066"]
    pt_bar, _, _, bp_bar, br_bar = make_egrid_mapper(barrel_anchors, r_anc)
    assert bp_bar["mode"] == "barrel" and br_bar["mode"] == "barrel"

    # Similarity-transformed (+4.5 deg, 0.77x scale, offset) + drooped tips test
    ang = math.radians(4.5)
    ca, sa = math.cos(ang), math.sin(ang)
    sc = 0.77
    tx_off, ty_off = 140.0, -35.0

    def sim_xform(p):
        return [
            sc * (ca * p[0] - sa * p[1]) + tx_off,
            sc * (sa * p[0] + ca * p[1]) + ty_off,
        ]

    rot_anchors = {
        "file": render_png_path or "",
        "side": side,
        "nose": sim_xform(r_anc["nose"]),
        "tail": sim_xform(r_anc["tail"]),
        "crown": sim_xform(r_anc["crown022"]),
        "keel": sim_xform(r_anc["keel022"]),
        "crown2": sim_xform(r_anc["crown066"]),
    }
    pt_rot, _, _, _, _ = make_egrid_mapper(rot_anchors, r_anc)
    for label, got, want in [
        ("rot(0,0)", pt_rot(0.0, 0.0), sim_xform(r_anc["noseAxis"])),
        ("rot(1,0)", pt_rot(1.0, 0.0), sim_xform(r_anc["tailAxis"])),
        ("rot(0.22,+1)", pt_rot(0.22, 1.0), sim_xform(r_anc["crown022"])),
        ("rot(0.66,+1)", pt_rot(0.66, 1.0), sim_xform(r_anc["crown066"])),
    ]:
        err = math.hypot(got[0] - want[0], got[1] - want[1])
        max_err = max(max_err, err)
        if err > 1.5:
            raise AssertionError(f"Rotated barrel failed on {label}: {err:.3f}px")

    # Drooped nose (-0.35 R) & upswept tail (+0.50 R) control test
    c_sim = sim_xform(r_anc["crown022"])
    k_sim = sim_xform(r_anc["keel022"])
    d_ck = math.hypot(c_sim[0] - k_sim[0], c_sim[1] - k_sim[1])
    up_sim = ((c_sim[0] - k_sim[0]) / d_ck, (c_sim[1] - k_sim[1]) / d_ck)
    r_px_sim = 0.5 * d_ck

    drooped_nose = [
        rot_anchors["nose"][0] - 0.35 * r_px_sim * up_sim[0],
        rot_anchors["nose"][1] - 0.35 * r_px_sim * up_sim[1],
    ]
    drooped_tail = [
        rot_anchors["tail"][0] + 0.50 * r_px_sim * up_sim[0],
        rot_anchors["tail"][1] + 0.50 * r_px_sim * up_sim[1],
    ]
    drooped_barrel = dict(rot_anchors, nose=drooped_nose, tail=drooped_tail)
    drooped_legacy = {k: v for k, v in drooped_barrel.items() if k != "crown2"}

    pt_db, _, _, _, _ = make_egrid_mapper(drooped_barrel, r_anc)
    pt_dl, _, _, _, _ = make_egrid_mapper(drooped_legacy, r_anc)

    max_db, max_dl = 0.0, 0.0
    for label, (xf, zn), want in [
        ("droop(0,0)", (0.0, 0.0), sim_xform(r_anc["noseAxis"])),
        ("droop(1,0)", (1.0, 0.0), sim_xform(r_anc["tailAxis"])),
        ("droop(0.22,+1)", (0.22, 1.0), sim_xform(r_anc["crown022"])),
        ("droop(0.66,+1)", (0.66, 1.0), sim_xform(r_anc["crown066"])),
    ]:
        gb, gl = pt_db(xf, zn), pt_dl(xf, zn)
        eb = math.hypot(gb[0] - want[0], gb[1] - want[1])
        el = math.hypot(gl[0] - want[0], gl[1] - want[1])
        max_db = max(max_db, eb)
        max_dl = max(max_dl, el)
        if eb > 1.5:
            raise AssertionError(f"Drooped barrel failed on {label}: {eb:.3f}px")
    if max_dl <= 5.0:
        raise AssertionError(f"Expected legacy drooped control >5px, got {max_dl:.2f}px")

    if out_path and render_png_path:
        im = Image.open(render_png_path).convert("RGB")
        annotated, _, _ = draw_egrid_on_image(im, barrel_anchors, r_anc)
        save_capped_jpeg(annotated, out_path, max_w=2000, quality=85)

    print(
        f"SELFTEST PASS ({render_meta.get('modelId')}/{view}): "
        f"id/rot_max_err={max_err:.4f}px <= 1.5px | "
        f"drooped_barrel_max_err={max_db:.4f}px <= 1.5px | "
        f"drooped_legacy_control={max_dl:.1f}px > 5px"
    )


def main():
    p = argparse.ArgumentParser(
        description="Barrel-axis affine registration & E-space grid utility."
    )
    p.add_argument("--pixelgrid", help="Input photo path for pixel coordinate grid")
    p.add_argument("--egrid", help="Input photo anchors JSON for E-space grid")
    p.add_argument("--render-json", help="Side render JSON of matching side")
    p.add_argument("--crop", help="Optional x0,x1 fractions for zoomed E-grid crop")
    p.add_argument(
        "--selftest",
        nargs="*",
        metavar="RENDER_PNG RENDER_JSON",
        help="Run numerical self-test (no args = built-in synthetic test, or pass PNG JSON)",
    )
    p.add_argument("--out", help="Output JPEG path")
    p.add_argument("--step", type=int, default=50, help="Pixelgrid spacing in px")
    args = p.parse_args()

    if args.selftest is not None:
        if len(args.selftest) == 0:
            cmd_selftest()
        elif len(args.selftest) == 2:
            cmd_selftest(args.selftest[0], args.selftest[1], out_path=args.out)
        else:
            raise SystemExit("--selftest accepts 0 args (synthetic) or 2 args (PNG JSON)")
    elif args.pixelgrid:
        if not args.out:
            raise SystemExit("--pixelgrid requires --out")
        cmd_pixelgrid(args.pixelgrid, args.out, args.step)
    elif args.egrid:
        if not args.out:
            raise SystemExit("--egrid requires --out")
        cmd_egrid(args.egrid, args.render_json, args.out, crop_str=args.crop)
    else:
        raise SystemExit("Provide --pixelgrid, --egrid, or --selftest")


if __name__ == "__main__":
    main()
