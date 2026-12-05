#!/usr/bin/env python3
"""Generate color-coded Multi-Layer X-Ray diff overlays directly onto real
reference photographs (and quantitative internal-layer containment metrics).

Given a real reference photograph (`--photo`) and camera-matched renders of the
aircraft's unified layers (`--exterior`, `--structure`, `--systems`, `--interior`,
and/or `--xray-composite`), writes under `--out-dir`:

  <prefix>_multilayer_over_photo.jpg  Color-coded multi-layer X-Ray contours + fill
                                      directly over the real photo, with legend &
                                      containment stats bar.
  <prefix>_multilayer_4up.jpg         2x2 quad comparison:
                                      1. Real Photo | 2. Multi-Layer X-Ray Render
                                      3. Color-Coded Multi-Layer Over Photo | 4. 50/50 Blend
  <prefix>_layer_structure.jpg        (when --structure supplied) isolated overlay
  <prefix>_layer_systems.jpg          (when --systems supplied) isolated overlay
  <prefix>_layer_interior.jpg         (when --interior supplied) isolated overlay
  <prefix>_multilayer_metrics.json    Per-layer active pixel counts, exterior containment
                                      protrusion ratio, and PASS/FAIL gate.

Layer color convention (aerospace multi-layer X-Ray standard):
  - Exterior Shell   (Layer0_Exterior):  Cyan    #22D3EE  (34, 211, 238)
  - Structure        (Skeleton_Struct):  Amber   #F59E0B  (245, 158, 11)
  - Systems/Gear/Eng (Skeleton_Systems): Magenta #EC4899  (236, 72, 153)
  - Interior/Cabin   (Layer1_Interior):  Emerald #10B981  (16, 185, 129)

Zero external dependencies beyond Python stdlib + Pillow.
"""

from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter

MAX_WIDTH_PX = 1400
MAX_BYTES = 250 * 1024

LAYER_SPECS: list[tuple[str, str, tuple[int, int, int], float]] = [
    ("exterior", "L0 Exterior", (34, 211, 238), 0.0),
    ("structure", "L1 Structure", (245, 158, 11), 0.32),
    ("systems", "L2 Systems/Prop/Gear", (236, 72, 153), 0.34),
    ("interior", "L3 Interior/Seats", (16, 185, 129), 0.34),
]
LAYER_MAP = {k: (label, rgb, fill_alpha) for k, label, rgb, fill_alpha in LAYER_SPECS}


def save_capped_jpeg(img: Image.Image, dst: Path, max_w: int = MAX_WIDTH_PX, max_bytes: int = MAX_BYTES) -> tuple[int, int, int]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    rgb = img.convert("RGB")
    w, h = rgb.size
    if w > max_w:
        nh = max(1, round(h * (max_w / w)))
        rgb = rgb.resize((max_w, nh), Image.Resampling.LANCZOS)
        w, h = rgb.size

    data = b""
    for q in (88, 82, 76, 70, 62, 54):
        buf = io.BytesIO()
        rgb.save(buf, format="JPEG", quality=q, optimize=True, progressive=True)
        data = buf.getvalue()
        if len(data) <= max_bytes:
            dst.write_bytes(data)
            return w, h, len(data)
    dst.write_bytes(data)
    return w, h, len(data)


def parse_rgb(raw: str | None) -> tuple[int, int, int] | None:
    if not raw:
        return None
    parts = [int(p.strip()) for p in raw.split(",")]
    if len(parts) != 3 or any(v < 0 or v > 255 for v in parts):
        raise ValueError(f"Invalid --backdrop-rgb: {raw!r} (expected R,G,B)")
    return (parts[0], parts[1], parts[2])


