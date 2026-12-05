#!/usr/bin/env python3
"""Organize and publish a passed 3D model's photomatch diff pack into
`glintair/3d-models/<category>/<slug>/diff/`.

Canonical organized layout:
  <category>/<slug>/diff/
  ├── manifest.json     # Machine-readable index consumed by glintair.github.io/3d-models
  ├── INDEX.md          # Human-readable verification summary (repo-relative links only)
  ├── ATTRIBUTION.md    # Per-photo source URLs, authors, licenses & excluded-source log
  ├── exterior/         # Multi-angle exterior photomatch overlays (*_4up, *_blend50, *_edges_over_photo, sheets)
  ├── xray/             # X-Ray cutaway & color-coded multi-layer overlays over real photos
  ├── interior/         # Cockpit 360° & passenger cabin interior photomatch overlays
  ├── seatmap/          # Exact 1:1 airline seat-selection map overlays + seatmap_spec.json
  └── renders/          # GlintAir original clean 3D renders (hero_clean, orbit_clean, unified_peel)

Enforces the public repository license gate across ALL sections:
- GlintAir's own original 3D renders (`hero_clean`, `orbit_clean`, `unified_peel`,
  `cockpit_360`, `seatmap_3d_blueprint`, `*_clean`, `*_render`, `*_renders`)
  are always published.
- Photo-composite diff plates (`*_4up`, `*_blend50`, `*_edges_over_photo`,
  `*_multilayer_over_photo`, `*_layer_*`, `seatmap_overlay_*`) are published
  ONLY when the underlying reference photo in `SOURCES.md` has a verified free
  license (CC BY, CC BY-SA, CC0, GFDL, Public Domain, MIT, Apache-2.0) with
  zero restricted / All-Rights-Reserved markers.
- Multi-angle contact sheets (`sheet_*`, `all_*`, zoom crops) are published
  ONLY when EVERY reference photo in `SOURCES.md` is freely licensed.
- Every published image is capped to <= 1400 px wide and <= 250 KB JPEG.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

MAX_WIDTH_PX = 1400
MAX_BYTES = 250 * 1024

# Canonical human-readable kebab-case folder slugs (`<manufacturer>-<model>`)
# for `glintair/3d-models/aircraft/<slug>/`. Passing either an ICAO code
# (`b77w`, `path1`, `r66`) or the canonical slug resolves to the same folder.
CANONICAL_AIRCRAFT_SLUGS: dict[str, str] = {
    # Airliners
    "a20n": "airbus-a320neo",
    "a320neo": "airbus-a320neo",
    "a333": "airbus-a330-300",
    "a359": "airbus-a350-900",
    "a388": "airbus-a380-800",
    "b738": "boeing-737-800",
    "b38m": "boeing-737-max-8",
    "b748": "boeing-747-8",
    "b77w": "boeing-777-300er",
    "b789": "boeing-787-9",
    # Airships & LTA
    "path1": "lta-pathfinder-1",
    "ship": "zeppelin-nt",
    # Helicopters
    "uh1": "bell-uh-1h-huey",
    "b06": "bell-206b-jetranger",
    "b407": "bell-407",
    "b429": "bell-429-globalranger",
    "r22": "robinson-r22-beta-ii",
    "r44": "robinson-r44-raven-ii",
    "r66": "robinson-r66-turbine",
    "ec35": "airbus-h135",
    "ec45": "airbus-h145",
    "ec30": "airbus-h130",
    "as50": "airbus-h125-ecureuil",
    "s76": "sikorsky-s-76",
    "s92": "sikorsky-s-92",
    "h60": "sikorsky-uh-60-black-hawk",
    "aw139": "leonardo-aw139",
    # Business Jets
    "glf6": "gulfstream-g650er",
    "ga5c": "gulfstream-g500",
    "ga6c": "gulfstream-g600",
    "ga7c": "gulfstream-g700",
    "ga8c": "gulfstream-g800",
    "g280": "gulfstream-g280",
    "galx": "gulfstream-g200",
    "glex": "bombardier-global-6000",
    "gl7t": "bombardier-global-7500",
    "cl30": "bombardier-challenger-300",
    "cl35": "bombardier-challenger-350",
    "f2th": "dassault-falcon-2000",
    "f900": "dassault-falcon-900",
    "fa6x": "dassault-falcon-6x",
    "hdjt": "honda-ha-420-hondajet",
    "c56x": "cessna-citation-xls",
    "c700": "cessna-citation-longitude",
    "c750": "cessna-citation-x",
    "c525": "cessna-citationjet",
    "c510": "cessna-citation-mustang",
    "e55p": "embraer-phenom-300",
    "e545": "embraer-praetor-500",
    "e550": "embraer-praetor-600",
    "e35l": "embraer-legacy-650",
    "pc24": "pilatus-pc-24",
    "be40": "beechcraft-beechjet-400",
}

CANONICAL_AIRPORT_SLUGS: dict[str, str] = {
    "eddf": "eddf-frankfurt",
    "egll": "egll-london-heathrow",
    "eham": "eham-amsterdam-schiphol",
    "katl": "katl-atlanta-hartsfield-jackson",
    "kboi": "kboi-boise",
    "kbos": "kbos-boston-logan",
    "kden": "kden-denver",
    "kdfw": "kdfw-dallas-fort-worth",
    "kewr": "kewr-newark-liberty",
    "kjfk": "kjfk-new-york-jfk",
    "klas": "klas-las-vegas-harry-reid",
    "klax": "klax-los-angeles",
    "klga": "klga-new-york-laguardia",
    "kmia": "kmia-miami",
    "knuq": "knuq-moffett-federal",
    "koak": "koak-oakland",
    "kord": "kord-chicago-ohare",
    "kpao": "kpao-palo-alto",
    "ksea": "ksea-seattle-tacoma",
    "ksfo": "ksfo-san-francisco",
    "ksjc": "ksjc-san-jose",
    "ksql": "ksql-san-carlos",
    "lfpg": "lfpg-paris-charles-de-gaulle",
    "omdb": "omdb-dubai",
    "rjaa": "rjaa-tokyo-narita",
    "rjtt": "rjtt-tokyo-haneda",
    "vhhh": "vhhh-hong-kong",
    "wsss": "wsss-singapore-changi",
    "yssy": "yssy-sydney",
}


def resolve_canonical_slug(category: str, raw_slug: str) -> str:
    """Resolve an ICAO code or raw name to a consistent lowercase kebab-case folder slug."""
    cleaned = re.sub(r"[^a-z0-9]+", "-", raw_slug.strip().lower()).strip("-")
    if not cleaned:
        raise ValueError(f"Empty slug: {raw_slug!r}")
    if category == "aircraft" and cleaned in CANONICAL_AIRCRAFT_SLUGS:
        return CANONICAL_AIRCRAFT_SLUGS[cleaned]
    if category == "airports" and cleaned in CANONICAL_AIRPORT_SLUGS:
        return CANONICAL_AIRPORT_SLUGS[cleaned]
    return cleaned


def _infer_icao_from_slug(category: str, slug: str, explicit_icao: str | None) -> str:
    if explicit_icao and explicit_icao.strip():
        return explicit_icao.strip().upper()
    table = CANONICAL_AIRCRAFT_SLUGS if category == "aircraft" else (
        CANONICAL_AIRPORT_SLUGS if category == "airports" else {}
    )
    for code, canon in table.items():
        if canon == slug:
            return code.upper()
    return slug.split("-")[0].upper()

SECTION_ORDER = ("exterior", "xray", "interior", "seatmap", "renders")
SECTION_META: dict[str, dict[str, str]] = {
    "exterior": {
        "label": "Exterior Photomatch",
        "description": "Multi-angle photo-to-render comparisons (4-up, 50/50 blend, magenta edge overlays, and contact sheets).",
    },
    "xray": {
        "label": "X-Ray Multi-Layer",
        "description": "Color-coded internal structure, propulsion/systems, and interior cabin overlays registered directly onto real photos.",
    },
    "interior": {
        "label": "Interior & Cabin",
        "description": "360° watertight flight deck audits and cabin/seat decoration photomatch overlays against real passenger photos.",
    },
    "seatmap": {
        "label": "Airline Seat Layout",
        "description": "1:1 orthographic cabin seat-map alignment overlays and machine-readable seat layout specifications.",
    },
    "renders": {
        "label": "Clean 3D Renders",
        "description": "Original GlintAir studio PBR hero, orbit, and unified peelable cutaway renders.",
    },
}

FREE_LICENSE_RE = re.compile(
    r"\b("
    r"cc[\s-]*by(?:[\s-]*sa)?(?:[\s-]*[0-9.]+)?|"
    r"cc0(?:\s*1\.0)?|"
    r"gfdl(?:[\s-]*[0-9.]+)?|"
    r"public\s+domain|"
    r"us\s+gov(?:ernment)?\s+public\s+domain|"
    r"pd-usgov|"
    r"mit|"
    r"apache[\s-]*2\.0|"
    r"fal"
    r")\b",
    re.IGNORECASE,
)

RESTRICTED_LICENSE_RE = re.compile(
    r"("
    r"private\s+(?:visual\s+)?reference\s+only|"
    r"all[\s-]+rights[\s-]+reserved|"
    r"no\s+free\s+licen[cs]e|"
    r"not\s+(?:to\s+be\s+)?redistribut|"
    r"copyrighted\s+press|"
    r"©|\(c\)|"
    r"proprietary"
    r")",
    re.IGNORECASE,
)

ORIGINAL_RENDER_NAMES = {
    "hero_clean",
    "orbit_clean",
    "anchor_check",
    "sheet_all_renders",
    "unified_peel",
    "cockpit_360",
    "cabin_360",
    "seatmap_3d_blueprint",
    "xray_clean",
    "xray_multilayer_render",
}

DIFF_SUFFIXES = (
    "_multilayer_over_photo",
    "_multilayer_4up",
    "_edges_over_photo",
    "_edges_over_map",
    "_compare_4up",
    "_overlay_4up",
    "_layer_structure",
    "_layer_systems",
    "_layer_interior",
    "_blend50",
    "_4up",
    "_pixelgrid",
    "_compare",
    "_night_compare",
    "_topdown_5050",
    "_5050",
)


@dataclass
class SourceEntry:
    local_file: str
    stem: str
    title: str
    url: str
    author: str
    license_text: str
    publishable: bool


@dataclass
class PublishedItem:
    rel_path: str
    repo_path: str
    filename: str
    section: str
    title: str
    angle: str
    overlay_type: str
    width: int
    height: int
    size_bytes: int
    is_original_render: bool
    source_file: str | None
    source_title: str | None
    source_url: str | None
    author: str
    license_text: str
    layers: list[str]
    summary: str


def _strip_md(cell: str) -> str:
    text = cell.strip()
    if text.startswith("`") and text.endswith("`"):
        text = text[1:-1].strip()
    return text


def _extract_link(cell: str) -> tuple[str, str]:
    m = re.search(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", cell)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    m_url = re.search(r"(https?://[^\s)>]+)", cell)
    url = m_url.group(1).rstrip(".,)") if m_url else ""
    label = _strip_md(re.sub(r"https?://\S+", "", cell)).strip(" ()-")
    return label or url, url


def classify_license(license_text: str) -> bool:
    if not license_text:
        return False
    if RESTRICTED_LICENSE_RE.search(license_text):
        return False
    return bool(FREE_LICENSE_RE.search(license_text))


def parse_sources_md(sources_path: Path) -> dict[str, SourceEntry]:
    """Parse markdown table(s) in SOURCES.md into a stem -> SourceEntry map."""
    entries: dict[str, SourceEntry] = {}
    if not sources_path or not sources_path.is_file():
        return entries

    lines = sources_path.read_text(encoding="utf-8", errors="replace").splitlines()
    headers: list[str] = []
    in_table = False

    for raw in lines:
        line = raw.strip()
        if not line.startswith("|") or not line.endswith("|"):
            in_table = False
            headers = []
            continue

        cells = [c.strip() for c in line.strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c or "") for c in cells):
            continue

        lowered = [c.lower() for c in cells]
        if not in_table and any(
            k in " ".join(lowered) for k in ("file", "angle", "licence", "license")
        ):
            headers = lowered
            in_table = True
            continue

        if not in_table or not headers or len(cells) < 3:
            continue

        def _col(*names: str) -> str:
            for idx, h in enumerate(headers):
                if idx < len(cells) and any(n in h for n in names):
                    return cells[idx]
            return ""

        file_cell = _col("local file", "reference file", "file", "angle")
        if not file_cell:
            file_cell = cells[0]
        local_file = _strip_md(file_cell)
        if not re.search(r"\.(jpg|jpeg|png|webp)$", local_file, re.IGNORECASE):
            continue

        license_cell = _col("licence", "license")
        author_cell = _col("author", "credit", "photographer")
        url_cell = _col("page", "url", "source", "commons")
        title_cell = _col("commons file", "source photograph", "title", "file title")

        title_from_url, url = _extract_link(url_cell)
        if not url and title_cell:
            title_from_t, url = _extract_link(title_cell)
            if not title_from_url:
                title_from_url = title_from_t
        title = _strip_md(title_cell) if title_cell and not title_cell.startswith("[") else title_from_url
        if not title:
            title = local_file

        stem = Path(local_file).stem.lower()
        publishable = classify_license(license_cell)
        entries[stem] = SourceEntry(
            local_file=local_file,
            stem=stem,
            title=title,
            url=url,
            author=_strip_md(author_cell) or "See source page",
            license_text=_strip_md(license_cell) or "Unspecified",
            publishable=publishable,
        )

    return entries


def is_original_render(stem: str) -> bool:
    low = stem.lower()
    if low in ORIGINAL_RENDER_NAMES:
        return True
    if low.endswith("_render") or low.endswith("_renders") or low.endswith("_clean") or low.endswith("_blueprint"):
        return True
    return False


def classify_section(stem: str, forced_section: str | None = None) -> str:
    """Assign an image stem to one of the 5 canonical diff/ subdirectories."""
    if forced_section in SECTION_META:
        return forced_section
    low = stem.lower()
    if low.startswith("seatmap") or "_seatmap" in low:
        return "seatmap"
    if low.startswith("xray") or "_xray" in low:
        return "xray"
    if (
        low in {"cockpit_360", "cabin_360"}
        or low.startswith(("cockpit_", "cabin_", "interior_", "seat_pov_", "seat_texture_", "galley_", "window_view_"))
    ):
        return "interior"
    if is_original_render(stem):
        return "renders"
    return "exterior"


def infer_overlay_type(stem: str, section: str, original: bool) -> tuple[str, list[str]]:
    low = stem.lower()
    layers: list[str] = []
    if low in {"cockpit_360", "cabin_360"}:
        return "cockpit_360", []
    if section == "xray":
        if "multilayer" in low:
            layers = ["exterior", "structure", "systems", "interior"]
            return ("4up" if low.endswith("_4up") else "multilayer_xray"), layers
        if "_layer_structure" in low:
            return "xray_layer", ["structure"]
        if "_layer_systems" in low:
            return "xray_layer", ["systems"]
        if "_layer_interior" in low:
            return "xray_layer", ["interior"]
        if original:
            return "clean_render", ["exterior", "structure", "systems", "interior"]
        return ("blend50" if ("5050" in low or "blend" in low) else "multilayer_xray"), [
            "exterior",
            "structure",
            "systems",
            "interior",
        ]
    if section == "seatmap":
        if original:
            return "clean_render", []
        if low.endswith("_4up"):
            return "4up", []
        if "blend" in low:
            return "blend50", []
        if "edges" in low:
            return "edges_over_photo", []
        return "seatmap_overlay", []
    if original:
        return "clean_render", []
    if low.endswith("_4up"):
        return "4up", []
    if low.endswith("_blend50") or low.endswith("_5050") or low.endswith("_topdown_5050"):
        return "blend50", []
    if low.endswith("_edges_over_photo") or low.endswith("_edges_over_map"):
        return "edges_over_photo", []
    if low.startswith("sheet") or low.startswith("all_"):
        return "contact_sheet", []
    return "4up", []


def humanize_title(stem: str) -> str:
    tokens = [t for t in re.split(r"[_\-]+", stem) if t]
    special = {
        "4up": "4-Up",
        "blend50": "50/50 Blend",
        "5050": "50/50 Blend",
        "xray": "X-Ray",
        "tv": "Three-View",
        "stbd": "Starboard",
        "fwd": "Forward",
        "aft": "Aft",
        "34": "3/4",
        "360": "360°",
        "3d": "3D",
        "pov": "POV",
        "multilayer": "Multi-Layer",
        "seatmap": "Seat Map",
    }
    return " ".join(special.get(t.lower(), t.capitalize()) for t in tokens)


def infer_angle(stem: str) -> str:
    base = stem.lower()
    for suf in DIFF_SUFFIXES:
        if base.endswith(suf):
            base = base[: -len(suf)]
            break
    return base or stem.lower()


def infer_source_stem(image_stem: str, sources: dict[str, SourceEntry]) -> str | None:
    """Map a diff filename stem (e.g. `side_port_4up`, `xray_side_port_multilayer_4up`) to its SOURCES.md stem."""
    low = image_stem.lower()
    base = low
    for suf in DIFF_SUFFIXES:
        if base.endswith(suf):
            base = base[: -len(suf)]
            break

    candidates = [base]
    for prefix in ("xray_", "interior_", "seatmap_", "seat_texture_", "cabin_", "cockpit_"):
        if base.startswith(prefix):
            candidates.append(base[len(prefix) :])

    for cand in candidates:
        if cand in sources:
            return cand
        if cand.startswith("tv_") and "threeview" in sources:
            return "threeview"
        if cand.startswith("threeview") and "threeview" in sources:
            return "threeview"

    for cand in candidates:
        for s_stem in sorted(sources.keys(), key=len, reverse=True):
            if cand == s_stem or cand.startswith(s_stem + "_"):
                return s_stem
    return None


def copy_capped_jpeg(src: Path, dst: Path, max_w: int = MAX_WIDTH_PX, max_bytes: int = MAX_BYTES) -> tuple[int, int, int]:
    """Copy or downscale/recompress image to JPEG <= max_w and <= max_bytes."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(src) as im:
        w, h = im.size
        is_jpg = src.suffix.lower() in (".jpg", ".jpeg")
        if is_jpg and w <= max_w and src.stat().st_size <= max_bytes:
            shutil.copy2(src, dst)
            return w, h, dst.stat().st_size

        rgb = im.convert("RGB")
        if w > max_w:
            nh = max(1, round(h * (max_w / w)))
            rgb = rgb.resize((max_w, nh), Image.Resampling.LANCZOS)
            w, h = rgb.size

        data = b""
        for quality in (88, 82, 76, 70, 62, 54):
            buf = io.BytesIO()
            rgb.save(buf, format="JPEG", quality=quality, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) <= max_bytes:
                dst.write_bytes(data)
                return w, h, len(data)

        scale = 0.85
        resized = rgb
        while scale >= 0.4:
            nw = max(320, round(w * scale))
            nh = max(240, round(h * scale))
            resized = rgb.resize((nw, nh), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            resized.save(buf, format="JPEG", quality=70, optimize=True, progressive=True)
            data = buf.getvalue()
            if len(data) <= max_bytes:
                dst.write_bytes(data)
                return nw, nh, len(data)
            scale -= 0.1

        dst.write_bytes(data)
        return resized.size[0], resized.size[1], len(data)


def sanitize_index_md(
    raw_md: str,
    published_items: list[PublishedItem],
    excluded_files: list[str],
    slug: str,
    category: str,
) -> str:
    """Rewrite local machine paths in INDEX.md to organized repo-relative links."""
    by_filename: dict[str, str] = {item.filename: item.rel_path for item in published_items}
    by_rel: set[str] = {item.rel_path for item in published_items}

    # Strip any prior auto-generated header/gallery block if re-migrating an existing INDEX.md.
    cleaned = re.sub(r"^<!-- Published to glintair/3d-models/.*?-->\s*", "", raw_md, flags=re.DOTALL)
    cleaned = re.sub(r"\n## Published Diff Images\b.*$", "", cleaned, flags=re.DOTALL)

    def _replace_md_link(m: re.Match[str]) -> str:
        label = m.group(1)
        target = m.group(2)
        if target.startswith(("http://", "https://", "#")):
            return m.group(0)
        if target in by_rel:
            return f"[{label}]({target})"
        fname = Path(target.replace("file://", "")).name
        if fname in by_filename:
            return f"[{label}]({by_filename[fname]})"
        if fname == "ATTRIBUTION.md":
            return f"[{label}](ATTRIBUTION.md)"
        if fname == "manifest.json":
            return f"[{label}](manifest.json)"
        return f"`{label}`"

    cleaned = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _replace_md_link, cleaned)
    cleaned = re.sub(r"file:///(?:home|Users)/[^\s)`\"']+", lambda m: f"`{Path(m.group(0)).name}`", cleaned)
    cleaned = re.sub(r"(?:/home/|/Users/|[A-Za-z]:\\\\Users\\\\)[^\s)`\"']+", lambda m: f"`{Path(m.group(0)).name}`", cleaned)
    cleaned = re.sub(r"\b(?:lib|test|tool|web|work)/[^\s)`\"']+", lambda m: f"`{Path(m.group(0)).name}`", cleaned)
    cleaned = re.sub(
        r"`(?:pv|previews)/([^`]+\.(?:jpg|jpeg|png))`",
        lambda m: (
            f"[{m.group(1)}]({by_filename[m.group(1)]})"
            if m.group(1) in by_filename
            else f"`{m.group(1)}` *(local-only)*"
        ),
        cleaned,
    )

    header_note = [
        f"<!-- Published to glintair/3d-models/{category}/{slug}/diff/ by templates/publish_diff.py -->",
        "",
        f"> **Verification Diff Pack (`{category}/{slug}/diff/`)** — Machine-readable manifest: [manifest.json](manifest.json) · Attribution & licenses: [ATTRIBUTION.md](ATTRIBUTION.md)",
        "",
    ]
    if excluded_files:
        header_note.append(
            "> **Public License Gate Notice:** "
            f"{len(excluded_files)} composite image(s) derived from restricted / All-Rights-Reserved third-party photographs "
            "or proprietary seat maps were intentionally excluded from this public repository (quantitative metrics remain "
            "recorded below; only freely licensed composites and GlintAir original renders are published here)."
        )
        header_note.append("")

    gallery = ["", "## Published Diff Images", ""]
    for sec in SECTION_ORDER:
        sec_items = [i for i in published_items if i.section == sec]
        if not sec_items:
            continue
        gallery.append(f"### {SECTION_META[sec]['label']} (`{sec}/`)")
        gallery.append("")
        for item in sorted(sec_items, key=lambda x: x.rel_path):
            gallery.append(f"- [{item.rel_path}]({item.rel_path}) — {item.summary}")
        gallery.append("")

    return "\n".join(header_note) + cleaned.strip() + "\n" + "\n".join(gallery)


