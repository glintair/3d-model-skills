#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 GlintAir Contributors
"""
Builds a compact 12-image review pack (every file guaranteed <= 1400 px
wide and < 250 KB JPEG) + `00_index.md` for independent visual verification.

Warps the original reference photograph into hi-res render pixel space via
`barrel_register.compute_inverse_affine_render_to_photo` and slices aligned
regional crops across nose, forward body, mid-body, aft body, vertical fin,
close-ups, opposite side, and magenta edge overlay.
"""

import argparse
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw

from barrel_register import (
    compute_inverse_affine_render_to_photo,
    load_font,
    make_egrid_mapper,
    validate_side_consistency,
)
from make_preview import save_preview_jpeg


def fit_contain(im, w, h, bg=(14, 18, 26)):
    im = im.convert("RGB")
    scale = min(w / max(1, im.width), h / max(1, im.height))
    nw = max(1, int(round(im.width * scale)))
    nh = max(1, int(round(im.height * scale)))
    resized = im.resize((nw, nh), Image.Resampling.LANCZOS)
    out = Image.new("RGB", (w, h), bg)
    out.paste(resized, ((w - nw) // 2, (h - nh) // 2))
    return out


def stack_vertical(top_img, top_label, bot_img, bot_label, target_w=1400):
    bar = 26
    pad = 8
    font = load_font(15)
    th = max(1, int(round(top_img.height * target_w / max(1, top_img.width))))
    bh = max(1, int(round(bot_img.height * target_w / max(1, bot_img.width))))
    canvas = Image.new("RGB", (target_w, bar + th + pad + bar + bh), (14, 18, 26))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, target_w, bar], fill=(24, 32, 46))
    draw.text((8, 5), top_label, fill=(232, 240, 255), font=font)
    canvas.paste(
        top_img.convert("RGB").resize((target_w, th), Image.Resampling.LANCZOS),
        (0, bar),
    )
    y2 = bar + th + pad
    draw.rectangle([0, y2, target_w, y2 + bar], fill=(24, 32, 46))
    draw.text((8, y2 + 5), bot_label, fill=(232, 240, 255), font=font)
    canvas.paste(
        bot_img.convert("RGB").resize((target_w, bh), Image.Resampling.LANCZOS),
        (0, y2 + bar),
    )
    return canvas


def side_by_side(
    left_img, left_label, right_img, right_label, target_w=1400, panel_h=560
):
    bar = 26
    pad = 8
    cw = (target_w - pad) // 2
    font = load_font(15)
    canvas = Image.new("RGB", (target_w, bar + panel_h), (14, 18, 26))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle([0, 0, cw, bar], fill=(24, 32, 46))
    draw.text((8, 5), left_label[:64], fill=(232, 240, 255), font=font)
    canvas.paste(fit_contain(left_img, cw, panel_h), (0, bar))
    x2 = cw + pad
    draw.rectangle([x2, 0, x2 + cw, bar], fill=(24, 32, 46))
    draw.text((x2 + 8, 5), right_label[:64], fill=(232, 240, 255), font=font)
    canvas.paste(fit_contain(right_img, cw, panel_h), (x2, bar))
    return canvas


def render_crop_box(render_pt, img_w, img_h, x0, x1, zn_bot, zn_top, min_top_y=None):
    pts = [
        render_pt(x0, zn_bot),
        render_pt(x1, zn_bot),
        render_pt(x0, zn_top),
        render_pt(x1, zn_top),
    ]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    rx0 = max(0, int(round(min(xs))))
    rx1 = min(img_w, int(round(max(xs))))
    ry0 = max(0, int(round(min(ys))))
    if min_top_y is not None:
        ry0 = max(0, min(ry0, int(round(min_top_y))))
    ry1 = min(img_h, int(round(max(ys))))
    if rx1 <= rx0 + 16:
        rx0, rx1 = 0, img_w
    if ry1 <= ry0 + 16:
        ry0, ry1 = 0, img_h
    return (rx0, ry0, rx1, ry1)


