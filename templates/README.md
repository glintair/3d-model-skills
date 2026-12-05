# Photomatch Verification Script Templates

Standalone, engine-agnostic Python verification scripts and schemas (**MIT OR Apache-2.0**). `validate_unified_glb.py` requires **zero external dependencies** (Python 3 stdlib only); image-processing templates require **Pillow** (`python3 -m pip install pillow`).

## Scripts & Schemas Overview

| File | CLI / Schema Purpose |
|---|---|
| [`unified_multilayer_spec.json`](unified_multilayer_spec.json) | Machine-readable JSON schema defining the canonical 3-layer peelable glTF 2.0 node hierarchy (`Layer0_Exterior`, `Layer1_Interior`, `Layer2_Skeleton`, `Window_Anchors`), `y = 0.000 ± 0.005 m` grounding, screen UV slots, PBR limits, and print tolerances. |
| [`validate_unified_glb.py`](validate_unified_glb.py) | Zero-dependency stdlib-only `.glb` validator: detects multi-layer or legacy single-layer structure, checks `y = 0` grounding, enforces `0` protruding vertices in `Layer1_Interior` & `Layer2_Skeleton`, verifies `Window_Anchors`, screen UV slots, PBR/ORM sanity, and embedded texture dimensions. |
| [`make_preview.py`](make_preview.py) | Downscales any PNG/JPEG to `<= 1400 px` wide and `< 250 KB` JPEG for context-safe multimodal LLM inspection. |
| [`barrel_register.py`](barrel_register.py) | Renders pixel-picking grids (`--pixelgrid`), barrel-crown inverse-affine E-space overlays (`--egrid`), prints clickable `file://` URLs, and runs a numerical registration `--selftest` (`<= 1.5 px`). |
| [`overlay_compare.py`](overlay_compare.py) | Warps a side-on reference photo into render pixel space and emits `warped_photo.jpg`, posterized magenta `edges_over_photo.jpg`, `blend50.jpg`, a `2×2` diagnostic sheet, and copy-ready `file_urls` (`file://`) in JSON stdout. |
| [`ciede2000_probes.py`](ciede2000_probes.py) | Computes exact Sharma, Wu & Dalal (2005) CIEDE2000 color metrics across JSON probes, verifies Table-1 reference pairs at startup, flags noisy (`suspect`) boxes, and optionally fails CI if `ΔE00 > --max-de`. |
| [`build_review_pack.py`](build_review_pack.py) | Slices a full 12-panel compact review pack (`01_sheet.jpg`..`12_edges.jpg`, every file `<= 1400 px` and `< 250 KB`) plus `00_index.md` and `file_urls` JSON stdout for independent visual verification and final delivery summaries. |

---

## Quick Usage Examples

### 0. Unified Multi-Layer `.glb` Validator (Zero External Dependencies)
```bash
# Run built-in synthetic 3-layer PASS + defect-injection FAIL self-tests
python3 -B templates/validate_unified_glb.py --selftest

# Validate a contributor .glb (supports both Unified 3-Layer & legacy single-layer GLBs)
python3 -B templates/validate_unified_glb.py path/to/model.glb

# Enforce strict unified hierarchy + strict y=0 grounding + emit JSON report
python3 -B templates/validate_unified_glb.py path/to/model.glb --strict-unified --strict-grounding --json out/glb_report.json
```

### 1. Preview Downscaler (LLM Image Budget)
```bash
python3 templates/make_preview.py renders/hero_4k.png previews/hero_preview.jpg --max-w 1400 --max-kb 245
```

### 2. Pixel Grid & Barrel-Crown Registration
```bash
# Draw coordinate picking grid over real photo
python3 templates/barrel_register.py --pixelgrid refs/side_photo.jpg --out out/pixelgrid.jpg --step 50

# Overlay E-space measurement grid onto real photo using barrel-crown anchors
python3 templates/barrel_register.py \
  --egrid refs/anchors.json \
  --render-json renders/side_port.json \
  --out out/egrid_full.jpg

# Verify barrel-crown math numerically (<= 1.5 px identity, rotated & drooped-tip error)
python3 templates/barrel_register.py --selftest renders/side_port.png renders/side_port.json
```

### 3. 50/50 Photo-to-Render Blend & Magenta Edge Overlay
```bash
python3 templates/overlay_compare.py \
  --anchors refs/anchors.json \
  --render renders/side_port.png \
  --render-json renders/side_port.json \
  --out-dir out/overlay \
  --prefix model_side
```

### 4. CIEDE2000 Color Accuracy Gate (`ΔE00 <= 5.0`)
```bash
# Run standalone Sharma (2005) Table-1 math self-test
python3 templates/ciede2000_probes.py --selftest

# Evaluate color probes on a side render vs target palette and warped photo
python3 templates/ciede2000_probes.py \
  --anchors refs/anchors.json \
  --render renders/side_port.png \
  --render-json renders/side_port.json \
  --probes refs/probes.json \
  --colors refs/colors.json \
  --out out/color_metrics.json \
  --max-de 5.0
```

### 5. 12-Panel Compact Review Pack
```bash
python3 templates/build_review_pack.py \
  --id example_model \
  --anchors refs/anchors.json \
  --hires-render renders/side_port_4800.png \
  --hires-json renders/side_port_4800.json \
  --cfg refs/pack_config.json \
  --sheet out/overview_sheet.jpg \
  --out-dir out/review_pack
```

---

## Expected JSON Schemas

### `anchors.json` (Reference Photo Anchors)
```json
{
  "file": "ref_port.jpg",
  "side": "port",
  "nose": [128, 512],
  "tail": [1890, 474],
  "crown": [516, 398],
  "keel": [516, 580],
  "crown2": [1292, 396],
  "keel2": [1292, 578]
}
```

### `side_port.json` (Projected Render Anchors)
```json
{
  "modelId": "example_model",
  "view": "side_port",
  "anchors": {
    "nose": [140.0, 455.0],
    "tail": [2260.0, 405.0],
    "noseAxis": [140.0, 420.0],
    "tailAxis": [2260.0, 420.0],
    "crown022": [606.4, 310.0],
    "keel022": [606.4, 530.0],
    "crown066": [1539.2, 310.0],
    "keel066": [1539.2, 530.0],
    "finTip": [2190.0, 95.0]
  }
}
```

### `probes.json` & `colors.json`
```json
[
  { "name": "white_mid", "colorKey": "white", "x": [0.48, 0.56], "zn": [0.50, 0.72] },
  { "name": "navy_fin",  "colorKey": "navy",  "x": [0.84, 0.90], "zn": [1.80, 2.50] }
]
```
```json
{
  "white": "#FFFFFF",
  "navy": "#05164D"
}
```