def build_attribution_md(
    slug: str,
    category: str,
    published_items: list[PublishedItem],
    used_sources: list[SourceEntry],
    excluded_sources: list[SourceEntry],
) -> str:
    lines = [
        f"# Photomatch Diff Pack Attribution — `{category}/{slug}`",
        "",
        "Original 3D renders and schematic blueprints in this directory (`renders/`, `interior/cockpit_360.jpg`, "
        "`seatmap/seatmap_3d_blueprint.jpg`, and clean renders) were created by **OmniSolo LLC (GlintAir)**.",
        "",
        "Composite verification diff plates (`exterior/`, `xray/`, `interior/`, `seatmap/`) "
        "incorporate freely licensed reference photographs solely for geometric, multi-layer, interior, "
        "seat-layout, and photometric verification and retain their respective source licenses below:",
        "",
    ]
    if used_sources:
        lines.extend(
            [
                "| Reference File | Source Photograph | Author | License |",
                "|---|---|---|---|",
            ]
        )
        for s in used_sources:
            src_col = f"[{s.title}]({s.url})" if s.url else s.title
            lines.append(f"| `{s.local_file}` | {src_col} | {s.author} | {s.license_text} |")
        lines.append("")
    else:
        lines.extend(
            [
                "No third-party reference photographs are included in the published images of this folder "
                "(only GlintAir original 3D renders are published here).",
                "",
            ]
        )

    if excluded_sources:
        lines.extend(
            [
                "## Excluded Non-Free References (Not Published)",
                "",
                "The following reference photographs / seat maps were used strictly as private visual references during local QA and "
                "were **excluded** from this public repository to respect copyright:",
                "",
            ]
        )
        for s in excluded_sources:
            lines.append(f"- `{s.local_file}` — {s.license_text}")
        lines.append("")

    lines.extend(["## Published Files", ""])
    for item in sorted(published_items, key=lambda x: x.rel_path):
        lines.append(f"- `{item.rel_path}` ({item.summary})")
    lines.append("")
    return "\n".join(lines)


