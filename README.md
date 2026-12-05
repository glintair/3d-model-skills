# `glintair/3d-model-skills`

[![License: MIT OR Apache-2.0](https://img.shields.io/badge/License-MIT%20OR%20Apache--2.0-blue.svg)](#license)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-Claude%20Code%20%7C%20Cursor%20%7C%20Codex%20%7C%20Antigravity-7c3aed.svg)](#how-to-use)
[![glTF 2.0](https://img.shields.io/badge/glTF%202.0-Khronos%20PBR-22c55e.svg)](#skills-catalog)
[![CIEDE2000 Gate](https://img.shields.io/badge/Color%20Gate-%CE%94E00%20%E2%89%A4%205.0-f59e0b.svg)](#verification-templates)

**AI Agent Skills and quantitative visual verification tools that stop coding agents from guessing 3D models from memory.** Enforces multi-angle photo-locked geometry (`50/50` blend + magenta edge overlays), calibrated PBR LookDev (`CIEDE2000 ΔE00 <= 5.0`), 360° watertight interiors, geometry-aligned X-Ray cutaways, and manifold `.stl`/`.3mf` 3D-print export.

- **Live 3D Outcome Gallery (59 Verified Models):** **[https://glintair.github.io/3d-models/](https://glintair.github.io/3d-models/)**
- **Companion Open-Source 3D Library:** **[`glintair/3d-models`](https://github.com/glintair/3d-models)** (`.glb`, `.stl`, `.3mf`, and verification `diff/` packs used by the **GlintAir** app at [glintair.com](https://www.glintair.com/))

---

## What the Outcome Looks Like

Every asset built with these skills produces a standardized **Unified Multi-Layer `.glb`** (exterior, peelable interior, internal skeleton), millimeter-ready **`.stl` / `.3mf` 3D prints**, and **visual verification diff plates** locked 1:1 to real photographs:

| 1:1 Photo-Locked Geometry (`overlay_compare.py`) | 1:1 Model-Aligned X-Ray (`xray-model-alignment`) |
|---|---|
| ![Airbus A350-900 4-up photomatch diff sheet showing warped real photo, unbranded 3D render, magenta edge overlay, and 50/50 blend](docs/images/demo_02_photomatch_4up_a359.jpg) | ![Boeing 737-800 50/50 X-Ray glass and half-cutaway alignment over a real photograph](docs/images/demo_04_xray_5050_b738.jpg) |
| **Unified Multi-Layer Peelable `.glb` (`validate_unified_glb.py`)** | **Live Browser 3D Console + `.stl` / `.3mf` Print Export** |
| ![Unified Multi-Layer Peelable Boeing 737-800 showing Day/Night garage floor grounding, Layer 1 roof peel interior, and Layer 2 structural skeleton](docs/images/demo_05_unified_peel_b738.jpg) | ![Interactive 3D Model Console at glintair.github.io/3d-models displaying Boeing 737-800 GLB with STL and 3MF downloads](docs/images/demo_07_console_viewer.jpg) |

**Inspect live examples built with these skills:**
[Boeing 737-800](https://glintair.github.io/3d-models/?model=aircraft/boeing-737-800) · [Airbus A380-800](https://glintair.github.io/3d-models/?model=aircraft/airbus-a380-800) · [Honda HA-420 HondaJet](https://glintair.github.io/3d-models/?model=aircraft/honda-ha-420-hondajet) · [Robinson R66](https://glintair.github.io/3d-models/?model=aircraft/robinson-r66-turbine) · [San Francisco Airport (KSFO)](https://glintair.github.io/3d-models/?model=airports/ksfo-san-francisco)

---

## How to Use

### 1. Install the Skills Into Your Coding Agent

```bash
# Universal Agent Skills CLI (Claude Code, Cursor, Codex, etc.)
npx skills add glintair/3d-model-skills
```

Or copy `skills/*` manually into your agent's skill folder:

```bash
# Repo-scoped (.agents/skills — Codex CLI, Antigravity, multi-agent repos)
mkdir -p .agents/skills && cp -r path/to/3d-model-skills/skills/* .agents/skills/

# Claude Code (project or global)
mkdir -p .claude/skills && cp -r path/to/3d-model-skills/skills/* .claude/skills/

# Cursor
mkdir -p .cursor/skills && cp -r path/to/3d-model-skills/skills/* .cursor/skills/
```

### 2. Ask Your Agent to Build & Verify a 3D Model

```text
Use 3d-model-photomatch, pbr-lookdev-calibration, and 3d-print-export to build a 1:1
photo-matched glTF 2.0 (.glb) of [subject] from multi-angle reference photos. Run
overlay_compare.py and ciede2000_probes.py (ΔE00 <= 5.0), pass independent visual review,
and export watertight .stl and .3mf files.
```

### 3. Run the Verification Scripts Directly

```bash
# 0. Validate Unified Multi-Layer .glb hierarchy, y=0 grounding & 0-protrusion (stdlib-only)
python3 -B templates/validate_unified_glb.py --selftest
python3 -B templates/validate_unified_glb.py path/to/model.glb

python3 -m pip install pillow

# 1. Draw a pixel measurement grid onto a reference photograph
python3 templates/barrel_register.py --pixelgrid ref_side.jpg --out out/pixelgrid.jpg

# 2. Generate 50/50 blend + magenta edge overlay + 2x2 diagnostic sheet
python3 templates/overlay_compare.py \
  --anchors anchors.json --render side_render.png --render-json side_render.json --out-dir out/overlay

# 3. Enforce Sharma (2005) CIEDE2000 color accuracy (exits 1 if any core probe > 5.0)
python3 templates/ciede2000_probes.py \
  --anchors anchors.json --render side_render.png --render-json side_render.json \
  --probes probes.json --colors colors.json --out out/color_metrics.json --max-de 5.0

# 4. Downscale inspection sheets to multimodal context budget (<=1400px, <250KB)
python3 templates/make_preview.py out/overlay/overlay_4up.jpg out/preview_4up.jpg
```

---

## Why This Exists

Left unguided, AI coding agents fall into six predictable 3D failures: **modeling from memory**, **`AgX`/ORM washout** (`0.24 × 0.24 = 0.058` roughness trap), **paper-thin plastic planes**, **sky holes behind interior cameras**, **non-manifold unprintable meshes**, and **self-certification bias**. `glintair/3d-model-skills` enforces quantitative pixel, color, watertightness, and printability gates at every step:

```mermaid
flowchart LR
    K["1. Install SKILL.md<br/>(.agents / .claude / .cursor)"] --> R["2. Measure Real Photos<br/>(pixelgrid + anchors)"]
    R --> B["3. Build Solid PBR<br/>glTF 2.0 (.glb)"]
    B --> V["4. Verify & Review<br/>(50/50 Blend, Magenta Edges, ΔE00)"]
    V -->|"Delta Found"| B
    V -->|"Pass (ΔE00 <= 5.0)"| P["5. Export .stl/.3mf &<br/>Inspect in 3D Console"]
```

<details>
<summary><strong>More Outcome Plates:</strong> Coordinate grids, A380 double-deck registration &amp; 6-direction 360° cockpit audit</summary>

- **Coordinate Measurement Grid (`barrel_register.py --pixelgrid`):**
  ![Coordinate picking grid drawn on an Airbus A350-900 reference photograph](docs/images/demo_01_pixelgrid_a359.jpg)
- **Airbus A380-800 Double-Deck 4-Up Overlay (`overlay_compare.py`):**
  ![Airbus A380-800 Superjumbo 4-up photomatch diff sheet showing double-deck silhouette, four nacelles, magenta edge lock, and 50/50 blend](docs/images/demo_03_photomatch_4up_a388.jpg)
- **6-Direction 360° Watertight Cockpit Audit (`interior-360-cockpit`):**
  ![6-direction 360-degree watertight cockpit enclosure audit showing Forward, Left 90, Right 90, Overhead, Footwell/Pedals, and 180-degree Aft Bulkhead](docs/images/demo_06_cockpit_360_b738.jpg)

</details>

---

## Skills Catalog

| Skill | What It Enforces |
|---|---|
| [`3d-model-photomatch`](skills/3d-model-photomatch/SKILL.md) ([ref](skills/3d-model-photomatch/REFERENCE.md)) | 5-stage multi-angle photomatch, Unified Multi-Layer `.glb` (`Layer0_Exterior` / `Layer1_Interior` / `Layer2_Skeleton` / `Window_Anchors`), 50/50 & magenta-edge zero-ghosting audits, and independent read-only verification. |
| [`blender-pipeline`](skills/blender-pipeline/SKILL.md) | Reproducible headless Blender (`bpy`) & `blender-mcp` modeling, `y = 0.000 ± 0.005 m` grounding, beltline roof splits, packed ORM/normal baking, and STL repair. |
| [`pbr-lookdev-calibration`](skills/pbr-lookdev-calibration/SKILL.md) | Khronos `Neutral` vs `AgX` selection, glTF ORM `roughnessMap` trap prevention, neutral outdoor sky PMREM lighting, and CIEDE2000 `ΔE00 <= 5.0` gates. |
| [`xray-model-alignment`](skills/xray-model-alignment/SKILL.md) | 64-station hull/airfoil triangle slicing, concentric engine core placement, zero protruding internal vertices, and X-Ray-over-photo alignment. |
| [`interior-360-cockpit`](skills/interior-360-cockpit/SKILL.md) | Mandatory 6-direction 360° hole audit, crease-angle bevel preservation, tactile anti-plastic hardware, seatmap parity, and interactive `CanvasTexture`/`VideoTexture` screen slots. |
| [`airport-3d-photomatch`](skills/airport-3d-photomatch/SKILL.md) | WGS-84-to-ENU geodetic alignment (`±5 m`), orthophoto + landmark 50/50 compare loops, solid jetbridge/tower thickness, and Day/Night lighting calibration. |
| [`3d-print-export`](skills/3d-print-export/SKILL.md) | Watertight manifold `.stl` / `.3mf` export (`>= 1.0 mm` trailing edges/struts, Boolean/voxel union, gear-up stand sockets, and multi-color `.3mf`). |

## Verification Templates

Drop-in Python tools under [`templates/`](templates/README.md):

| File | Purpose |
|---|---|
| [`templates/unified_multilayer_spec.json`](templates/unified_multilayer_spec.json) | JSON Schema for Unified Multi-Layer Peelable `.glb` assets. |
| [`templates/validate_unified_glb.py`](templates/validate_unified_glb.py) | Zero-dependency `.glb` validator (layers, `y = 0` grounding, zero protrusion, UV slots, PBR/ORM). |
| [`templates/inspect_moving_parts.py`](templates/inspect_moving_parts.py) | Zero-dependency rotor/propulsor/gear/flap pivot & eccentricity verifier. |
| [`templates/barrel_register.py`](templates/barrel_register.py) | Pixel-picking grids (`--pixelgrid`) and inverse-affine barrel calibration (`--egrid`). |
| [`templates/overlay_compare.py`](templates/overlay_compare.py) | Warps reference photos into render space and emits `blend50`, magenta `edges_over_photo`, and `2×2` sheets. |
| [`templates/ciede2000_probes.py`](templates/ciede2000_probes.py) | Exact Sharma (2005) CIEDE2000 colorimetry gate (`--max-de 5.0`). |
| [`templates/xray_multilayer_overlay.py`](templates/xray_multilayer_overlay.py) | Color-coded multi-layer X-Ray overlays (`L0`–`L3`) over real photos with protrusion checks. |
| [`templates/seatmap_overlay.py`](templates/seatmap_overlay.py) | 1:1 airline seat-layout & cabin texture CIEDE2000 verification + schematic blueprint renderer. |
| [`templates/publish_diff.py`](templates/publish_diff.py) | Packages license-clean `diff/` verification bundles and `catalog.json` entries. |
| [`templates/build_review_pack.py`](templates/build_review_pack.py) & [`make_preview.py`](templates/make_preview.py) | Compact `< 250 KB` JPEG downscaling and 12-panel review sheet packaging. |

---

## Contributing & License

Contributions (new domain checklists, verification scripts, and engine adapters) are welcome — see [CONTRIBUTING.md](CONTRIBUTING.md) and [CHANGELOG.md](CHANGELOG.md).

Dual-licensed under **[MIT](LICENSE-MIT)** OR **[Apache-2.0](LICENSE-APACHE)**. Third-party Wikimedia Commons reference composites in [`docs/images/`](docs/images/ATTRIBUTION.md) (`demo_01`–`demo_04`) retain their respective `CC BY 4.0` / `CC BY-SA 4.0` licenses.