def detect_backdrop_rgb(img: Image.Image) -> tuple[int, int, int]:
    rgb = img.convert("RGB")
    w, h = rgb.size
    pts = [
        rgb.getpixel((0, 0)),
        rgb.getpixel((w - 1, 0)),
        rgb.getpixel((0, h - 1)),
        rgb.getpixel((w - 1, h - 1)),
    ]
    # Median per channel across the 4 corners.
    return tuple(sorted(p[c] for p in pts)[1] for c in range(3))  # type: ignore[return-value]


def extract_layer_mask(
    img: Image.Image,
    target_size: tuple[int, int],
    backdrop_rgb: tuple[int, int, int] | None = None,
    tolerance: int = 8,
) -> tuple[Image.Image, Image.Image]:
    """Return (resized_rgb, binary_mask_L) where 255 = active layer pixel."""
    if img.size != target_size:
        img = img.resize(target_size, Image.Resampling.LANCZOS)

    has_alpha = img.mode in ("RGBA", "LA")
    if has_alpha:
        rgba = img.convert("RGBA")
        alpha = rgba.getchannel("A")
        alpha_min, alpha_max = alpha.getextrema()
        if alpha_min < 250 and alpha_max > 16:
            mask = alpha.point(lambda v: 255 if v > 16 else 0, mode="L")
            return rgba.convert("RGB"), mask

    rgb = img.convert("RGB")
    # Support pre-computed binary grayscale masks directly.
    if img.mode == "L":
        mask = img.point(lambda v: 255 if v >= 128 else 0, mode="L")
        return rgb, mask

    bg = backdrop_rgb if backdrop_rgb is not None else detect_backdrop_rgb(rgb)
    bg_img = Image.new("RGB", target_size, bg)
    diff = ImageChops.difference(rgb, bg_img)
    r, g, b = diff.split()
    max_diff = ImageChops.lighter(ImageChops.lighter(r, g), b)
    mask = max_diff.point(lambda v: 255 if v > tolerance else 0, mode="L")
    return rgb, mask


def extract_edges(render_rgb: Image.Image, mask: Image.Image, thickness: int = 3) -> Image.Image:
    """Return crisp binary edge mask combining silhouette contour + internal detail edges."""
    # Silhouette boundary
    eroded = mask.filter(ImageFilter.MinFilter(3))
    sil_edge = ImageChops.subtract(mask, eroded)

    # Internal structural edges clipped strictly to the layer mask
    gray = render_rgb.convert("L")
    grad = gray.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 26 else 0, mode="L")
    internal_edge = ImageChops.darker(grad, mask)

    combined = ImageChops.lighter(sil_edge, internal_edge)
    if thickness >= 3:
        combined = combined.filter(ImageFilter.MaxFilter(thickness))
    return combined.point(lambda v: 255 if v >= 128 else 0, mode="L")


def tint_layer_onto(
    canvas: Image.Image,
    mask: Image.Image,
    edges: Image.Image,
    color: tuple[int, int, int],
    fill_alpha: float,
    edge_alpha: float = 0.92,
) -> Image.Image:
    out = canvas.convert("RGBA")
    if fill_alpha > 0.0:
        fill_layer = Image.new("RGBA", out.size, (*color, 0))
        a_scale = int(round(255 * fill_alpha))
        fill_alpha_img = mask.point(lambda v: a_scale if v >= 128 else 0, mode="L")
        fill_layer.putalpha(fill_alpha_img)
        out = Image.alpha_composite(out, fill_layer)

    edge_layer = Image.new("RGBA", out.size, (*color, 0))
    e_scale = int(round(255 * edge_alpha))
    edge_alpha_img = edges.point(lambda v: e_scale if v >= 128 else 0, mode="L")
    edge_layer.putalpha(edge_alpha_img)
    out = Image.alpha_composite(out, edge_layer)
    return out.convert("RGB")