def build_manifest_json(
    *,
    category: str,
    slug: str,
    title: str | None,
    published_items: list[PublishedItem],
    excluded_files: list[str],
    has_restricted_sources: bool,
    seatmap_spec_rel: str | None,
) -> dict[str, Any]:
    sections_list: list[dict[str, Any]] = []
    for sec in SECTION_ORDER:
        sec_items = sorted((i for i in published_items if i.section == sec), key=lambda x: x.rel_path)
        if not sec_items:
            continue
        sections_list.append(
            {
                "id": sec,
                "label": SECTION_META[sec]["label"],
                "description": SECTION_META[sec]["description"],
                "count": len(sec_items),
                "items": [
                    {
                        "path": item.rel_path,
                        "repoPath": item.repo_path,
                        "filename": item.filename,
                        "section": item.section,
                        "title": item.title,
                        "angle": item.angle,
                        "overlayType": item.overlay_type,
                        "layers": item.layers,
                        "width": item.width,
                        "height": item.height,
                        "bytes": item.size_bytes,
                        "isOriginalRender": item.is_original_render,
                        "sourceFile": item.source_file,
                        "sourceTitle": item.source_title,
                        "sourceUrl": item.source_url,
                        "author": item.author,
                        "license": item.license_text,
                    }
                    for item in sec_items
                ],
            }
        )

    return {
        "schemaVersion": 1,
        "id": f"{category}/{slug}",
        "category": category,
        "slug": slug,
        "name": title or slug.upper(),
        "indexPath": "INDEX.md",
        "attributionPath": "ATTRIBUTION.md",
        "seatmapSpecPath": seatmap_spec_rel,
        "hasRestrictedSources": has_restricted_sources,
        "publishedCount": len(published_items),
        "excludedCount": len(excluded_files),
        "sections": sections_list,
    }


