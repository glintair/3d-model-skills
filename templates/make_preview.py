#!/usr/bin/env python3
# SPDX-License-Identifier: MIT OR Apache-2.0
# Copyright (c) 2026 GlintAir Contributors
"""
Creates a compact JPEG preview (<= max-w wide, < max-kb KB) for safe
multimodal LLM visual inspection without exceeding context budgets.

Usage:
  python3 make_preview.py <in> <out.jpg> [--max-w 1400] [--q 80] [--max-kb 245]
"""

import argparse
import os
from PIL import Image


def save_preview_jpeg(img, out_path, max_w=1400, quality=80, max_kb=245):
    """Saves a PIL Image as a JPEG guaranteed <= max_w wide and <= max_kb KB."""
    im = img.convert("RGB")
    if im.width > max_w:
        nh = max(1, int(round(im.height * max_w / im.width)))
        im = im.resize((max_w, nh), Image.Resampling.LANCZOS)

    out_dir = os.path.dirname(os.path.abspath(out_path))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
    max_bytes = max_kb * 1024

    cur = im
    q = quality
    while True:
        cur.save(out_path, "JPEG", quality=q, optimize=True)
        sz = os.path.getsize(out_path)
        if sz <= max_bytes:
            break
        if q > 60:
            q = max(60, q - 6)
        elif cur.width > 720:
            nw = int(round(cur.width * 0.85))
            nh = max(1, int(round(cur.height * 0.85)))
            cur = cur.resize((nw, nh), Image.Resampling.LANCZOS)
        elif q > 46:
            q = max(46, q - 6)
        else:
            break

    return cur.width, cur.height, os.path.getsize(out_path), q


def make_preview(in_path, out_path, max_w=1400, quality=80, max_kb=245):
    im = Image.open(in_path)
    w, h, sz, q = save_preview_jpeg(
        im, out_path, max_w=max_w, quality=quality, max_kb=max_kb
    )
    print(f"Preview {out_path}: {w}x{h}, {sz // 1024} KB (q={q})")
    return w, h, sz, q


def main():
    p = argparse.ArgumentParser(
        description="Downscale an image to <= max-w px and <= max-kb KB JPEG."
    )
    p.add_argument("input", help="Input image path (PNG/JPEG/WebP)")
    p.add_argument("output", help="Output JPEG path")
    p.add_argument("--max-w", type=int, default=1400, help="Max width in pixels")
    p.add_argument("--q", type=int, default=80, help="Initial JPEG quality")
    p.add_argument("--max-kb", type=int, default=245, help="Max file size in KB")
    args = p.parse_args()
    make_preview(
        args.input, args.output, max_w=args.max_w, quality=args.q, max_kb=args.max_kb
    )


if __name__ == "__main__":
    main()
