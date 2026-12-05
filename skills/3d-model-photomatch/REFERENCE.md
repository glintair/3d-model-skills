# Universal 3D Model Photomatch — Technical Reference

Complete equations, empirical calibration tables, registration proofs, material matrices, and review pack schemas accompanying [SKILL.md](SKILL.md).

---

## 1. Tone-Mapping & LookDev Calibration Evidence

### 1.1 Neutral (`1.00`) vs. AgX (`1.08` / `2.625`) Empirical Benchmark
Measured in a standard WebGL2/WebGPU PBR renderer on sunlit fuselage white (`zn ∈ [0.50, 0.72]`) and dark navy (`#05164D`) under daylight broadside illumination (`el = 34°, az = 58°`):

| Variant | Exposure | Sunlit White Luma | Sunlit White Hex | Deep Navy `#05164D` (ΔE00) | Synthetic Mean ΔE00 |
|---|---:|---:|---|---|---:|
| `AgX` (Baseline) | `1.08` | `78.88%` | `#C9C9CB` | `#002968` (`6.87`) | `11.35` |
| `AgX` (Boosted for 90% White) | `2.625–2.81` | `89.9%–90.6%` | `#E7E7E7` | Washed out | `18.11` (worse) |
| `Neutral` (Unfixed Rig/ORM) | `1.08` | `91.8%` | `#EAEAEF` | Lifted cobalt | `3.87` |
| **`Neutral` (Calibrated Rig + ORM Fix)** | **`1.00`** | **`93.78%`** | **`#EFEFF1`** | **`#001751` (`0.96`)** | **`2.54`** |

**Why This Happens Mathematically:**
- **`AgX` Log2 Curve & Inset Matrix:** Log2 spans `[-12.47, +4.03]` EV. Linear `1.0` lands at sRGB `0.792` (`#CACACA`). `AGX_INSET` cross-mixes `13.7% G + 11.2% B` into `R` and `9.5% R + 7.7% B` into `G` before tone compression, desaturating pure reds/yellows even at zero IBL. Pushing exposure `~2.7×` shoves every midtone into the desaturating highlight shoulder.
- **Khronos `Neutral` Linear Core & Dark Toe:** Stays linear up to `0.76` (preserving brand chroma) and subtracts `offset = min(0.04, x - 6.25 * x^2)` in the shadow toe, canceling low-level Fresnel veils so dark navies stay rich.

### 1.2 The glTF ORM `roughnessMap` Multiplication Trap
Many glTF 2.0 assets pack `R = AO`, `G = Roughness`, `B = Metalness` into one shared texture (`ormMap`).
- Per glTF 2.0 specification, `effectiveRoughness = material.roughness * ormMap.g`.
- If an asset bakes `ormMap.g ≈ 0.24` and runtime code also sets `material.roughness = 0.24`, the effective base roughness collapses to `0.24 × 0.24 = 0.058` — a mirror basecoat beneath clearcoat that reflects a milky sky veil over every dark/saturated color.
- **Correct Pattern:** When applying a scalar roughness or metalness override, save `material.roughnessMap` / `material.metalnessMap` on `userData` and detach them (`= null`, `needsUpdate = true`) **without calling `.dispose()`**, because `aoMap` shares the same GPU texture! Keep `aoMap` and `normalMap` bound.

### 1.3 Calibrated Exterior Daylight Rig & Paint Finish
- **Default Gloss Paint Finish:** `clearcoat: 0.60`, `clearcoatRoughness: 0.055`, `metalness: 0.03`, `roughness: 0.26`, `envMapIntensity: 0.90`, `specularIntensity: 0.45`.
- **Neutral Daylight Lighting Rig:** `sunLight` `#FFFBF4` (~5800 K) @ intensity `3.8`, `environmentIntensity = 0.34` (outdoor sky) / `0.80` (indoor hangar), `hemiFill` sky `#7A8FA8` / ground `#22201E` @ intensity `0.12`.
- **Outdoor Sky PMREM Ground Neutrality:** Replace bright blue lower-hemisphere ground (`[0.18, 0.28, 0.40]`) with neutral tarmac/earth (`[0.14, 0.14, 0.135]`) and desaturate horizon/mid/zenith bands `22–38%` at `altitude = 2000 m`.