GLB_MAGIC = b"glTF"
GLB_VERSION = 2
CHUNK_JSON = b"JSON"
CHUNK_BIN = b"BIN\x00"


def _quat_rot(q: list[float], v: tuple[float, float, float]) -> tuple[float, float, float]:
    qx, qy, qz, qw = q
    vx, vy, vz = v
    cx = qy * vz - qz * vy + qw * vx
    cy = qz * vx - qx * vz + qw * vy
    cz = qx * vy - qy * vx + qw * vz
    return (
        vx + 2.0 * (qy * cz - qz * cy),
        vy + 2.0 * (qz * cx - qx * cz),
        vz + 2.0 * (qx * cy - qy * cx),
    )


def _mat4_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    return [
        [sum(a[i][k] * b[k][j] for k in range(4)) for j in range(4)]
        for i in range(4)
    ]


def _node_local_mat4(node: dict[str, Any]) -> list[list[float]]:
    if "matrix" in node:
        m = [float(x) for x in node["matrix"]]
        return [[m[c * 4 + r] for c in range(4)] for r in range(4)]
    t = [float(x) for x in node.get("translation", [0.0, 0.0, 0.0])]
    r = [float(x) for x in node.get("rotation", [0.0, 0.0, 0.0, 1.0])]
    s = [float(x) for x in node.get("scale", [1.0, 1.0, 1.0])]
    rx = _quat_rot(r, (s[0], 0.0, 0.0))
    ry = _quat_rot(r, (0.0, s[1], 0.0))
    rz = _quat_rot(r, (0.0, 0.0, s[2]))
    return [
        [rx[0], ry[0], rz[0], t[0]],
        [rx[1], ry[1], rz[1], t[1]],
        [rx[2], ry[2], rz[2], t[2]],
        [0.0, 0.0, 0.0, 1.0],
    ]