def add_legend_bar(
    img: Image.Image,
    active_layers: list[str],
    metrics: dict[str, Any],
) -> Image.Image:
    w, h = img.size
    bar_h = 44
    out = Image.new("RGB", (w, h + bar_h), (11, 16, 28))
    out.paste(img, (0, 0))
    draw = ImageDraw.Draw(out)
    draw.line([(0, h), (w, h)], fill=(45, 65, 98), width=1)

    x = 14
    y = h + 13
    for key in active_layers:
        label, rgb, _ = LAYER_MAP[key]
        draw.rectangle([x, y, x + 16, y + 16], fill=rgb, outline=(226, 232, 240), width=1)
        x += 22
        text = label
        if key in metrics.get("layers", {}) and key != "exterior":
            lm = metrics["layers"][key]
            if lm.get("outsideExteriorPx") is not None:
                text += f" ({lm['protrusionRatio'] * 100:.2f}% out)"
        draw.text((x, y + 2), text, fill=(226, 232, 240))
        x += len(text) * 6 + 18

    status = metrics.get("result", "PASS")
    badge_color = (16, 185, 129) if status == "PASS" else (239, 68, 68)
    badge_text = f"CONTAINMENT: {status}"
    bw = len(badge_text) * 6 + 18
    bx = max(x + 8, w - bw - 14)
    draw.rounded_rectangle([bx, h + 10, bx + bw, h + 34], radius=6, fill=badge_color)
    draw.text((bx + 9, h + 16), badge_text, fill=(7, 11, 20))
    return out


def label_tile(img: Image.Image, title: str) -> Image.Image:
    out = img.copy()
    draw = ImageDraw.Draw(out)
    bw = min(out.width - 16, len(title) * 7 + 22)
    draw.rounded_rectangle([10, 10, 10 + bw, 36], radius=6, fill=(11, 16, 28))
    draw.text((20, 17), title, fill=(226, 232, 240))
    return out