---

## 2. Barrel-Axis Inverse-Affine Registration Math

### 2.1 Why Naive `nose -> tail` Fails
1. **3D Axis Pitch Bias:** Raw PCA on an elongated body with a vertical tail fin tilts the principal axis `1.2°–2.1°`. Refine longitudinal pitch using **Theil–Sen robust median slope** across the straight mid-body crown (`x ∈ [0.20, 0.70]`), keeping crown elevation variance `<= 0.008 R`.
2. **Drooped Nose / Upswept Tailcone Error:** Defining photo basis axis `e` from `nose -> tail` tilts the entire affine warp whenever a vehicle has a drooped nose or upswept tailcone, producing `50–60 px` registration errors across mid-body doors and windows.
3. **Barrel-Crown Basis (`templates/barrel_register.py`):**
   - Pick `nose`, `tail`, `crown` (`x ≈ 0.22`), `keel` (`x ≈ 0.22`), `crown2` (`x ≈ 0.66`), and optional `keel2` (`x ≈ 0.66`).
   - Unit longitudinal vector `e = normalize(crown2 - crown)` (flipped toward `tail`); projected length `L = dot(tail - nose, e)`.
   - Perpendicular upward unit vector `p = (-e_y, e_x)` (flipped toward `crown`); barrel radius `R = 0.5 * (h_crown - h_keel)` averaged with `(crown2, keel2)` if present.
   - Inverse affine mapping render pixel `(x_r, y_r)` → photo pixel `(x_p, y_p)` achieves **`<= 0.006 px`** error even on rotated and drooped-tip test cases (verified via `python3 templates/barrel_register.py --selftest`).