def build_pack(args):
    with open(args.anchors, "r", encoding="utf-8") as f:
        p_anc = json.load(f)
    with open(args.hires_json, "r", encoding="utf-8") as f:
        r_meta = json.load(f)
    with open(args.cfg, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    validate_side_consistency(p_anc, r_meta)
    r_anc = r_meta["anchors"]
    photo_path = p_anc["file"]
    if not os.path.isabs(photo_path):
        photo_path = os.path.join(
            os.path.dirname(os.path.abspath(args.anchors)), photo_path
        )

    orig_photo = Image.open(photo_path).convert("RGB")
    hires_render = Image.open(args.hires_render).convert("RGB")
    rw, rh = hires_render.size

    coeffs, bp, br = compute_inverse_affine_render_to_photo(p_anc, r_anc)
    warped_photo = orig_photo.transform(
        (rw, rh),
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )
    _photo_pt, render_pt, _, _, _ = make_egrid_mapper(p_anc, r_anc)

    side_str = (p_anc.get("side") or r_meta.get("view", "port")).upper()
    os.makedirs(args.out_dir, exist_ok=True)
    index_rows = []

    def emit(fname, img, caption):
        out_p = os.path.join(args.out_dir, fname)
        w, h, sz, q = save_preview_jpeg(
            img, out_p, max_w=args.max_w, quality=80, max_kb=args.max_kb
        )
        index_rows.append((fname, w, h, sz, caption))
        print(f"  {fname}: {w}x{h}, {sz // 1024} KB (q={q})")

    emit("01_sheet.jpg", Image.open(args.sheet), "Full overview review sheet")
    emit(
        "02_side_full.jpg",
        stack_vertical(
            warped_photo,
            f"WARPED PHOTO ({side_str}, mode={bp['mode']}, L/D={bp['L']/(2*bp['R']):.2f})",
            hires_render,
            f"HI-RES RENDER ({r_meta.get('modelId')}/{r_meta.get('view')}, L/D={br['L']/(2*br['R']):.2f})",
        ),
        "Full side elevation: warped real photo over hi-res render",
    )

    regions = [
        ("03_nose.jpg", -0.02, 0.24, "Nose & forward entry (x = -0.02..0.24)"),
        ("04_title.jpg", 0.08, 0.50, "Forward body & titles (x = 0.08..0.50)"),
        ("05_mid.jpg", 0.34, 0.70, "Mid-body, wing root & propulsion (x = 0.34..0.70)"),
        ("06_aft.jpg", 0.60, 1.02, "Aft body & tailcone (x = 0.60..1.02)"),
    ]
    for fname, x0, x1, cap in regions:
        box = render_crop_box(render_pt, rw, rh, x0, x1, -1.9, 1.7)
        emit(
            fname,
            stack_vertical(
                warped_photo.crop(box),
                f"PHOTO: {cap}",
                hires_render.crop(box),
                f"RENDER: {cap}",
            ),
            cap,
        )

    fin_tip = r_anc.get("finTip")
    min_top_y = (fin_tip[1] - 0.08 * rh) if fin_tip else None
    fin_box = render_crop_box(
        render_pt, rw, rh, 0.76, 1.03, -0.6, 4.4, min_top_y=min_top_y
    )
    fw = max(1, fin_box[2] - fin_box[0])
    fh = max(1, fin_box[3] - fin_box[1])
    fin_panel_h = max(420, min(720, int(round(696 * fh / fw))))
    emit(
        "07_fin.jpg",
        side_by_side(
            warped_photo.crop(fin_box),
            "WARPED PHOTO: VERTICAL FIN (x=0.76..1.03)",
            hires_render.crop(fin_box),
            "HI-RES RENDER: VERTICAL FIN (x=0.76..1.03)",
            panel_h=fin_panel_h,
        ),
        "Vertical tail side-by-side comparison",
    )

    emit(
        "08_tail_closeup.jpg",
        side_by_side(
            Image.open(cfg["tail_photo"]),
            cfg.get("tail_photo_label", "TAIL PHOTO"),
            Image.open(cfg["tail_render"]),
            cfg.get("tail_render_label", "TAIL RENDER"),
            panel_h=520,
        ),
        "Tail close-up photo vs close-up render",
    )
    emit(
        "09_hero.jpg",
        side_by_side(
            Image.open(cfg["hero_photo"]),
            cfg.get("hero_photo_label", "3/4 HERO PHOTO"),
            Image.open(cfg["hero_render"]),
            cfg.get("hero_render_label", "3/4 HERO RENDER"),
            panel_h=480,
        ),
        "3/4 hero photo vs 3/4 hero render",
    )
    emit(
        "10_title_render.jpg",
        Image.open(cfg["title_render"]),
        "Macro detail / title close-up render",
    )

    other_render_img = Image.open(cfg["other_side_render"])
    if cfg.get("other_side_photo") and os.path.exists(cfg["other_side_photo"]):
        other_img = stack_vertical(
            Image.open(cfg["other_side_photo"]),
            cfg.get("other_side_photo_label", "OPPOSITE SIDE PHOTO"),
            other_render_img,
            cfg.get("other_side_render_label", "OPPOSITE SIDE RENDER"),
        )
    else:
        other_img = other_render_img
    emit("11_other_side.jpg", other_img, "Opposite side symmetry verification")

    emit(
        "12_edges.jpg",
        Image.open(cfg["edges_over_photo"]),
        "Render edges (magenta) overlaid on warped real photo",
    )

    idx_path = os.path.join(args.out_dir, "00_index.md")
    lines = [
        f"# Photomatch Review Pack — `{args.id}`",
        "",
        f"- **Photographed side**: `{p_anc.get('side', 'unknown')}`",
        f"- **Registration mode**: `{bp['mode']}` (photo L/D = `{bp['L']/(2*bp['R']):.3f}`, render L/D = `{br['L']/(2*br['R']):.3f}`)",
        f"- **Hi-res render size**: `{rw}x{rh}`",
        "",
        "| File | Dimensions | Size | Caption |",
        "|---|---:|---:|---|",
    ]
    for fname, w, h, sz, cap in index_rows:
        lines.append(f"| `{fname}` | {w}x{h} | {sz // 1024} KB | {cap} |")
    with open(idx_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    file_urls = {
        "index": Path(idx_path).resolve().as_uri(),
        "01_sheet": Path(os.path.join(args.out_dir, "01_sheet.jpg")).resolve().as_uri(),
        "12_edges": Path(os.path.join(args.out_dir, "12_edges.jpg")).resolve().as_uri(),
    }
    blend50_candidate = os.path.join(args.out_dir, "blend50.jpg")
    if os.path.exists(blend50_candidate):
        file_urls["blend50"] = Path(blend50_candidate).resolve().as_uri()
    elif cfg.get("blend50") and os.path.exists(cfg["blend50"]):
        file_urls["blend50"] = Path(cfg["blend50"]).resolve().as_uri()
    print(
        json.dumps(
            {
                "index": idx_path,
                "images": len(index_rows),
                "file_urls": file_urls,
            },
            indent=2,
        )
    )


def main():
    p = argparse.ArgumentParser(
        description="Build a 12-panel compact review pack (<=1400px, <250KB)."
    )
    p.add_argument("--id", required=True, help="Model/subject identifier")
    p.add_argument("--anchors", required=True, help="Photo anchors JSON path")
    p.add_argument("--hires-render", required=True, help="Hi-res side render image")
    p.add_argument("--hires-json", required=True, help="Hi-res side render JSON")
    p.add_argument("--cfg", required=True, help="Pack panel config JSON path")
    p.add_argument("--sheet", required=True, help="Overview sheet image path")
    p.add_argument("--out-dir", required=True, help="Output directory")
    p.add_argument("--max-w", type=int, default=1400, help="Max panel width (px)")
    p.add_argument("--max-kb", type=int, default=245, help="Max panel file size (KB)")
    args = p.parse_args()
    build_pack(args)


if __name__ == "__main__":
    main()