def _compute_world_bbox(gltf: dict[str, Any], bin_buf: bytes | bytearray) -> tuple[list[float], list[float]]:
    accs = gltf.get("accessors", [])
    bvs = gltf.get("bufferViews", [])
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    scenes = gltf.get("scenes", [])
    if scenes:
        scene_idx = int(gltf.get("scene", 0))
        roots = list(scenes[scene_idx].get("nodes", []))
    else:
        roots = list(range(len(nodes)))

    bmin = [float("inf"), float("inf"), float("inf")]
    bmax = [float("-inf"), float("-inf"), float("-inf")]

    def _walk(node_idx: int, parent_m: list[list[float]]) -> None:
        node = nodes[node_idx]
        m = _mat4_mul(parent_m, _node_local_mat4(node))
        if "mesh" in node:
            mesh = meshes[int(node["mesh"])]
            for prim in mesh.get("primitives", []):
                pos_idx = prim.get("attributes", {}).get("POSITION")
                if pos_idx is None:
                    continue
                acc = accs[int(pos_idx)]
                if acc.get("componentType") != 5126 or acc.get("type") != "VEC3":
                    continue
                bv = bvs[int(acc["bufferView"])]
                off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
                stride = int(bv.get("byteStride") or 12)
                count = int(acc["count"])
                for i in range(count):
                    x, y, z = struct.unpack_from("<3f", bin_buf, off + i * stride)
                    wx = m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3]
                    wy = m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3]
                    wz = m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3]
                    if math.isfinite(wx) and math.isfinite(wy) and math.isfinite(wz):
                        if wx < bmin[0]:
                            bmin[0] = wx
                        if wx > bmax[0]:
                            bmax[0] = wx
                        if wy < bmin[1]:
                            bmin[1] = wy
                        if wy > bmax[1]:
                            bmax[1] = wy
                        if wz < bmin[2]:
                            bmin[2] = wz
                        if wz > bmax[2]:
                            bmax[2] = wz
        for ch in node.get("children", []):
            _walk(int(ch), m)

    ident = [[1.0 if i == j else 0.0 for j in range(4)] for i in range(4)]
    for r in roots:
        _walk(int(r), ident)

    if bmin[0] == float("inf"):
        return [0.0, 0.0, 0.0], [0.0, 0.0, 0.0]
    return bmin, bmax