def build_xray_multilayer_overlay(
    *,
    photo_path: Path,
    out_dir: Path,
    prefix: str = "xray_side_port",
    exterior_path: Path | None = None,
    structure_path: Path | None = None,
    systems_path: Path | None = None,
    interior_path: Path | None = None,
    xray_composite_path: Path | None = None,
    backdrop_rgb: tuple[int, int, int] | None = None,
    max_protrusion_ratio: float = 0.002,
    edge_thickness: int = 3,
) -> dict[str, Any]:
    if not photo_path.is_file():
        raise FileNotFoundError(f"Photo not found: {photo_path}")

    layer_paths: dict[str, Path] = {}
    for key, p in (
        ("exterior", exterior_path),
        ("structure", structure_path),
        ("systems", systems_path),
        ("interior", interior_path),
    ):
        if p is not None:
            if not p.is_file():
                raise FileNotFoundError(f"Layer render not found ({key}): {p}")
            layer_paths[key] = p

    if not layer_paths and xray_composite_path is None:
        raise ValueError("Provide at least one layer render (--exterior/--structure/--systems/--interior) or --xray-composite.")

    out_dir.mkdir(parents=True, exist_ok=True)
    photo = Image.open(photo_path).convert("RGB")
    target_size = photo.size

    masks: dict[str, Image.Image] = {}
    renders: dict[str, Image.Image] = {}
    edges: dict[str, Image.Image] = {}
    for key, p in layer_paths.items():
        with Image.open(p) as im:
            r_rgb, m_img = extract_layer_mask(im, target_size, backdrop_rgb=backdrop_rgb)
        renders[key] = r_rgb
        masks[key] = m_img
        edges[key] = extract_edges(r_rgb, m_img, thickness=edge_thickness)

    # Dilate exterior mask by 1px for anti-aliased boundary containment checks.
    ext_envelope = masks["exterior"].filter(ImageFilter.MaxFilter(3)) if "exterior" in masks else None

    layer_metrics: dict[str, dict[str, Any]] = {}
    all_pass = True

    def _count_white(mask_img: Image.Image) -> int:
        hist = mask_img.histogram()
        return sum(hist[128:])

    for key in ("exterior", "structure", "systems", "interior"):
        if key not in masks:
            continue
        active_px = _count_white(masks[key])
        if key == "exterior" or ext_envelope is None:
            layer_metrics[key] = {
                "activePx": active_px,
                "outsideExteriorPx": None if key != "exterior" else 0,
                "protrusionRatio": 0.0 if key == "exterior" else None,
                "pass": True,
            }
            continue
        inv_ext = ImageChops.invert(ext_envelope)
        outside = ImageChops.darker(masks[key], inv_ext)
        out_px = _count_white(outside)
        ratio = (out_px / active_px) if active_px > 0 else 0.0
        ok = ratio <= max_protrusion_ratio
        if not ok:
            all_pass = False
        layer_metrics[key] = {
            "activePx": active_px,
            "outsideExteriorPx": out_px,
            "protrusionRatio": round(ratio, 6),
            "pass": ok,
        }

    # Build synthetic combined X-Ray render if caller did not supply --xray-composite.
    if xray_composite_path is not None and xray_composite_path.is_file():
        xray_render = Image.open(xray_composite_path).convert("RGB")
        if xray_render.size != target_size:
            xray_render = xray_render.resize(target_size, Image.Resampling.LANCZOS)
    else:
        xray_render = Image.new("RGB", target_size, (10, 15, 26))
        for key, _, rgb, fill_a in LAYER_SPECS:
            if key in masks:
                xray_render = tint_layer_onto(
                    xray_render,
                    masks[key],
                    edges[key],
                    rgb,
                    fill_alpha=0.14 if key == "exterior" else max(fill_a, 0.45),
                    edge_alpha=0.95,
                )

    # Build multi-layer color-coded overlay directly over the real reference photo.
    multilayer_img = photo.copy()
    active_order: list[str] = []
    for key, _, rgb, fill_a in LAYER_SPECS:
        if key in masks:
            active_order.append(key)
            multilayer_img = tint_layer_onto(
                multilayer_img,
                masks[key],
                edges[key],
                rgb,
                fill_alpha=fill_a,
                edge_alpha=0.95 if key == "exterior" else 0.90,
            )

    if not active_order and xray_composite_path is not None:
        x_rgb, x_mask = extract_layer_mask(xray_render, target_size, backdrop_rgb=backdrop_rgb)
        x_edge = extract_edges(x_rgb, x_mask, thickness=edge_thickness)
        multilayer_img = tint_layer_onto(multilayer_img, x_mask, x_edge, (34, 211, 238), 0.18, 0.92)

    metrics: dict[str, Any] = {
        "prefix": prefix,
        "photo": str(photo_path),
        "dimensions": [target_size[0], target_size[1]],
        "maxProtrusionRatio": max_protrusion_ratio,
        "activeLayers": active_order,
        "layers": layer_metrics,
        "result": "PASS" if all_pass else "FAIL",
        "outputs": {},
    }

    multilayer_with_legend = add_legend_bar(multilayer_img, active_order, metrics)
    over_path = out_dir / f"{prefix}_multilayer_over_photo.jpg"
    save_capped_jpeg(multilayer_with_legend, over_path)
    metrics["outputs"]["multilayerOverPhoto"] = over_path.name

    # Build 50/50 blend and 2x2 4-up comparison plate.
    blend50 = Image.blend(photo, xray_render, 0.5)
    tw, th = min(target_size[0], 700), max(1, round(target_size[1] * (min(target_size[0], 700) / target_size[0])))
    q1 = label_tile(photo.resize((tw, th), Image.Resampling.LANCZOS), "1. Real Reference Photo")
    q2 = label_tile(xray_render.resize((tw, th), Image.Resampling.LANCZOS), "2. Multi-Layer X-Ray Render")
    q3 = label_tile(multilayer_img.resize((tw, th), Image.Resampling.LANCZOS), "3. Multi-Layer Overlay on Photo")
    q4 = label_tile(blend50.resize((tw, th), Image.Resampling.LANCZOS), "4. 50/50 X-Ray Over Photo Blend")

    quad = Image.new("RGB", (tw * 2, th * 2), (11, 16, 28))
    quad.paste(q1, (0, 0))
    quad.paste(q2, (tw, 0))
    quad.paste(q3, (0, th))
    quad.paste(q4, (tw, th))
    quad_with_legend = add_legend_bar(quad, active_order, metrics)
    quad_path = out_dir / f"{prefix}_multilayer_4up.jpg"
    save_capped_jpeg(quad_with_legend, quad_path)
    metrics["outputs"]["multilayer4up"] = quad_path.name

    # Save isolated per-layer overlays over the photo for internal layers.
    per_layer_outputs: dict[str, str] = {}
    for key in ("structure", "systems", "interior"):
        if key not in masks:
            continue
        _, rgb, fill_a = LAYER_MAP[key]
        iso = photo.copy()
        iso_layers = []
        if "exterior" in masks:
            iso = tint_layer_onto(iso, masks["exterior"], edges["exterior"], LAYER_MAP["exterior"][1], 0.0, 0.75)
            iso_layers.append("exterior")
        iso = tint_layer_onto(iso, masks[key], edges[key], rgb, fill_alpha=max(fill_a, 0.34), edge_alpha=0.95)
        iso_layers.append(key)
        iso_bar = add_legend_bar(iso, iso_layers, metrics)
        iso_path = out_dir / f"{prefix}_layer_{key}.jpg"
        save_capped_jpeg(iso_bar, iso_path)
        per_layer_outputs[key] = iso_path.name
    metrics["outputs"]["perLayer"] = per_layer_outputs

    metrics_path = out_dir / f"{prefix}_multilayer_metrics.json"
    metrics_path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    metrics["outputs"]["metricsJson"] = metrics_path.name
    return metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--photo", required=True, type=Path, help="Real reference photo path")
    ap.add_argument("--out-dir", required=True, type=Path, help="Output directory for X-Ray diff plates")
    ap.add_argument("--prefix", default="xray_side_port", help="Filename prefix (default: xray_side_port)")
    ap.add_argument("--exterior", type=Path, default=None, help="Exterior layer render or silhouette mask")
    ap.add_argument("--structure", type=Path, default=None, help="Internal structure layer render (frames, ribs, spars)")
    ap.add_argument("--systems", type=Path, default=None, help="Propulsion, gear, fuel & avionics layer render")
    ap.add_argument("--interior", type=Path, default=None, help="Cockpit & passenger cabin seating layer render")
    ap.add_argument("--xray-composite", type=Path, default=None, help="Optional combined X-Ray glass/slice render")
    ap.add_argument("--backdrop-rgb", type=str, default=None, help="Optional backdrop RGB 'R,G,B' (auto-detected if omitted)")
    ap.add_argument("--max-protrusion-ratio", type=float, default=0.002, help="Max fraction of internal layer pixels allowed outside exterior mask")
    ap.add_argument("--edge-thickness", type=int, default=3, choices=[1, 3, 5], help="Overlay edge stroke width in pixels")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if any internal layer protrudes outside exterior mask")
    args = ap.parse_args(argv)

    metrics = build_xray_multilayer_overlay(
        photo_path=args.photo,
        out_dir=args.out_dir,
        prefix=args.prefix,
        exterior_path=args.exterior,
        structure_path=args.structure,
        systems_path=args.systems,
        interior_path=args.interior,
        xray_composite_path=args.xray_composite,
        backdrop_rgb=parse_rgb(args.backdrop_rgb),
        max_protrusion_ratio=args.max_protrusion_ratio,
        edge_thickness=args.edge_thickness,
    )
    print(json.dumps(metrics, indent=2))
    if args.strict and metrics["result"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
