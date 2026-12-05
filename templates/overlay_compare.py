#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 GlintAir Contributors
"""
Affine-warps a side-on reference photograph into render pixel space using
barrel-axis (`nose`, `tail`, `crown`, `keel`, `crown2`, `keel2`) anchors and
generates:
  - <prefix>_warped_photo.jpg
  - <prefix>_edges_over_photo.jpg  (posterized render edges in magenta over photo)
  - <prefix>_blend50.jpg           (50/50 alpha blend for zero-ghosting checks)
  - <prefix>_4up.jpg               (2x2 diagnostic JPEG <= 2000px wide)
"""

import argparse
import json
import os
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageOps

from barrel_register import (
    compute_inverse_affine_render_to_photo,
    load_font,
    save_capped_jpeg,
    validate_side_consistency,
)


def make_magenta_edges_over_photo(warped_photo, render_img, threshold=26):
    post = ImageOps.posterize(render_img.convert("RGB"), 4)
    edges = post.filter(ImageFilter.FIND_EDGES).convert("L")
    edges = edges.filter(ImageFilter.MaxFilter(3))
    mask = edges.point(lambda v: 230 if v > threshold else 0)
    magenta = Image.new("RGB", render_img.size, (255, 0, 220))
    return Image.composite(magenta, warped_photo.convert("RGB"), mask)


def run_overlay(
    photo_path, anchors_path, render_path, render_json_path, out_dir, prefix="overlay"
):
    with open(anchors_path, "r", encoding="utf-8") as f:
        p_anc = json.load(f)
    with open(render_json_path, "r", encoding="utf-8") as f:
        r_meta = json.load(f)

    validate_side_consistency(p_anc, r_meta)
    r_anc = r_meta["anchors"]

    if not photo_path:
        photo_path = p_anc["file"]
        if not os.path.isabs(photo_path):
            photo_path = os.path.join(
                os.path.dirname(os.path.abspath(anchors_path)), photo_path
            )

    photo = Image.open(photo_path).convert("RGB")
    render = Image.open(render_path).convert("RGB")
    rw, rh = render.size

    coeffs, bp, br = compute_inverse_affine_render_to_photo(p_anc, r_anc)
    warped = photo.transform(
        (rw, rh),
        Image.Transform.AFFINE,
        coeffs,
        resample=Image.Resampling.BICUBIC,
    )
    edges_over = make_magenta_edges_over_photo(warped, render)
    blend50 = Image.blend(warped, render, 0.50)

    os.makedirs(out_dir, exist_ok=True)
    p_warped = os.path.join(out_dir, f"{prefix}_warped_photo.jpg")
    p_edges = os.path.join(out_dir, f"{prefix}_edges_over_photo.jpg")
    p_blend = os.path.join(out_dir, f"{prefix}_blend50.jpg")
    p_4up = os.path.join(out_dir, f"{prefix}_4up.jpg")

    save_capped_jpeg(warped, p_warped, max_w=2000, quality=85)
    save_capped_jpeg(edges_over, p_edges, max_w=2000, quality=85)
    save_capped_jpeg(blend50, p_blend, max_w=2000, quality=85)

    cw, ch = 980, max(1, int(round(980 * rh / max(1, rw))))
    pad = 12
    bar = 26
    sheet = Image.new(
        "RGB", (cw * 2 + pad * 3, (ch + bar) * 2 + pad * 3), (18, 22, 30)
    )
    draw = ImageDraw.Draw(sheet)
    font = load_font(16)
    panels = [
        ("WARPED REAL PHOTO", warped, 0, 0),
        ("3D RENDER", render, 1, 0),
        ("RENDER EDGES (MAGENTA) OVER PHOTO", edges_over, 0, 1),
        ("50 / 50 BLEND (ZERO-GHOSTING CHECK)", blend50, 1, 1),
    ]
    for title, img, col, row in panels:
        x = pad + col * (cw + pad)
        y = pad + row * (ch + bar + pad)
        draw.text((x + 4, y + 3), title, fill=(235, 242, 255), font=font)
        sheet.paste(img.resize((cw, ch), Image.Resampling.LANCZOS), (x, y + bar))
    save_capped_jpeg(sheet, p_4up, max_w=2000, quality=85)

    result = {
        "mode": bp["mode"],
        "warped": p_warped,
        "edges_over_photo": p_edges,
        "blend50": p_blend,
        "four_up": p_4up,
        "file_urls": {
            "warped": Path(p_warped).resolve().as_uri(),
            "edges_over_photo": Path(p_edges).resolve().as_uri(),
            "blend50": Path(p_blend).resolve().as_uri(),
            "four_up": Path(p_4up).resolve().as_uri(),
        },
        "photo_L_over_D": round(bp["L"] / (2 * bp["R"]), 3),
        "render_L_over_D": round(br["L"] / (2 * br["R"]), 3),
    }
    print(json.dumps(result, indent=2))
    return result


def main():
    p = argparse.ArgumentParser(
        description="Generate 50/50 blend and magenta edge overlays against a photo."
    )
    p.add_argument("--photo", default="", help="Override photo path (else anchors.file)")
    p.add_argument("--anchors", required=True, help="Photo anchors JSON path")
    p.add_argument("--render", required=True, help="Side render PNG/JPG path")
    p.add_argument("--render-json", required=True, help="Side render metadata JSON path")
    p.add_argument("--out-dir", required=True, help="Output directory")
    p.add_argument("--prefix", default="overlay", help="Output filename prefix")
    args = p.parse_args()
    run_overlay(
        args.photo,
        args.anchors,
        args.render,
        args.render_json,
        args.out_dir,
        args.prefix,
    )


if __name__ == "__main__":
    main()