### 2.2 Render Anchor JSON Schema (`side_render.json`)
```json
{
  "modelId": "example_airliner",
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

### 2.3 Photo Anchor JSON Schema (`anchors.json`)
```json
{
  "file": "ref_port_90deg.jpg",
  "side": "port",
  "nose": [128, 512],
  "tail": [1890, 474],
  "crown": [516, 398],
  "keel": [516, 580],
  "crown2": [1292, 396],
  "keel2": [1292, 578]
}
```

---

## 3. CIEDE2000 Color Probe Specification

Implemented in `templates/ciede2000_probes.py` using exact **Sharma, Wu & Dalal (2005)** CIE `Lab` (D65 reference white `[0.95047, 1.00000, 1.08883]`, `kL = kC = kH = 1`):
- **Startup Self-Verification:**
  - Pair 1: `(50.0, 2.6772, -79.7751)` vs `(50.0, 0.0, -82.7485)` → `2.0425 (±0.0005)`
  - Pair 2: `(50.0, 2.5, 0.0)` vs `(73.0, 25.0, -18.0)` → `27.1492 (±0.0005)`
- **Probe JSON Schema (`probes.json`):**
  ```json
  [
    { "name": "white_mid", "colorKey": "white", "x": [0.48, 0.56], "zn": [0.50, 0.72] },
    { "name": "navy_fin",  "colorKey": "navy",  "x": [0.84, 0.90], "zn": [1.80, 2.50] }
  ]
  ```
- **Clean Patch Hygiene:** Sample the inner 60% of each box using per-channel median RGB; flag `suspect = true` if `stddev_luma > 0.03` (specular glare / window / panel seam inside box) or `hue_diff > 25°`.
- **Gate Thresholds:** Sunlit white `luma ∈ [0.90, 0.95]`, `|R - B| <= 12`; deep navy `luma <= 0.14`; all core brand probes **`ΔE00 <= 5.0`**.

---

## 4. Standard 12-Panel Visual Review Pack (`templates/build_review_pack.py`)

Every output JPEG is bounded to **`<= 1400 px` wide and `< 250 KB`** and indexed in `00_index.md`:

| # | Filename | Contents |
|---|---|---|
| 01 | `01_sheet.jpg` | Full multi-row comparison overview sheet |
| 02 | `02_side_full.jpg` | Warped original photo stacked directly above hi-res side render |
| 03 | `03_nose.jpg` | Aligned nose & forward entry crop (`x = -0.02..0.24`) |
| 04 | `04_title.jpg` | Aligned forward body / titles / window belt crop (`x = 0.08..0.50`) |
| 05 | `05_mid.jpg` | Aligned mid-body / wing root / engine / gear crop (`x = 0.34..0.70`) |
| 06 | `06_aft.jpg` | Aligned aft body / rear doors / tailcone crop (`x = 0.60..1.02`) |
| 07 | `07_fin.jpg` | Side-by-side vertical tail / empennage (`x = 0.76..1.03`) |
| 08 | `08_tail_closeup.jpg` | Tail close-up photo vs close-up render |
| 09 | `09_hero.jpg` | 3/4 hero photo vs 3/4 hero render |
| 10 | `10_title_render.jpg` | Macro title/emblem & hardware detail render |
| 11 | `11_other_side.jpg` | Opposite side symmetry & orientation check |
| 12 | `12_edges.jpg` | Posterized magenta render edges overlaid onto warped real photo |

---

## 5. Independent Verifier Error-First Rubric

An independent verifier MUST reject (`[FAIL]` / `CHANGES REQUESTED`) if ANY of the following holds:
1. **Geometric Ghosting:** Double edges in `blend50.jpg` or `12_edges.jpg` on wheels, struts, gear doors, fuselage doors, window belt height/cadence, fin sweep, pylons, or primary emblems.
2. **Paper-Thin Geometry:** Any door, intake cowl, wing/winglet trailing edge, jetbridge, canopy, or frame visible as a single-sided flat plane.
3. **Plastic / Uncalibrated PBR:** Uniform toy-plastic specular sheen, active ORM multiplication mirror-paint bug, blue-washed dark navy, or grey sunlit white (`< 90%` luma under Neutral 1.00).
4. **Colorimetry Failure:** Any core brand probe exceeding `ΔE00 > 5.0` without an explicit, documented reference-photo exposure justification.
5. **Interior Sky Holes:** Any gap, back-face leak, or missing bulkhead/floor/overhead geometry visible across the 6-angle 360° sweep.
6. **X-Ray Protrusion or Teardown Leak:** Any `protrudingVertices > 0`, unaligned engine cores (`>= 0.15 m`), duplicated proxy fans/gear, or mutated scene state after teardown.
7. **Image Budget Violation:** Attempting to verify from tiny uncropped thumbnails only, or skipping close-ups of refined features.

---

## Organized `diff/` Schema, Multi-Layer X-Ray Overlays & Exact Airline Seat Maps

- **Organized `diff/` Layout (`templates/publish_diff.py`):** Every passed model publishes into `<category>/<slug>/diff/` with `manifest.json` (`schemaVersion: 1`), repo-relative `INDEX.md`, `ATTRIBUTION.md`, and 5 canonical subfolders (`exterior/`, `xray/`, `interior/`, `seatmap/`, `renders/`), displayed live per model on `https://glintair.github.io/3d-models/?model=<category>/<slug>&view=diff`.
- **X-Ray Multi-Layer Overlays (`templates/xray_multilayer_overlay.py`):** Color-coded passes composited onto camera-matched real photos (`Cyan #22D3EE = L0 Exterior`, `Amber #F59E0B = L1 Structure`, `Magenta #EC4899 = L2 Systems/Propulsion/Gear`, `Emerald #10B981 = L3 Interior/Seats`) with `--strict` zero-protrusion containment checks (`protrusionRatio <= 0.002`).
- **Interior Decoration & Exact Airline Seat-Map 1:1 Lock (`templates/seatmap_overlay.py`):** Matches real airline passenger cabin photos (e.g., United `UA857` B77W Polaris 1-2-1 / Premium Plus 2-4-2 / Economy 3-4-3, `CIEDE2000 ΔE00 <= 5.0`) and enforces exact `seatmap_spec.json` & `Seat_<row><letter>` GLB node parity (`validate_unified_glb.py --seatmap-spec`) plus orthographic top-down seatmap diff overlays and original `seatmap_3d_blueprint.jpg`.
