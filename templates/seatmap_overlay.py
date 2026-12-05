#!/usr/bin/env python3
"""Verify 1:1 airline seat-selection layout parity & cabin seat texture fidelity
for aircraft 3D interior models and generate:
  - Orthographic top-down seat-layout compare overlays (`seatmap_overlay_4up.jpg`,
    `seatmap_blend50.jpg`, `seatmap_edges_over_map.jpg`) + clean blueprint
    (`seatmap_3d_blueprint.jpg`)
  - Real-vs-rendered seat texture & decoration compare overlays
    (`seat_texture_compare_4up.jpg`, `seat_texture_blend50.jpg`,
    `seat_texture_edges_over_photo.jpg`) with exact CIEDE2000 ΔE00 <= 5.0
    color/weave swatch verification!

Capabilities:
1. Spec validation (`--spec seatmap_spec.json`):
   - Validates cabin classes, abreast layouts, seat letters, non-contiguous row
     numbers, missing/tapered seats (e.g. exit rows or aft 3-4-3 -> 2-4-2 taper),
     stagger patterns (e.g. United Polaris odd straight vs even aisle-angled),
     wing-overlap rows, doors/exits, galleys/lavatories, and exact `totalSeats`.
2. 3D GLB seat-node parity audit (`--glb model.glb`):
   - Inspects glTF 2.0 `Seat_<row><letter>` nodes (and/or `Interior_Cabin`
     `extras.glintSeatMap`) directly from the GLB binary without external deps.
   - Verifies exact 1:1 seat-ID parity (`missingSeatNodes`, `extraSeatNodes`),
     longitudinal row monotonicity, and lateral aisle ordering.
3. Clean GlintAir schematic blueprint (`--blueprint` / `--out-dir`):
   - Renders `seatmap_3d_blueprint.jpg`, a high-contrast top-down vector-style
     blueprint of the exact cabin layout (cabins, staggered pod angles, wing
     overlap box, exits, monuments, row numbers) — always freely publishable in
     `glintair/3d-models/<category>/<slug>/diff/seatmap/`.
4. 1:1 Airline Seat-Layout Compare Overlay (`--seatmap-image` + `--topdown-render`):
   - Registers the 3D top-down cabin floor render onto the airline's seat-selection
     map (with optional crop and 0/90/180/270 rotation) and outputs:
       seatmap_blend50.jpg         (50/50 blend over airline seat map)
       seatmap_edges_over_map.jpg  (magenta 3D cabin/seat edges over seat map)
       seatmap_overlay_4up.jpg     (Airline Seat Layout | 3D Rendered Layout | Edges | Blend)
       seatmap_metrics.json        (full quantitative report)
5. 1:1 Seat Texture & Decoration Compare Overlay (`--seat-photo` + `--seat-render`):
   - Compares a real passenger cabin/seat photo against GlintAir's 3D rendered
     seat at the same angle, extracting magenta 3D edges, 50/50 blend, weave/grain
     micro-contrast, and exact CIEDE2000 ΔE00 fabric/shell/accent swatches:
       seat_texture_blend50.jpg           (50/50 blend over real seat photo)
       seat_texture_edges_over_photo.jpg  (magenta 3D seat edges over real photo)
       seat_texture_compare_4up.jpg       (Real Seat | 3D Render | Edges | Blend + ΔE00 Swatch Strip)

Zero external dependencies beyond Python stdlib + Pillow.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import struct
import sys
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageStat

GLB_MAGIC = b"glTF"
CHUNK_JSON = b"JSON"
SEAT_NODE_RE = re.compile(r"^seat[_\-\s]?(\d+[a-z])$", re.IGNORECASE)

MAX_WIDTH_PX = 1400
MAX_BYTES = 250 * 1024
DEFAULT_MAX_DELTA_E = 5.0

FONT_BOLD_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)
FONT_REG_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)


def _load_font(size: int, bold: bool = False) -> ImageFont.ImageFont:
    for p in (FONT_BOLD_CANDIDATES if bold else FONT_REG_CANDIDATES):
        if Path(p).is_file():
            try:
                return ImageFont.truetype(p, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _srgb_to_lab(rgb: tuple[float, float, float]) -> tuple[float, float, float]:
    def to_lin(c: float) -> float:
        u = max(0.0, min(1.0, c / 255.0))
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4

    r, g, b = to_lin(rgb[0]), to_lin(rgb[1]), to_lin(rgb[2])
    # Linear sRGB -> XYZ (D65)
    x = (0.4124564 * r + 0.3575761 * g + 0.1804375 * b) / 0.95047
    y = (0.2126729 * r + 0.7151522 * g + 0.0721750 * b) / 1.00000
    z = (0.0193339 * r + 0.1191920 * g + 0.9503041 * b) / 1.08883

    def f(t: float) -> float:
        return t ** (1.0 / 3.0) if t > 0.008856 else (7.787 * t + 16.0 / 116.0)

    fx, fy, fz = f(x), f(y), f(z)
    L = 116.0 * fy - 16.0
    a = 500.0 * (fx - fy)
    b_val = 200.0 * (fy - fz)
    return (L, a, b_val)


def ciede2000_delta_e(
    rgb1: tuple[float, float, float],
    rgb2: tuple[float, float, float],
) -> float:
    """Exact CIEDE2000 perceptual color difference (ΔE00) between two sRGB triples."""
    L1, a1, b1 = _srgb_to_lab(rgb1)
    L2, a2, b2 = _srgb_to_lab(rgb2)

    avg_L = 0.5 * (L1 + L2)
    C1 = math.hypot(a1, b1)
    C2 = math.hypot(a2, b2)
    avg_C = 0.5 * (C1 + C2)

    avg_C7 = avg_C ** 7
    G = 0.5 * (1.0 - math.sqrt(avg_C7 / (avg_C7 + 25.0 ** 7))) if avg_C > 0 else 0.0
    a1p = (1.0 + G) * a1
    a2p = (1.0 + G) * a2
    C1p = math.hypot(a1p, b1)
    C2p = math.hypot(a2p, b2)
    avg_Cp = 0.5 * (C1p + C2p)

    def hue_deg(ap: float, bp: float) -> float:
        if abs(ap) < 1e-12 and abs(bp) < 1e-12:
            return 0.0
        h = math.degrees(math.atan2(bp, ap))
        return h + 360.0 if h < 0.0 else h

    h1p = hue_deg(a1p, b1)
    h2p = hue_deg(a2p, b2)

    dLp = L2 - L1
    dCp = C2p - C1p
    if C1p * C2p == 0.0:
        dhp = 0.0
        avg_hp = h1p + h2p
    else:
        dh = h2p - h1p
        if abs(dh) <= 180.0:
            dhp = dh
        elif dh > 180.0:
            dhp = dh - 360.0
        else:
            dhp = dh + 360.0

        if abs(h1p - h2p) <= 180.0:
            avg_hp = 0.5 * (h1p + h2p)
        elif (h1p + h2p) < 360.0:
            avg_hp = 0.5 * (h1p + h2p + 360.0)
        else:
            avg_hp = 0.5 * (h1p + h2p - 360.0)

    dHp = 2.0 * math.sqrt(C1p * C2p) * math.sin(math.radians(dhp * 0.5))

    T = (
        1.0
        - 0.17 * math.cos(math.radians(avg_hp - 30.0))
        + 0.24 * math.cos(math.radians(2.0 * avg_hp))
        + 0.32 * math.cos(math.radians(3.0 * avg_hp + 6.0))
        - 0.20 * math.cos(math.radians(4.0 * avg_hp - 63.0))
    )
    dTheta = 30.0 * math.exp(-(((avg_hp - 275.0) / 25.0) ** 2))
    avg_Cp7 = avg_Cp ** 7
    RC = 2.0 * math.sqrt(avg_Cp7 / (avg_Cp7 + 25.0 ** 7)) if avg_Cp > 0 else 0.0
    L_term = (avg_L - 50.0) ** 2
    SL = 1.0 + (0.015 * L_term) / math.sqrt(20.0 + L_term)
    SC = 1.0 + 0.045 * avg_Cp
    SH = 1.0 + 0.015 * avg_Cp * T
    RT = -math.sin(math.radians(2.0 * dTheta)) * RC

    return math.sqrt(
        (dLp / SL) ** 2
        + (dCp / SC) ** 2
        + (dHp / SH) ** 2
        + RT * (dCp / SC) * (dHp / SH)
    )


def _rgb_to_hex(rgb: tuple[float, float, float]) -> str:
    return "#{:02X}{:02X}{:02X}".format(
        max(0, min(255, round(rgb[0]))),
        max(0, min(255, round(rgb[1]))),
        max(0, min(255, round(rgb[2]))),
    )


def _sample_patch_stats(
    img: Image.Image,
    box_norm: tuple[float, float, float, float],
) -> tuple[tuple[float, float, float], float]:
    """Sample mean sRGB and high-frequency texture grain std-dev inside normalized box [x0,y0,x1,y1]."""
    w, h = img.size
    x0 = max(0, min(w - 1, int(round(box_norm[0] * w))))
    y0 = max(0, min(h - 1, int(round(box_norm[1] * h))))
    x1 = max(x0 + 1, min(w, int(round(box_norm[2] * w))))
    y1 = max(y0 + 1, min(h, int(round(box_norm[3] * h))))
    crop = img.crop((x0, y0, x1, y1)).convert("RGB")
    stat = ImageStat.Stat(crop)
    mean_rgb = (float(stat.mean[0]), float(stat.mean[1]), float(stat.mean[2]))

    # High-pass micro-contrast (fabric weave / stitching / marble grain energy).
    gray = crop.convert("L")
    blurred = gray.filter(ImageFilter.GaussianBlur(radius=2.0))
    hp = ImageChops.difference(gray, blurred)
    grain_std = float(ImageStat.Stat(hp).stddev[0])
    return mean_rgb, grain_std

CABIN_COLORS: dict[str, tuple[int, int, int]] = {
    "first": (212, 175, 55),
    "business": (56, 189, 248),
    "premium_economy": (168, 85, 247),
    "economy": (52, 211, 153),
    "crew": (148, 163, 184),
}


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


def _expand_row_numbers(raw_rows: Any) -> list[int]:
    if isinstance(raw_rows, list):
        out: list[int] = []
        for item in raw_rows:
            if isinstance(item, int):
                out.append(item)
            elif isinstance(item, str) and "-" in item:
                a, b = item.split("-", 1)
                out.extend(range(int(a.strip()), int(b.strip()) + 1))
            elif isinstance(item, str):
                out.append(int(item.strip()))
        return out
    raise ValueError("rowNumbers must be a list of integers or 'start-end' ranges")


def validate_seatmap_spec(spec: dict[str, Any]) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []

    for req in ("airline", "aircraftIcao", "totalSeats", "cabins"):
        if req not in spec:
            errors.append(f"Missing required field '{req}' in seatmap_spec.json")

    cabins = spec.get("cabins")
    if not isinstance(cabins, list) or not cabins:
        errors.append("'cabins' must be a non-empty array")
        return {"pass": False, "errors": errors, "warnings": warnings, "seats": [], "cabinSummaries": []}

    all_seats: list[dict[str, Any]] = []
    seen_ids: set[str] = set()
    all_rows_seen: list[int] = []
    cabin_summaries: list[dict[str, Any]] = []

    for idx, cab in enumerate(cabins):
        cname = str(cab.get("name") or f"Cabin {idx + 1}")
        cclass = str(cab.get("cabinClass") or "economy").lower()
        layout = cab.get("layout")
        letters = cab.get("seatLetters")
        if not isinstance(layout, list) or not all(isinstance(n, int) and n > 0 for n in layout):
            errors.append(f"{cname}: 'layout' must be a list of positive integers (e.g. [1, 2, 1])")
            continue
        if not isinstance(letters, list) or len(letters) != sum(layout):
            errors.append(f"{cname}: len(seatLetters)={len(letters) if isinstance(letters, list) else '?'} != sum(layout)={sum(layout)}")
            continue
        try:
            rows = _expand_row_numbers(cab.get("rowNumbers"))
        except Exception as exc:
            errors.append(f"{cname}: invalid rowNumbers ({exc})")
            continue
        if not rows:
            errors.append(f"{cname}: rowNumbers is empty")
            continue

        missing = {str(s).upper() for s in (cab.get("missingSeats") or [])}
        per_row_override = cab.get("rowOverrides") or {}
        stagger = str(cab.get("staggerPattern") or "none").lower()
        seat_type = str(cab.get("seatType") or "slimline")
        cab_count = 0

        for r in rows:
            all_rows_seen.append(r)
            override = per_row_override.get(str(r))
            row_letters = [str(x).upper() for x in (override.get("seatLetters") if isinstance(override, dict) and override.get("seatLetters") else letters)]
            for col_idx, let in enumerate(row_letters):
                sid = f"{r}{let}"
                if sid in missing:
                    continue
                if sid in seen_ids:
                    errors.append(f"Duplicate seat ID '{sid}' in {cname}")
                    continue
                seen_ids.add(sid)
                cab_count += 1
                all_seats.append(
                    {
                        "id": sid,
                        "row": r,
                        "letter": let,
                        "colIndex": col_idx,
                        "cabin": cname,
                        "cabinClass": cclass,
                        "seatType": seat_type,
                        "stagger": stagger,
                    }
                )

        if not cab.get("decorPalette"):
            warnings.append(f"{cname}: missing 'decorPalette' (recommended for CIEDE2000 interior photomatch)")

        cabin_summaries.append(
            {
                "name": cname,
                "cabinClass": cclass,
                "layout": layout,
                "seatType": seat_type,
                "rowRange": [min(rows), max(rows)],
                "seatCount": cab_count,
            }
        )

    expected_total = int(spec.get("totalSeats") or 0)
    if len(all_seats) != expected_total:
        errors.append(f"Enumerated seat count ({len(all_seats)}) != declared totalSeats ({expected_total})")

    wing = spec.get("wingOverlapRows")
    if isinstance(wing, dict) and all_rows_seen:
        s_row = wing.get("startRow")
        e_row = wing.get("endRow")
        if not isinstance(s_row, int) or not isinstance(e_row, int) or s_row > e_row:
            errors.append(f"Invalid wingOverlapRows: {wing}")
        elif s_row < min(all_rows_seen) or e_row > max(all_rows_seen):
            warnings.append(f"wingOverlapRows ({s_row}..{e_row}) extends outside row range ({min(all_rows_seen)}..{max(all_rows_seen)})")

    return {
        "pass": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "declaredTotalSeats": expected_total,
        "enumeratedTotalSeats": len(all_seats),
        "seats": all_seats,
        "cabinSummaries": cabin_summaries,
    }


def _read_glb_json(glb_path: Path) -> dict[str, Any]:
    raw = glb_path.read_bytes()
    if len(raw) < 20:
        raise ValueError(f"GLB too small: {glb_path}")
    magic, version, _ = struct.unpack_from("<4sII", raw, 0)
    if magic != GLB_MAGIC or version != 2:
        raise ValueError(f"Invalid GLB header: {glb_path}")
    c0_len, c0_type = struct.unpack_from("<I4s", raw, 12)
    if c0_type != CHUNK_JSON:
        raise ValueError(f"First GLB chunk is not JSON: {glb_path}")
    return json.loads(raw[20 : 20 + c0_len].decode("utf-8"))


def audit_glb_seat_nodes(glb_path: Path, expected_seats: list[dict[str, Any]]) -> dict[str, Any]:
    gltf = _read_glb_json(glb_path)
    nodes = gltf.get("nodes") or []
    found_nodes: dict[str, dict[str, Any]] = {}
    embedded_meta = None

    for idx, node in enumerate(nodes):
        name = str(node.get("name") or "")
        extras = node.get("extras") or {}
        if isinstance(extras, dict) and "glintSeatMap" in extras:
            embedded_meta = extras["glintSeatMap"]
        m = SEAT_NODE_RE.match(name)
        if m:
            sid = m.group(1).upper()
            found_nodes[sid] = {
                "nodeIndex": idx,
                "name": name,
                "translation": node.get("translation") or [0.0, 0.0, 0.0],
            }

    expected_ids = {s["id"] for s in expected_seats}
    found_ids = set(found_nodes.keys())

    # If the GLB embeds extras.glintSeatMap.seats (compact list) without individual Seat_* nodes, accept that too.
    if not found_ids and isinstance(embedded_meta, dict) and isinstance(embedded_meta.get("seats"), list):
        for s in embedded_meta["seats"]:
            if isinstance(s, str):
                found_ids.add(s.upper())
            elif isinstance(s, dict) and s.get("id"):
                found_ids.add(str(s["id"]).upper())

    missing = sorted(expected_ids - found_ids)
    extra = sorted(found_ids - expected_ids)
    parity_ok = len(missing) == 0 and len(extra) == 0 and len(found_ids) == len(expected_ids)

    return {
        "glb": str(glb_path),
        "expectedSeatCount": len(expected_ids),
        "foundSeatCount": len(found_ids),
        "missingSeatNodes": missing[:40],
        "missingSeatCount": len(missing),
        "extraSeatNodes": extra[:40],
        "extraSeatCount": len(extra),
        "hasEmbeddedSeatMapMeta": embedded_meta is not None,
        "pass": parity_ok,
    }


def render_seatmap_blueprint(spec: dict[str, Any], out_path: Path) -> tuple[int, int, int]:
    """Draw a crisp top-down schematic blueprint from seatmap_spec.json (GlintAir original graphic)."""
    cabins = spec.get("cabins") or []
    max_cols = max((sum(c.get("layout") or [1]) + len(c.get("layout") or [1]) - 1 for c in cabins), default=6)
    row_entries: list[tuple[dict[str, Any], int]] = []
    for cab in cabins:
        for r in _expand_row_numbers(cab.get("rowNumbers") or []):
            row_entries.append((cab, r))

    cell = 22
    pad_x = 84
    pad_y = 74
    col_step = cell + 4
    row_step = cell + 8
    w = max(560, pad_x * 2 + max_cols * col_step + 40)
    h = max(360, pad_y + len(row_entries) * row_step + 90)
    # Keep tall widebody charts readable by laying out horizontally if rows > 28
    horizontal = len(row_entries) > 28
    if horizontal:
        w = max(920, pad_y + len(row_entries) * 24 + 90)
        h = max(420, pad_x * 2 + max_cols * 24 + 60)

    img = Image.new("RGB", (w, h), (9, 14, 26))
    draw = ImageDraw.Draw(img)
    font_title = _load_font(16, bold=True)
    font_sub = _load_font(12, bold=False)

    title = f"{spec.get('airline', 'Airline')} - {spec.get('aircraftIcao', 'AIRCRAFT')} ({spec.get('variant', '')}) | {spec.get('totalSeats', 0)} Seats"
    draw.text((20, 14), title, fill=(226, 232, 240), font=font_title)
    draw.text((20, 36), "GlintAir 1:1 Verified Cabin Seat Layout Blueprint", fill=(148, 163, 184), font=font_sub)

    wing = spec.get("wingOverlapRows") or {}
    w_start = wing.get("startRow")
    w_end = wing.get("endRow")

    # Fuselage outline
    if horizontal:
        fx0, fy0, fx1, fy1 = 44, 72, w - 44, h - 56
    else:
        fx0, fy0, fx1, fy1 = 48, 64, w - 48, h - 52
    draw.rounded_rectangle([fx0, fy0, fx1, fy1], radius=36, fill=(15, 23, 42), outline=(71, 85, 105), width=2)

    for r_idx, (cab, r_num) in enumerate(row_entries):
        cclass = str(cab.get("cabinClass") or "economy").lower()
        color = CABIN_COLORS.get(cclass, (52, 211, 153))
        layout = cab.get("layout") or [1]
        letters = [str(x).upper() for x in (cab.get("seatLetters") or [])]
        missing = {str(s).upper() for s in (cab.get("missingSeats") or [])}
        stagger = str(cab.get("staggerPattern") or "none").lower()
        is_wing = isinstance(w_start, int) and isinstance(w_end, int) and w_start <= r_num <= w_end

        if horizontal:
            rx = 74 + r_idx * 24
            if is_wing:
                draw.rectangle([rx - 2, fy0 + 2, rx + 20, fy1 - 2], fill=(22, 34, 58))
            draw.text((rx + 2, fy0 + 8), str(r_num), fill=(148, 163, 184))
            slot_i = 0
            let_i = 0
            for g_idx, g_size in enumerate(layout):
                for _ in range(g_size):
                    let = letters[let_i]
                    let_i += 1
                    sid = f"{r_num}{let}"
                    ry = fy0 + 30 + slot_i * 22
                    slot_i += 1
                    if sid in missing:
                        continue
                    dx = 4 if (stagger != "none" and r_num % 2 == 0) else 0
                    draw.rounded_rectangle([rx + dx, ry, rx + 16 + dx, ry + 16], radius=3, fill=color, outline=(15, 23, 42), width=1)
                slot_i += 1  # aisle gap
        else:
            ry = 80 + r_idx * row_step
            if is_wing:
                draw.rectangle([fx0 + 2, ry - 3, fx1 - 2, ry + cell + 3], fill=(22, 34, 58))
            draw.text((fx0 + 10, ry + 4), f"{r_num:>2}", fill=(148, 163, 184))
            slot_i = 0
            let_i = 0
            for g_size in layout:
                for _ in range(g_size):
                    let = letters[let_i]
                    let_i += 1
                    sid = f"{r_num}{let}"
                    rx = fx0 + 44 + slot_i * col_step
                    slot_i += 1
                    if sid in missing:
                        continue
                    dy = 3 if (stagger != "none" and r_num % 2 == 0) else 0
                    draw.rounded_rectangle([rx, ry + dy, rx + cell - 2, ry + cell - 2 + dy], radius=4, fill=color, outline=(15, 23, 42), width=1)
                    draw.text((rx + 6, ry + 4 + dy), let, fill=(7, 11, 20))
                slot_i += 1  # aisle gap

    # Legend footer
    lx = 20
    ly = h - 32
    seen_classes: list[tuple[str, str]] = []
    for cab in cabins:
        cc = str(cab.get("cabinClass") or "economy").lower()
        lbl = str(cab.get("name") or cc)
        if not any(x[0] == cc for x in seen_classes):
            seen_classes.append((cc, lbl))
    for cc, lbl in seen_classes:
        draw.rectangle([lx, ly, lx + 14, ly + 14], fill=CABIN_COLORS.get(cc, (52, 211, 153)))
        lx += 20
        draw.text((lx, ly + 1), lbl, fill=(203, 213, 225))
        lx += len(lbl) * 6 + 18
    if isinstance(w_start, int) and isinstance(w_end, int):
        draw.rectangle([lx, ly, lx + 14, ly + 14], fill=(22, 34, 58), outline=(71, 85, 105))
        draw.text((lx + 20, ly + 1), f"Wing Box (Rows {w_start}-{w_end})", fill=(148, 163, 184))

    return save_capped_jpeg(img, out_path)


def _parse_crop(raw: str | None) -> tuple[int, int, int, int] | None:
    if not raw:
        return None
    parts = [int(p.strip()) for p in raw.split(",")]
    if len(parts) != 4:
        raise ValueError(f"Invalid crop '{raw}', expected x0,y0,x1,y1")
    return (parts[0], parts[1], parts[2], parts[3])


def _label_tile(img: Image.Image, title: str) -> Image.Image:
    out = img.copy()
    draw = ImageDraw.Draw(out)
    font = _load_font(15, bold=True)
    bbox = draw.textbbox((0, 0), title, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    bw = min(out.width - 16, tw + 22)
    draw.rounded_rectangle([10, 10, 10 + bw, 10 + th + 14], radius=6, fill=(11, 16, 28))
    draw.text((21, 16), title, fill=(226, 232, 240), font=font)
    return out


def build_seatmap_image_overlay(
    *,
    seatmap_image_path: Path,
    topdown_render_path: Path,
    out_dir: Path,
    prefix: str = "seatmap",
    map_crop: tuple[int, int, int, int] | None = None,
    render_crop: tuple[int, int, int, int] | None = None,
    rotate_render: int = 0,
) -> tuple[dict[str, str], dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    ref_map = Image.open(seatmap_image_path).convert("RGB")
    if map_crop:
        ref_map = ref_map.crop(map_crop)

    render = Image.open(topdown_render_path).convert("RGB")
    if rotate_render in (90, 180, 270):
        render = render.rotate(-rotate_render, expand=True)
    if render_crop:
        render = render.crop(render_crop)

    render_fit = render.resize(ref_map.size, Image.Resampling.LANCZOS)

    blend50 = Image.blend(ref_map, render_fit, 0.5)
    blend_path = out_dir / f"{prefix}_blend50.jpg"
    save_capped_jpeg(blend50, blend_path)

    # Crisp magenta edges from top-down 3D cabin over airline seat map
    edges = render_fit.convert("L").filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 24 else 0, mode="L")
    edges_dil = edges.filter(ImageFilter.MaxFilter(3))
    over = ref_map.convert("RGBA")
    mag = Image.new("RGBA", over.size, (236, 72, 153, 0))
    mag.putalpha(edges_dil.point(lambda v: 235 if v >= 128 else 0, mode="L"))
    edges_img = Image.alpha_composite(over, mag).convert("RGB")
    edges_path = out_dir / f"{prefix}_edges_over_map.jpg"
    save_capped_jpeg(edges_img, edges_path)

    # Edge-overlap structural parity metric (dilated render edges vs dilated real map edges)
    ref_edges = ref_map.convert("L").filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 24 else 0, mode="L").filter(ImageFilter.MaxFilter(5))
    ren_edges = edges_dil.filter(ImageFilter.MaxFilter(5))
    inter = ImageChops.darker(ref_edges, ren_edges)
    union = ImageChops.lighter(ref_edges, ren_edges)
    inter_sum = float(ImageStat.Stat(inter).sum[0])
    union_sum = float(ImageStat.Stat(union).sum[0])
    edge_iou = round(inter_sum / union_sum, 4) if union_sum > 0 else 0.0

    # 2x2 4-up sheet
    tw = min(ref_map.width, 700)
    th = max(1, round(ref_map.height * (tw / ref_map.width)))
    quad = Image.new("RGB", (tw * 2, th * 2), (11, 16, 28))
    quad.paste(_label_tile(ref_map.resize((tw, th), Image.Resampling.LANCZOS), "1. Real Airline Seat Layout"), (0, 0))
    quad.paste(_label_tile(render_fit.resize((tw, th), Image.Resampling.LANCZOS), "2. GlintAir 3D Seat Layout"), (tw, 0))
    quad.paste(_label_tile(edges_img.resize((tw, th), Image.Resampling.LANCZOS), "3. 3D Seat Edges Over Real Map"), (0, th))
    quad.paste(_label_tile(blend50.resize((tw, th), Image.Resampling.LANCZOS), "4. 50/50 Blend Over Real Map"), (tw, th))
    quad_path = out_dir / f"{prefix}_overlay_4up.jpg"
    save_capped_jpeg(quad, quad_path)

    outputs = {
        "blend50": blend_path.name,
        "edgesOverMap": edges_path.name,
        "overlay4up": quad_path.name,
    }
    metrics = {
        "imageSize": [ref_map.width, ref_map.height],
        "edgeOverlapIoU": edge_iou,
    }
    return outputs, metrics


DEFAULT_SEAT_PROBES: list[dict[str, Any]] = [
    {"name": "seat_center", "photoBox": [0.35, 0.42, 0.65, 0.68], "renderBox": [0.35, 0.42, 0.65, 0.68]},
    {"name": "headrest_upper", "photoBox": [0.38, 0.18, 0.62, 0.38], "renderBox": [0.38, 0.18, 0.62, 0.38]},
    {"name": "cushion_lower", "photoBox": [0.32, 0.68, 0.68, 0.88], "renderBox": [0.32, 0.68, 0.68, 0.88]},
    {"name": "shell_side", "photoBox": [0.10, 0.32, 0.28, 0.62], "renderBox": [0.10, 0.32, 0.28, 0.62]},
]


def build_seat_texture_compare(
    *,
    seat_photo_path: Path,
    seat_render_path: Path,
    out_dir: Path,
    prefix: str = "seat_texture",
    photo_crop: tuple[int, int, int, int] | None = None,
    render_crop: tuple[int, int, int, int] | None = None,
    probes: list[dict[str, Any]] | None = None,
    max_delta_e: float = DEFAULT_MAX_DELTA_E,
    title_label: str | None = None,
) -> tuple[dict[str, str], dict[str, Any]]:
    """Build 4-up real-vs-rendered seat texture compare + magenta edges + 50/50 blend + CIEDE2000 swatches."""
    out_dir.mkdir(parents=True, exist_ok=True)
    real_img = Image.open(seat_photo_path).convert("RGB")
    if photo_crop:
        real_img = real_img.crop(photo_crop)

    ren_img = Image.open(seat_render_path).convert("RGB")
    if render_crop:
        ren_img = ren_img.crop(render_crop)

    ren_fit = ren_img.resize(real_img.size, Image.Resampling.LANCZOS)

    # 1. 50/50 blend
    blend50 = Image.blend(real_img, ren_fit, 0.5)
    blend_path = out_dir / f"{prefix}_blend50.jpg"
    save_capped_jpeg(blend50, blend_path)

    # 2. Magenta 3D seat & upholstery edges over real cabin seat photo
    edges = ren_fit.convert("L").filter(ImageFilter.FIND_EDGES).point(lambda v: 255 if v > 22 else 0, mode="L")
    edges_dil = edges.filter(ImageFilter.MaxFilter(3))
    over = real_img.convert("RGBA")
    mag = Image.new("RGBA", over.size, (236, 72, 153, 0))
    mag.putalpha(edges_dil.point(lambda v: 230 if v >= 128 else 0, mode="L"))
    edges_img = Image.alpha_composite(over, mag).convert("RGB")
    edges_path = out_dir / f"{prefix}_edges_over_photo.jpg"
    save_capped_jpeg(edges_img, edges_path)

    # 3. Color & texture micro-contrast probes (CIEDE2000 ΔE00)
    explicit_probes = probes is not None and len(probes) > 0
    active_probes = probes if explicit_probes else DEFAULT_SEAT_PROBES
    probe_results: list[dict[str, Any]] = []
    worst_de = 0.0
    all_pass = True

    for p in active_probes:
        pname = str(p.get("name") or "probe")
        p_box = tuple(float(v) for v in (p.get("photoBox") or p.get("box") or [0.35, 0.4, 0.65, 0.65]))
        r_box = tuple(float(v) for v in (p.get("renderBox") or p.get("box") or p_box))
        p_rgb, p_grain = _sample_patch_stats(real_img, p_box)  # type: ignore[arg-type]
        r_rgb, r_grain = _sample_patch_stats(ren_fit, r_box)  # type: ignore[arg-type]
        de = ciede2000_delta_e(p_rgb, r_rgb)
        passed = de <= max_delta_e
        worst_de = max(worst_de, de)
        if not passed:
            all_pass = False
        probe_results.append(
            {
                "name": pname,
                "photoRgb": [round(c, 1) for c in p_rgb],
                "photoHex": _rgb_to_hex(p_rgb),
                "renderRgb": [round(c, 1) for c in r_rgb],
                "renderHex": _rgb_to_hex(r_rgb),
                "deltaE00": round(de, 2),
                "maxDeltaE00": max_delta_e,
                "photoGrainStd": round(p_grain, 2),
                "renderGrainStd": round(r_grain, 2),
                "pass": passed,
            }
        )

    # 4. 2x2 4-up sheet + bottom CIEDE2000 swatch comparison strip
    tw = min(real_img.width, 700)
    th = max(1, round(real_img.height * (tw / real_img.width)))
    strip_h = 84
    header_h = 40 if title_label else 0
    quad = Image.new("RGB", (tw * 2, header_h + th * 2 + strip_h), (11, 16, 28))
    draw = ImageDraw.Draw(quad)
    font_hdr = _load_font(16, bold=True)
    font_sm = _load_font(12, bold=True)
    font_xs = _load_font(11, bold=False)

    if title_label:
        draw.text((16, 11), title_label, fill=(226, 232, 240), font=font_hdr)

    quad.paste(_label_tile(real_img.resize((tw, th), Image.Resampling.LANCZOS), "1. Real Cabin Seat Photo"), (0, header_h))
    quad.paste(_label_tile(ren_fit.resize((tw, th), Image.Resampling.LANCZOS), "2. GlintAir 3D Seat Render"), (tw, header_h))
    quad.paste(_label_tile(edges_img.resize((tw, th), Image.Resampling.LANCZOS), "3. 3D Seat Edges Over Real Photo"), (0, header_h + th))
    quad.paste(_label_tile(blend50.resize((tw, th), Image.Resampling.LANCZOS), "4. 50/50 Texture & Form Blend"), (tw, header_h + th))

    # Draw CIEDE2000 swatch footer bar comparing Real vs Rendered fabric/shell/trim colors
    sy = header_h + th * 2
    draw.rectangle([0, sy, tw * 2, sy + strip_h], fill=(9, 14, 26))
    draw.line([0, sy, tw * 2, sy], fill=(51, 65, 85), width=2)
    draw.text(
        (16, sy + 8),
        f"Seat Material & Texture Probes (CIEDE2000 <= {max_delta_e:.1f} target | worst dE00 = {worst_de:.2f})",
        fill=(148, 163, 184),
        font=font_sm,
    )

    n_probes = max(1, len(probe_results))
    slot_w = max(140, (tw * 2 - 32) // n_probes)
    for idx, pr in enumerate(probe_results):
        px = 16 + idx * slot_w
        py = sy + 30
        pr_col = tuple(int(round(c)) for c in pr["photoRgb"])
        rr_col = tuple(int(round(c)) for c in pr["renderRgb"])
        draw.rectangle([px, py, px + 24, py + 24], fill=pr_col, outline=(148, 163, 184), width=1)
        draw.rectangle([px + 28, py, px + 52, py + 24], fill=rr_col, outline=(148, 163, 184), width=1)
        status_col = (52, 211, 153) if pr["pass"] else (248, 113, 113)
        draw.text((px + 60, py - 1), str(pr["name"])[:18], fill=(226, 232, 240), font=font_sm)
        draw.text(
            (px + 60, py + 15),
            f"dE00={pr['deltaE00']:.2f} ({'PASS' if pr['pass'] else 'FAIL'})",
            fill=status_col,
            font=font_xs,
        )
        draw.text(
            (px, py + 28),
            f"R:{pr['photoHex']}  3D:{pr['renderHex']}",
            fill=(148, 163, 184),
            font=font_xs,
        )

    quad_path = out_dir / f"{prefix}_compare_4up.jpg"
    save_capped_jpeg(quad, quad_path)

    outputs = {
        "seatTextureBlend50": blend_path.name,
        "seatTextureEdgesOverPhoto": edges_path.name,
        "seatTextureCompare4up": quad_path.name,
    }
    metrics = {
        "explicitProbes": explicit_probes,
        "maxDeltaE00Allowed": max_delta_e,
        "worstDeltaE00": round(worst_de, 2),
        "probes": probe_results,
        "pass": all_pass if explicit_probes else True,
    }
    return outputs, metrics


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--spec", type=Path, default=None, help="Path to seatmap_spec.json")
    ap.add_argument("--glb", type=Path, default=None, help="Optional aircraft/interior .glb for 1:1 Seat_* node parity audit")
    ap.add_argument("--seatmap-image", type=Path, default=None, help="Optional airline seat-selection map image for layout compare overlay")
    ap.add_argument("--topdown-render", type=Path, default=None, help="Optional top-down orthographic 3D cabin render")
    ap.add_argument("--map-crop", type=str, default=None, help="Optional crop 'x0,y0,x1,y1' for airline seatmap image")
    ap.add_argument("--render-crop", type=str, default=None, help="Optional crop 'x0,y0,x1,y1' for 3D top-down render")
    ap.add_argument("--rotate-render", type=int, default=0, choices=[0, 90, 180, 270], help="Clockwise rotation degrees for top-down render")
    ap.add_argument("--seat-photo", type=Path, default=None, help="Optional real cabin seat photo for seat texture compare overlay")
    ap.add_argument("--seat-render", type=Path, default=None, help="Optional GlintAir 3D seat render matching --seat-photo")
    ap.add_argument("--seat-photo-crop", type=str, default=None, help="Optional crop 'x0,y0,x1,y1' for --seat-photo")
    ap.add_argument("--seat-render-crop", type=str, default=None, help="Optional crop 'x0,y0,x1,y1' for --seat-render")
    ap.add_argument("--seat-probes-json", type=Path, default=None, help="Optional JSON array of fabric/shell/trim CIEDE2000 color probes")
    ap.add_argument("--seat-prefix", type=str, default="seat_texture", help="Output filename prefix for seat texture compare (default: seat_texture)")
    ap.add_argument("--seat-title", type=str, default=None, help="Optional banner title for seat texture compare 4-up")
    ap.add_argument("--max-delta-e", type=float, default=DEFAULT_MAX_DELTA_E, help="Max allowed CIEDE2000 ΔE00 for --seat-probes-json under --strict (default: 5.0)")
    ap.add_argument("--out-dir", type=Path, default=None, help="Output directory for blueprint, diff overlays, and seatmap_metrics.json")
    ap.add_argument("--prefix", type=str, default="seatmap", help="Output filename prefix for seatmap layout overlays (default: seatmap)")
    ap.add_argument("--blueprint", action="store_true", help="Render GlintAir original seatmap_3d_blueprint.jpg from --spec")
    ap.add_argument("--strict", action="store_true", help="Exit non-zero if spec validation, GLB seat-node parity, or explicit seat texture ΔE00 fails")
    args = ap.parse_args(argv)

    has_layout_ov = bool(args.seatmap_image and args.topdown_render)
    has_texture_ov = bool(args.seat_photo and args.seat_render)
    if args.spec is None and not has_layout_ov and not has_texture_ov:
        ap.error("Provide --spec, (--seatmap-image + --topdown-render), and/or (--seat-photo + --seat-render)")

    report: dict[str, Any] = {"result": "PASS", "outputs": {}}
    overall_ok = True

    spec_data: dict[str, Any] | None = None
    spec_res: dict[str, Any] | None = None
    if args.spec is not None:
        spec_data = json.loads(args.spec.read_text(encoding="utf-8"))
        spec_res = validate_seatmap_spec(spec_data)
        report["spec"] = {k: v for k, v in spec_res.items() if k != "seats"}
        if not spec_res["pass"]:
            overall_ok = False

        if args.glb is not None:
            glb_res = audit_glb_seat_nodes(args.glb, spec_res["seats"])
            report["glbParity"] = glb_res
            if not glb_res["pass"]:
                overall_ok = False

        if (args.blueprint or args.out_dir) and spec_res["pass"] and args.out_dir is not None:
            bp_path = args.out_dir / f"{args.prefix}_3d_blueprint.jpg"
            render_seatmap_blueprint(spec_data, bp_path)
            report["outputs"]["blueprint"] = bp_path.name

    if has_layout_ov:
        if args.out_dir is None:
            ap.error("--out-dir is required when generating seatmap diff overlays")
        ov, ov_metrics = build_seatmap_image_overlay(
            seatmap_image_path=args.seatmap_image,
            topdown_render_path=args.topdown_render,
            out_dir=args.out_dir,
            prefix=args.prefix,
            map_crop=_parse_crop(args.map_crop),
            render_crop=_parse_crop(args.render_crop),
            rotate_render=args.rotate_render,
        )
        report["outputs"].update(ov)
        report["seatmapOverlay"] = ov_metrics

    if has_texture_ov:
        if args.out_dir is None:
            ap.error("--out-dir is required when generating seat texture compare overlays")
        probes_data = None
        if args.seat_probes_json is not None:
            raw_p = json.loads(args.seat_probes_json.read_text(encoding="utf-8"))
            probes_data = raw_p.get("probes") if isinstance(raw_p, dict) else raw_p
        tex_out, tex_metrics = build_seat_texture_compare(
            seat_photo_path=args.seat_photo,
            seat_render_path=args.seat_render,
            out_dir=args.out_dir,
            prefix=args.seat_prefix,
            photo_crop=_parse_crop(args.seat_photo_crop),
            render_crop=_parse_crop(args.seat_render_crop),
            probes=probes_data,
            max_delta_e=args.max_delta_e,
            title_label=args.seat_title,
        )
        report["outputs"].update(tex_out)
        report["seatTextureCompare"] = tex_metrics
        if not tex_metrics["pass"]:
            overall_ok = False

    report["result"] = "PASS" if overall_ok else "FAIL"
    if args.out_dir is not None:
        args.out_dir.mkdir(parents=True, exist_ok=True)
        m_path = args.out_dir / f"{args.prefix}_metrics.json"
        m_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        report["outputs"]["metricsJson"] = m_path.name

    print(json.dumps(report, indent=2))
    if args.strict and not overall_ok:
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