def scale_glb_to_real_meters(
    src_glb: Path,
    dst_glb: Path,
    *,
    scale_factor: float = 1.0,
    ground_to_zero: bool = True,
) -> dict[str, Any]:
    """Scale a glTF 2.0 .glb into 1:1 real-world meters and ground lowest vertex at y = 0.000 m.

    Scales POSITION float32 vertex buffers, accessor min/max bounds, node translations,
    and translation animation channels uniformly so all rotor/propulsor/control-surface
    pivots stay zero-wobble centered. Grounding shifts simple root meshes in-place and
    adjusts translated/rotated root nodes' Y translation so child local pivots stay at (0,0,0).
    """
    if scale_factor <= 0 or not math.isfinite(scale_factor):
        raise ValueError(f"scale_factor must be positive finite, got {scale_factor!r}")

    raw = src_glb.read_bytes()
    if len(raw) < 20:
        raise ValueError(f"Invalid GLB (too small): {src_glb}")
    magic, version, _total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != GLB_MAGIC or version != GLB_VERSION:
        raise ValueError(f"Unsupported GLB header in {src_glb}")
    c0_len, c0_type = struct.unpack_from("<I4s", raw, 12)
    if c0_type != CHUNK_JSON:
        raise ValueError(f"First GLB chunk is not JSON in {src_glb}")
    gltf = json.loads(raw[20 : 20 + c0_len].decode("utf-8"))

    bin_offset = 20 + c0_len
    bin_buf = bytearray()
    if bin_offset + 8 <= len(raw):
        c1_len, c1_type = struct.unpack_from("<I4s", raw, bin_offset)
        if c1_type == CHUNK_BIN:
            bin_buf = bytearray(raw[bin_offset + 8 : bin_offset + 8 + c1_len])

    accs = gltf.get("accessors", [])
    bvs = gltf.get("bufferViews", [])
    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])

    def _scale_vec3_accessor(acc_idx: int, factor: float) -> None:
        acc = accs[acc_idx]
        if acc.get("componentType") != 5126 or acc.get("type") != "VEC3":
            return
        bv = bvs[int(acc["bufferView"])]
        off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        stride = int(bv.get("byteStride") or 12)
        count = int(acc["count"])
        mn = [float("inf"), float("inf"), float("inf")]
        mx = [float("-inf"), float("-inf"), float("-inf")]
        for i in range(count):
            pos = off + i * stride
            x, y, z = struct.unpack_from("<3f", bin_buf, pos)
            nx, ny, nz = x * factor, y * factor, z * factor
            struct.pack_into("<3f", bin_buf, pos, nx, ny, nz)
            if nx < mn[0]:
                mn[0] = nx
            if nx > mx[0]:
                mx[0] = nx
            if ny < mn[1]:
                mn[1] = ny
            if ny > mx[1]:
                mx[1] = ny
            if nz < mn[2]:
                mn[2] = nz
            if nz > mx[2]:
                mx[2] = nz
        if count > 0:
            acc["min"] = [float(v) for v in mn]
            acc["max"] = [float(v) for v in mx]

    if abs(scale_factor - 1.0) > 1e-9:
        pos_accessors: set[int] = set()
        for mesh in meshes:
            for prim in mesh.get("primitives", []):
                pos_idx = prim.get("attributes", {}).get("POSITION")
                if pos_idx is not None:
                    pos_accessors.add(int(pos_idx))
        for acc_idx in sorted(pos_accessors):
            _scale_vec3_accessor(acc_idx, scale_factor)

        for node in nodes:
            if "translation" in node:
                node["translation"] = [float(v) * scale_factor for v in node["translation"]]
            if "matrix" in node:
                m = [float(v) for v in node["matrix"]]
                m[12] *= scale_factor
                m[13] *= scale_factor
                m[14] *= scale_factor
                node["matrix"] = m

        anim_trans_accessors: set[int] = set()
        for anim in gltf.get("animations", []):
            samplers = anim.get("samplers", [])
            for ch in anim.get("channels", []):
                if ch.get("target", {}).get("path") == "translation":
                    si = int(ch["sampler"])
                    anim_trans_accessors.add(int(samplers[si]["output"]))
        for acc_idx in sorted(anim_trans_accessors):
            _scale_vec3_accessor(acc_idx, scale_factor)

    world_min, world_max = _compute_world_bbox(gltf, bin_buf)
    ground_shift_y = 0.0

    if ground_to_zero and abs(world_min[1]) > 1e-6:
        dy = -world_min[1]
        ground_shift_y = dy
        scenes = gltf.get("scenes", [])
        roots = (
            list(scenes[int(gltf.get("scene", 0))].get("nodes", []))
            if scenes
            else list(range(len(nodes)))
        )

        # Count how many nodes reference each POSITION accessor so we only shift in-place when exclusive.
        acc_ref_count: dict[int, int] = {}
        for node in nodes:
            if "mesh" in node:
                for prim in meshes[int(node["mesh"])].get("primitives", []):
                    pos_idx = prim.get("attributes", {}).get("POSITION")
                    if pos_idx is not None:
                        acc_ref_count[int(pos_idx)] = acc_ref_count.get(int(pos_idx), 0) + 1

        for r_idx in roots:
            node = nodes[int(r_idx)]
            is_simple_leaf = (
                "mesh" in node
                and not node.get("children")
                and "rotation" not in node
                and "scale" not in node
                and "matrix" not in node
                and "translation" not in node
            )
            exclusive_pos: list[int] = []
            if is_simple_leaf:
                for prim in meshes[int(node["mesh"])].get("primitives", []):
                    pos_idx = prim.get("attributes", {}).get("POSITION")
                    if pos_idx is not None:
                        exclusive_pos.append(int(pos_idx))
                if not exclusive_pos or any(acc_ref_count.get(a, 0) != 1 for a in exclusive_pos):
                    is_simple_leaf = False

            if is_simple_leaf:
                for acc_idx in set(exclusive_pos):
                    acc = accs[acc_idx]
                    if acc.get("componentType") != 5126 or acc.get("type") != "VEC3":
                        continue
                    bv = bvs[int(acc["bufferView"])]
                    off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
                    stride = int(bv.get("byteStride") or 12)
                    count = int(acc["count"])
                    min_y = float("inf")
                    max_y = float("-inf")
                    for i in range(count):
                        pos = off + i * stride
                        x, y, z = struct.unpack_from("<3f", bin_buf, pos)
                        ny = y + dy
                        struct.pack_into("<3f", bin_buf, pos, x, ny, z)
                        if ny < min_y:
                            min_y = ny
                        if ny > max_y:
                            max_y = ny
                    if count > 0 and "min" in acc and "max" in acc:
                        acc["min"][1] = float(min_y)
                        acc["max"][1] = float(max_y)
            else:
                if "matrix" in node:
                    m = [float(v) for v in node["matrix"]]
                    m[13] += dy
                    node["matrix"] = m
                else:
                    t = [float(v) for v in node.get("translation", [0.0, 0.0, 0.0])]
                    t[1] += dy
                    node["translation"] = t

        world_min, world_max = _compute_world_bbox(gltf, bin_buf)

    # Pad JSON (0x20) and BIN (0x00) chunks to 4-byte alignment per glTF 2.0 spec.
    if bin_buf:
        bin_pad = (-len(bin_buf)) % 4
        if bin_pad:
            bin_buf.extend(b"\x00" * bin_pad)
        if gltf.get("buffers"):
            gltf["buffers"][0]["byteLength"] = len(bin_buf)

    json_bytes = json.dumps(gltf, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    json_pad = (-len(json_bytes)) % 4
    if json_pad:
        json_bytes += b" " * json_pad

    total_len = 12 + 8 + len(json_bytes) + (8 + len(bin_buf) if bin_buf else 0)
    dst_glb.parent.mkdir(parents=True, exist_ok=True)
    with dst_glb.open("wb") as f:
        f.write(struct.pack("<4sII", GLB_MAGIC, GLB_VERSION, total_len))
        f.write(struct.pack("<I4s", len(json_bytes), CHUNK_JSON))
        f.write(json_bytes)
        if bin_buf:
            f.write(struct.pack("<I4s", len(bin_buf), CHUNK_BIN))
            f.write(bin_buf)

    span = [round(world_max[i] - world_min[i], 3) for i in range(3)]
    return {
        "worldMin": [round(v, 4) for v in world_min],
        "worldMax": [round(v, 4) for v in world_max],
        "span": span,
        "scaleFactor": scale_factor,
        "groundShiftY": round(ground_shift_y, 4),
    }


def _write_model_bundle(
    *,
    category: str,
    slug: str,
    model_dir: Path,
    models_repo: Path,
    glb_src: Path,
    title: str | None,
    icao: str | None,
    description: str | None,
    highlights: list[str] | None,
    print_scale: str | None,
    print_notes: str | None,
    gear_up: bool,
    skip_print: bool,
    scale_factor: float = 1.0,
    ground_to_zero: bool = True,
    forward_axis: str = "x",
) -> dict[str, Any]:
    if not glb_src.is_file():
        raise FileNotFoundError(f"model GLB not found: {glb_src}")
    model_dir.mkdir(parents=True, exist_ok=True)
    dst_glb = model_dir / "model.glb"
    meta_path = model_dir / "metadata.json"
    existing_meta: dict[str, Any] = {}
    if meta_path.is_file():
        try:
            existing_meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except Exception:
            existing_meta = {}

    scale = (print_scale or str(existing_meta.get("printScale") or "1:200")).strip()
    scale_tag = scale.replace(":", "to")
    icao_code = _infer_icao_from_slug(category, slug, icao or existing_meta.get("icao"))
    display_name = title or str(existing_meta.get("name") or slug.replace("-", " ").title())
    desc_text = (
        description
        or str(existing_meta.get("description") or "")
        or f"Photo-matched 1:1 3D model of the {display_name} ({icao_code}) in Khronos glTF 2.0 PBR format."
    )
    hi_list = highlights if highlights else list(existing_meta.get("highlights") or [])

    print_dir = model_dir / "print"
    stl_out = print_dir / f"{slug}_{scale_tag}.stl"
    threemf_out = print_dir / f"{slug}_{scale_tag}.3mf"
    report_out = print_dir / f"{slug}_{scale_tag}_report.json"

    glb_to_print = models_repo / "scripts" / "glb_to_print.py"
    print_report: dict[str, Any] | None = None
    with tempfile.TemporaryDirectory(prefix="glint_scale_") as tmp_dir:
        staged_glb = Path(tmp_dir) / f"{slug}.glb"
        scale_info = scale_glb_to_real_meters(
            glb_src,
            staged_glb,
            scale_factor=scale_factor,
            ground_to_zero=ground_to_zero,
        )
        if not skip_print and glb_to_print.is_file():
            print_dir.mkdir(parents=True, exist_ok=True)
            # Clean stale print files with old prefixes if renaming.
            for old_p in list(print_dir.glob("*.stl")) + list(print_dir.glob("*.3mf")) + list(print_dir.glob("*_report.json")):
                if old_p not in (stl_out, threemf_out, report_out):
                    old_p.unlink(missing_ok=True)
            cmd = [
                sys.executable,
                "-B",
                str(glb_to_print),
                "--input",
                str(staged_glb),
                "--stl",
                str(stl_out),
                "--3mf",
                str(threemf_out),
                "--scale",
                scale,
                "--min-wall-mm",
                str(existing_meta.get("minWallMm", 1.2 if category == "airports" else 1.0)),
                "--title",
                display_name,
                "--report-json",
                str(report_out),
                "--scrub-glb-out",
                str(dst_glb),
                "--mode",
                "python",
                "--strict-manifold",
            ]
            if gear_up:
                cmd.append("--gear-up")
            proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
            if proc.returncode != 0:
                raise RuntimeError(
                    f"glb_to_print.py failed ({proc.returncode}) for {slug}:\n{proc.stdout}\n{proc.stderr}"
                )
            if report_out.is_file():
                print_report = json.loads(report_out.read_text(encoding="utf-8"))
        else:
            shutil.copy2(staged_glb, dst_glb)

    span_x, span_y, span_z = scale_info["span"]
    if forward_axis.lower() == "z":
        dims_m = {"length": span_z, "wingspan": span_x, "height": span_y}
    else:
        dims_m = {"length": span_x, "wingspan": span_z, "height": span_y}

    dims_mm = (
        print_report.get("printDimensionsMm")
        if print_report and print_report.get("printDimensionsMm")
        else existing_meta.get("printDimensionsMm")
    )
    watertight = (
        bool(print_report.get("watertight"))
        if print_report and "watertight" in print_report
        else bool(existing_meta.get("watertight", True))
    )
    notes = print_notes or str(existing_meta.get("printNotes") or "")
    if not notes and isinstance(dims_mm, dict) and all(k in dims_mm for k in ("x", "y", "z")):
        notes = (
            f"{dims_mm['x']:.0f} x {dims_mm['y']:.0f} x {dims_mm['z']:.0f} mm at {scale} scale; "
            "print at 0.12-0.16 mm layer height with light tree supports where overhanging."
        )

    tags_set = list(
        dict.fromkeys(
            [
                category,
                *(str(t) for t in (existing_meta.get("tags") or []) if str(t).strip()),
                icao_code.lower(),
                slug,
                scale,
                *(["printable"] if stl_out.is_file() or threemf_out.is_file() else []),
            ]
        )
    )

    meta = {
        **existing_meta,
        "id": f"{category}/{slug}",
        "name": display_name,
        "icao": icao_code,
        "category": category,
        "printScale": scale,
        "gearUp": gear_up,
        "minWallMm": existing_meta.get("minWallMm", 1.0),
        "watertight": watertight,
        "dimensionsM": dims_m,
        "printDimensionsMm": dims_mm,
        "description": desc_text,
        "introduction": existing_meta.get("introduction") or desc_text,
        "highlights": hi_list,
        "printNotes": notes,
        "license": "CC-BY-4.0",
        "commercialLicense": "Permitted under CC-BY-4.0 with attribution (Copyright (c) 2026 OmniSolo LLC & Contributors)",
        "contributor": existing_meta.get("contributor")
        or "OmniSolo LLC & Community Contributors",
        "tags": tags_set,
    }
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")

    readme_lines = [
        f"# {display_name}",
        "",
        desc_text,
        "",
        f"- **Interactive 3D Console**: https://glintair.github.io/3d-models/?model={category}/{slug}",
        "- **3D Format**: `model.glb` (Khronos glTF 2.0 PBR, 1:1 real-world meters grounded at `y = 0 m`)",
        "- **Photomatch Verification Diff Pack**: [`diff/INDEX.md`](diff/INDEX.md) · [`diff/manifest.json`](diff/manifest.json)",
    ]
    if stl_out.is_file() or threemf_out.is_file():
        readme_lines.append(
            f"- **3D-Printable Exports (`{scale}`, watertight manifold)**: "
            f"`print/{stl_out.name}` & `print/{threemf_out.name}`"
        )
    if notes:
        readme_lines.append(f"- **Print Notes**: {notes}")
    readme_lines.append(
        "- **License**: `CC-BY-4.0` — Free for personal and commercial use with attribution (Copyright © 2026 **OmniSolo LLC & Contributors**, see [`LICENSE`](../../LICENSE))"
    )
    (model_dir / "README.md").write_text("\n".join(readme_lines) + "\n", encoding="utf-8")

    return {
        "glbPath": f"{category}/{slug}/model.glb",
        "glbBytes": dst_glb.stat().st_size,
        "dimensionsM": dims_m,
        "worldMin": scale_info["worldMin"],
        "worldMax": scale_info["worldMax"],
        "stlPath": f"{category}/{slug}/print/{stl_out.name}" if stl_out.is_file() else None,
        "threemfPath": f"{category}/{slug}/print/{threemf_out.name}" if threemf_out.is_file() else None,
        "watertight": watertight,
        "printScale": scale,
    }


def publish_diff_pack(
    *,
    category: str,
    slug: str,
    review_dir: Path,
    models_repo: Path,
    sources_path: Path | None = None,
    xray_dir: Path | None = None,
    interior_dir: Path | None = None,
    seatmap_dir: Path | None = None,
    seatmap_spec: Path | None = None,
    extra_renders: list[Path] | None = None,
    title: str | None = None,
    glb_path: Path | None = None,
    icao: str | None = None,
    description: str | None = None,
    highlights: list[str] | None = None,
    print_scale: str | None = None,
    print_notes: str | None = None,
    gear_up: bool = False,
    skip_print: bool = False,
    scale_factor: float = 1.0,
    ground_to_zero: bool = True,
    forward_axis: str = "x",
    require_model: bool = True,
    clean_dest: bool = True,
) -> dict[str, object]:
    if not review_dir.is_dir():
        raise FileNotFoundError(f"review dir not found: {review_dir}")
    if not models_repo.is_dir():
        raise FileNotFoundError(f"models repo not found: {models_repo}")

    slug = resolve_canonical_slug(category, slug)
    model_dir = models_repo / category / slug

    model_bundle: dict[str, Any] | None = None
    if glb_path is not None:
        model_bundle = _write_model_bundle(
            category=category,
            slug=slug,
            model_dir=model_dir,
            models_repo=models_repo,
            glb_src=glb_path,
            title=title,
            icao=icao,
            description=description,
            highlights=highlights,
            print_scale=print_scale,
            print_notes=print_notes,
            gear_up=gear_up,
            skip_print=skip_print,
            scale_factor=scale_factor,
            ground_to_zero=ground_to_zero,
            forward_axis=forward_axis,
        )
    elif require_model and not (model_dir / "model.glb").is_file():
        raise FileNotFoundError(
            f"Refusing to publish orphan diff/ without model.glb in {model_dir}. "
            "Pass --glb <path/to/model.glb> (or place model.glb first)."
        )

    sources = parse_sources_md(sources_path) if sources_path else {}
    all_sources_publishable = bool(sources) and all(s.publishable for s in sources.values())
    has_restricted_sources = any(not s.publishable for s in sources.values())

    dest_dir = model_dir / "diff"
    if clean_dest and dest_dir.exists():
        shutil.rmtree(dest_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    published_items: list[PublishedItem] = []
    seen_rel: set[str] = set()
    excluded_files: list[str] = []
    used_source_stems: set[str] = set()

    def _collect_inputs() -> list[tuple[Path, str | None]]:
        pairs: list[tuple[Path, str | None]] = []
        for p in sorted(review_dir.rglob("*")):
            if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                # Respect existing subfolder hint if caller organized review_dir into canonical sections.
                rel_parts = p.relative_to(review_dir).parts
                hint = rel_parts[0] if len(rel_parts) > 1 and rel_parts[0] in SECTION_META else None
                pairs.append((p, hint))
        for d, sec in ((xray_dir, "xray"), (interior_dir, "interior"), (seatmap_dir, "seatmap")):
            if d and d.is_dir():
                for p in sorted(d.rglob("*")):
                    if p.is_file() and p.suffix.lower() in (".jpg", ".jpeg", ".png"):
                        pairs.append((p, sec))
        return pairs

    def _record_item(
        img: Path,
        section: str,
        *,
        original: bool,
        src_entry: SourceEntry | None,
        summary_prefix: str,
    ) -> None:
        out_name = f"{img.stem}.jpg"
        rel_path = f"{section}/{out_name}"
        if rel_path in seen_rel:
            return
        seen_rel.add(rel_path)
        dst = dest_dir / rel_path
        w, h, sz = copy_capped_jpeg(img, dst)
        overlay_type, layers = infer_overlay_type(img.stem, section, original)
        repo_path = f"{category}/{slug}/diff/{rel_path}"
        if original:
            author = "OmniSolo LLC (GlintAir)"
            license_text = "CC-BY-4.0 (GlintAir Original Render)"
            summary = f"{summary_prefix} ({w}x{h}, {sz // 1024} KB)"
        elif src_entry is not None:
            author = src_entry.author
            license_text = src_entry.license_text
            summary = f"{summary_prefix} vs `{src_entry.local_file}` ({src_entry.license_text}; {w}x{h}, {sz // 1024} KB)"
        else:
            author = "See ATTRIBUTION.md"
            license_text = "Freely Licensed (See ATTRIBUTION.md)"
            summary = f"{summary_prefix} ({w}x{h}, {sz // 1024} KB)"

        published_items.append(
            PublishedItem(
                rel_path=rel_path,
                repo_path=repo_path,
                filename=out_name,
                section=section,
                title=humanize_title(img.stem),
                angle=infer_angle(img.stem),
                overlay_type=overlay_type,
                width=w,
                height=h,
                size_bytes=sz,
                is_original_render=original,
                source_file=src_entry.local_file if src_entry else None,
                source_title=src_entry.title if src_entry else None,
                source_url=src_entry.url if src_entry else None,
                author=author,
                license_text=license_text,
                layers=layers,
                summary=summary,
            )
        )

    for img, forced_sec in _collect_inputs():
        stem = img.stem
        section = classify_section(stem, forced_sec)

        if is_original_render(stem):
            _record_item(
                img,
                section,
                original=True,
                src_entry=None,
                summary_prefix="GlintAir original 3D render",
            )
            continue

        low = stem.lower()
        is_sheet_or_misc = (
            low.startswith("sheet")
            or low.startswith("all_")
            or "zoom" in low
            or not any(low.endswith(s) for s in DIFF_SUFFIXES)
        )
        if is_sheet_or_misc:
            # Allow pixelgrid / misc single-source stems if they match a publishable source directly.
            direct_src = infer_source_stem(stem, sources)
            if direct_src and sources[direct_src].publishable and not (low.startswith("sheet") or low.startswith("all_")):
                _record_item(
                    img,
                    section,
                    original=False,
                    src_entry=sources[direct_src],
                    summary_prefix=f"{SECTION_META[section]['label']} overlay",
                )
                used_source_stems.add(direct_src)
            elif sources and all_sources_publishable:
                _record_item(
                    img,
                    section,
                    original=False,
                    src_entry=None,
                    summary_prefix=f"{SECTION_META[section]['label']} contact sheet",
                )
                used_source_stems.update(sources.keys())
            else:
                excluded_files.append(img.name)
            continue

        src_stem = infer_source_stem(stem, sources)
        if src_stem and sources[src_stem].publishable:
            _record_item(
                img,
                section,
                original=False,
                src_entry=sources[src_stem],
                summary_prefix=f"{SECTION_META[section]['label']} overlay",
            )
            used_source_stems.add(src_stem)
        else:
            excluded_files.append(img.name)

    for extra in extra_renders or []:
        if extra.is_file():
            sec = classify_section(extra.stem, None)
            if sec == "exterior":
                sec = "renders"
            _record_item(
                extra,
                sec,
                original=True,
                src_entry=None,
                summary_prefix="GlintAir original 3D render",
            )

    seatmap_spec_rel: str | None = None
    if seatmap_spec and seatmap_spec.is_file():
        dst_spec = dest_dir / "seatmap" / "seatmap_spec.json"
        dst_spec.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(seatmap_spec, dst_spec)
        seatmap_spec_rel = "seatmap/seatmap_spec.json"

    used_sources = [sources[k] for k in sorted(used_source_stems) if k in sources]
    excluded_sources = [s for s in sources.values() if not s.publishable]

    index_src = review_dir / "INDEX.md"
    raw_index = (
        index_src.read_text(encoding="utf-8", errors="replace")
        if index_src.is_file()
        else f"# Photomatch Diff Pack — `{category}/{slug}`\n"
    )
    (dest_dir / "INDEX.md").write_text(
        sanitize_index_md(raw_index, published_items, excluded_files, slug, category),
        encoding="utf-8",
    )
    (dest_dir / "ATTRIBUTION.md").write_text(
        build_attribution_md(slug, category, published_items, used_sources, excluded_sources),
        encoding="utf-8",
    )
    manifest = build_manifest_json(
        category=category,
        slug=slug,
        title=title,
        published_items=published_items,
        excluded_files=excluded_files,
        has_restricted_sources=has_restricted_sources,
        seatmap_spec_rel=seatmap_spec_rel,
    )
    (dest_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
    )

    return {
        "id": f"{category}/{slug}",
        "slug": slug,
        "destDir": str(dest_dir),
        "manifestPath": str(dest_dir / "manifest.json"),
        "publishedCount": len(published_items),
        "excludedCount": len(excluded_files),
        "sections": {s["id"]: s["count"] for s in manifest["sections"]},
        "publishedFiles": sorted(i.rel_path for i in published_items),
        "excludedFiles": sorted(excluded_files),
        "hasRestrictedSources": has_restricted_sources,
        "model": model_bundle,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--category", required=True, choices=["aircraft", "airports", "spacecraft", "vehicles", "buildings"])
    ap.add_argument("--slug", required=True, help="Canonical model folder slug or ICAO (auto-resolved to kebab-case, e.g. boeing-777-300er, lta-pathfinder-1, robinson-r66-turbine)")
    ap.add_argument("--review-dir", required=True, type=Path, help="Path to passed review/ directory")
    ap.add_argument("--sources", type=Path, default=None, help="Path to refs/<ICAO>/SOURCES.md for license gating")
    ap.add_argument("--xray-dir", type=Path, default=None, help="Optional directory containing X-Ray multi-layer diff plates")
    ap.add_argument("--interior-dir", type=Path, default=None, help="Optional directory containing interior/cabin photomatch plates")
    ap.add_argument("--seatmap-dir", type=Path, default=None, help="Optional directory containing airline seat-map overlay plates")
    ap.add_argument("--seatmap-spec", type=Path, default=None, help="Optional seatmap_spec.json to publish under diff/seatmap/")
    ap.add_argument("--title", type=str, default=None, help="Human-readable model name for metadata.json and manifest.json")
    ap.add_argument("--glb", type=Path, default=None, help="Path to passed model .glb to publish into <category>/<slug>/model.glb alongside diff/")
    ap.add_argument("--icao", type=str, default=None, help="ICAO type or airport code stored in metadata.json (e.g. PATH1, R66, B77W, KSFO)")
    ap.add_argument("--description", type=str, default=None, help="Model description for metadata.json & README.md")
    ap.add_argument("--highlights", nargs="*", default=None, help="Bullet highlights for metadata.json")
    ap.add_argument("--print-scale", type=str, default=None, help="Target 3D-print scale ratio (e.g. 1:200, 1:48, 1:72, 1:500)")
    ap.add_argument("--print-notes", type=str, default=None, help="Optional 3D-printing notes for metadata.json & README.md")
    ap.add_argument("--gear-up", action="store_true", help="Strip landing gear when exporting 3D-print STL/3MF")
    ap.add_argument("--skip-print", action="store_true", help="Copy model.glb without running glb_to_print.py")
    ap.add_argument("--scale-factor", type=float, default=1.0, help="Uniform scale multiplier converting input GLB into 1:1 real-world meters (e.g. 5.714286 for 0.175 u/m rotorcraft)")
    ap.add_argument("--no-ground", action="store_true", help="Skip grounding lowest vertex to y = 0.000 m")
    ap.add_argument("--forward-axis", choices=["x", "z"], default="x", help="Model nose/length axis for dimensionsM ('x' for airliners, 'z' for specialty aircraft)")
    ap.add_argument("--allow-missing-model", action="store_true", help="Allow publishing diff/ even if model.glb is absent (not recommended)")
    ap.add_argument("--models-repo", type=Path, default=Path("."))
    ap.add_argument("--extra-renders", nargs="*", type=Path, default=[])
    ap.add_argument("--no-clean", action="store_true", help="Do not delete existing files in diff/ before copying")
    args = ap.parse_args(argv)

    result = publish_diff_pack(
        category=args.category,
        slug=args.slug,
        review_dir=args.review_dir,
        models_repo=args.models_repo,
        sources_path=args.sources,
        xray_dir=args.xray_dir,
        interior_dir=args.interior_dir,
        seatmap_dir=args.seatmap_dir,
        seatmap_spec=args.seatmap_spec,
        extra_renders=args.extra_renders,
        title=args.title,
        glb_path=args.glb,
        icao=args.icao,
        description=args.description,
        highlights=args.highlights,
        print_scale=args.print_scale,
        print_notes=args.print_notes,
        gear_up=args.gear_up,
        skip_print=args.skip_print,
        scale_factor=args.scale_factor,
        ground_to_zero=not args.no_ground,
        forward_axis=args.forward_axis,
        require_model=not args.allow_missing_model,
        clean_dest=not args.no_clean,
    )
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
