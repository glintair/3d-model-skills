---
name: 3d-model-photomatch
description: >-
  Build, refine, or audit ANY 3D model (aircraft, spacecraft, vehicles,
  interiors, cockpits, architectural landmarks, products, or planetary bodies)
  to 1:1 photo-matched accuracy against real multi-angle photographs. Enforces
  real-photo-first blueprinting, calibrated PBR LookDev (Neutral vs AgX, ORM
  safety, CIEDE2000 ΔE00 <= 5.0), barrel-axis 50/50 blend & magenta edge
  zero-ghosting audits, solid structural thickness, 360° watertight interiors,
  independent read-only visual verification, and strict preview image budgets
  (<= 1400 px, < 250 KB). Use whenever creating or upgrading any 3D asset.
---

# Universal 3D Model Photomatch Skill

> For complete calibration derivations, CIEDE2000 verification formulas, barrel-axis affine math, anti-plastic material matrices, and 12-panel review pack specs, see [REFERENCE.md](REFERENCE.md). For deep domain protocols, pair with [`blender-pipeline`](../blender-pipeline/SKILL.md), [`pbr-lookdev-calibration`](../pbr-lookdev-calibration/SKILL.md), [`interior-360-cockpit`](../interior-360-cockpit/SKILL.md), [`xray-model-alignment`](../xray-model-alignment/SKILL.md), [`airport-3d-photomatch`](../airport-3d-photomatch/SKILL.md), and [`3d-print-export`](../3d-print-export/SKILL.md).

## Non-Negotiable Core Principles

1. **Engineering-Grade Fidelity — Never a "Toy":** Every 3D asset must stand up to inspection by domain engineers and enthusiasts — real published dimensions, solid structural wall thickness, physically grounded PBR materials, and zero raw primitive placeholders on hero surfaces.
2. **Standard Portable Khronos glTF 2.0 (`.glb`):** Author models in standard glTF 2.0 binary using universal PBR extensions (`metallicRoughness`, `KHR_materials_clearcoat`, `KHR_materials_ior`, `KHR_materials_sheen`, standard `TEXCOORD_0`/`NORMAL`/`TANGENT`, Draco/Meshopt/WebP) so assets transfer cleanly across Three.js, Filament, Blender, Godot, Babylon.js, and Unreal.
3. **Multi-Source Multi-Angle Real Photos First — Zero Modeling From Memory:** Before authoring or editing ANY mesh, architectural structure, texture, decal, or material, fuse multiple real-world visual sources in a local scratch `refs/` folder (with `SOURCES.md` recording URLs and licenses — never commit copyrighted photos into production repos): **HD satellite & oblique aerial orthophotos** (for airports, campuses & terrain), **real photographs taken by people from multiple distinct angles** (front, 3/4 nose, broadside, 3/4 aft, top/aerial, landside/airside ground views, and occupant eye-level POV), **structural hardware close-ups**, and **real Day/Golden-Hour/Night/Weather lighting photos**. Inspect every photo visually and record measured dimensions and anchor coordinates first — NEVER judge a 3D structure from a single silhouette or flat vector footprint alone.
4. **Mandatory Build → Screenshot → Photo-Compare → Adjust Loop & Diff-Photo Summary URLs (Never One-Shot):** After EVERY edit, rebuild/export `.glb`, render fresh screenshots from angles matched to the real photographs, composite visual diff photos (`--pixelgrid`/`--egrid` grids, `overlay_compare.py` `*_4up.jpg` / `*_blend50.jpg` / `*_edges_over_photo.jpg`, plus `build_review_pack.py` `01_sheet.jpg`..`12_edges.jpg`, or `sheet_360_*.jpg` / `xray_sheet_match` / 50/50 orthophoto sheets as applicable), inspect downscaled previews, list every remaining geometric or material delta, and keep iterating until the built 3D model visually locks onto the photograph. **When finishing any 3D model build or refinement, ALWAYS print clickable `file://` URLs (or workspace-relative paths) to the generated diff photo files directly in the final delivery summary** so the user can inspect the photo-to-model diff immediately.
5. **Never Self-Certify — Independent Read-Only Verifier:** The author is biased by the code it just wrote. Every build MUST pass an **independent read-only reviewer** (subagent or peer verifier) performing an error-first audit (`[PASS]`/`[FAIL]`), plus a **blind recognition check** on hero assets.
6. **Strict Preview Image Budget:** ALWAYS downscale every inspection image to **`<= 1400 px` wide and `< 250 KB` JPEG** (e.g., `python3 templates/make_preview.py <in> <out.jpg>`) before reading it with an LLM, and inspect **STRICTLY ONE image per read call**. Never feed raw 4K/4800px PNGs or batched image dumps into agent context.
7. **Single Canonical Display Model Everywhere (Zero Diverging Legacy Duplicates):** Every app surface that displays an aircraft, spacecraft, or airport (3D Hangar, Space Map & Close-Up, Space POV, Flight Chase, Window View exterior wing, Airport live traffic, and Web Gallery) MUST render the **exact same canonical photo-matched `.glb` model**. Never keep diverging legacy 2D cartoon close-ups or crude primitive fallback meshes in parallel with an upgraded `.glb`.
8. **Reality Night Photo Building & Exterior Illumination:** Whenever an asset or airport supports Night/Dusk rendering, match real night photographs of that exact structure or vehicle — realistic mullioned architectural interior glazing (`2700K–4200K`), signature landmark uplighting, calibrated roadway/apron streetlights, and crisp aviation/navigation lighting — never flat uniform neon blocks or unlit silhouettes.

---

## The Mandatory 5-Stage Photomatch Pipeline

### Stage 1: Reference Photo Acquisition & Measured Blueprint
1. **Check Official Public-Domain CAD/Agency Models First (Spacecraft / Scientific Subjects):** Where official public-domain assets exist (e.g., NASA/JPL public-domain `.glb`/textures), verify commercial license compatibility, strip restricted agency emblems if required, and **still** fetch real mission/cleanroom photos to recalibrate PBR materials (legacy agency exports often ship with `metallicFactor: 0` on gold foils, mirrors, and brushed titanium).
2. **Collect 4–6+ Multi-Angle Real Photographs:**
   - **Vehicles / Aircraft / Products:** Dead-90° port & starboard side profiles (for affine registration), 3/4 front hero, 3/4 rear, propulsion/intake/wheel macro close-ups, tail/emblem close-ups.
   - **Interiors / Cockpits / Cabins:** Occupant eye-point hero, left/right side consoles, overhead, floor/pedals, and 180° aft bulkhead.
   - **Architecture / Landmarks:** Aerial orthophoto + oblique daytime hero + tower/facade close-up + dusk/night lighting.
3. **Inspect Photos & Write `BLUEPRINT.md` + `anchors.json`:**
   - Run `python3 templates/barrel_register.py --pixelgrid <ref.jpg> --out pixelgrid.jpg` to pick exact pixel anchors (`nose`, `tail`, `crown`, `keel`, `crown2`, `keel2`).
   - Record real dimensions (`length`, `span`/`width`, `height`, `L/D`), sweep angles, feature stations, window/door/rivet cadences, target brand hex values, surface roughness cues, **and an explicit `## Moving Parts & Articulation` table** identifying every moving component on the photographed subject (e.g., helicopter main & tail/Fenestron rotors with blade counts, side, and shaft tilt/cant; LTA Pathfinder 1's 12 flank & stern propulsors; Zeppelin NT's 2 flank + 2 stern propulsors; jet turbofans; GA/turboprop propellers; retractable landing gear; flaps/spoilers/control surfaces; wipers/window shades; flashing beacons/strobes; spacecraft solar arrays/dishes).

### Stage 2: Solid-Thickness Photo-Mapped PBR Construction
1. **Zero Paper-Thin Surfaces:** Give every thin structural element closed 3D thickness:
   - Solid beveled doors/hatches (`3–5 cm` scale-equivalent with inner rib backing and chamfered perimeter — never 1-sided planes).
   - Deep double-walled intakes/cowls with rounded leading lips flowing into recessed internal ducts and rotating hardware.
   - Closed non-zero trailing edges on airfoils, fins, spoilers, and winglets; sculpted recessed window frames (never flat stickers).
2. **Moving-Part Node Separation, Hub-Centered Pivots & Portable Motion Metadata (`extras.glintMotion`):**
   - **Never fuse moving parts into static meshes:** Author every helicopter rotor, airship propulsor/propeller, turbofan rotor, landing gear assembly, flap/slat/spoiler/control surface, wiper, window shade, and flashing beacon/strobe as its own separate glTF node.
   - **Centered Hub / Hinge Pivot (`0` wobble):** Place each spinning node's `translation` strictly at its real physical shaft/hub center (local radial pivot eccentricity `<= 0.25`, target `0.00`) and orient its `rotation` quaternion to the real shaft tilt/cant (e.g., forward mast tilt, canted tail rotor, lateral airship yaw thruster).
   - **Canonical Naming + Anti-Double-Spin + `node.extras.glintMotion`:** Use canonical rig names (`fan_rotor_0 -> rotor_main`, `fan_rotor_1 -> rotor_tail` / `rotor_tail_fenestron`, `fan_rotor_0..N`, `Fan_*`, `Prop_*`, `Gear_*`, `Flap_*`, `spoiler_*`, `wiper_*`, `Window_Shade_*`, `strobe_*` / `beacon_*` / `nav_*`) AND optionally attach standard glTF 2.0 `node.extras.glintMotion` (`{ kind, motion, axis, direction, rpmNominal, minAngleDeg, maxAngleDeg }`) so viewers and automated validators identify every moving part portably.
3. **Sub-Millimeter Safe Normal Smoothing:** Do NOT use naive fixed-epsilon normal welders (e.g., Three.js `BufferGeometryUtils.toCreasedNormals`, which hardcodes a `1 cm` spatial hash and collapses millimeter bevels). Use a bounding-diagonal relative tolerance (`tol = clamp(diag * 1e-5, 1e-7, 1e-5)`).
4. **Clean Non-Mirrored UVs & Named Runtime Slots:**
   - Keep `flipY = false` glTF UV convention with split non-mirrored left/right islands for text, flags, and directional emblems.
   - Name material and animation slots deterministically (e.g., `hull_paint`, `tail_paint`, `display_screen_*`, `rotor_*`, `gear_*`, `cabin_blind_*`) and preserve them across mesh optimization (`dedup`, `prune`, `weld`, WebP).
   - Keep textures `<= 2048 px` (4K only where specifically justified for hero livery sheets) and `< 65,535` vertices per primitive when targeting Uint16 mobile backends.

### Stage 3: Calibrated Rendering, 50/50 Overlays, Color Probes & Self-Adjustment
1. **Calibrated LookDev (see [`pbr-lookdev-calibration`](../pbr-lookdev-calibration/SKILL.md)):**
   - **Daylight brand-accurate exteriors:** Khronos `NeutralToneMapping` (`exposure = 1.00`), detached ORM `roughnessMap`/`metalnessMap` when applying scalar finish (keeping `aoMap` & `normalMap` intact!), neutral tarmac/earth sky PMREM ground bounce (`[0.14, 0.14, 0.135]`), calibrated gloss paint finish (`clearcoat 0.60, clearcoatRoughness 0.055, metalness 0.03, roughness 0.26, envMapIntensity 0.90, specularIntensity 0.45`).
   - **Interiors, spacecraft & twilight/night:** `AgXToneMapping` + tight-frustum soft shadows + calibrated PMREM IBL + high-threshold bloom (`> 1.15`).
2. **Barrel-Axis 50/50 Blend & Magenta Edge Diagnostics:**
   - Render telephoto (`fov ~6°`) dead-90° side elevations (`2400×800` or `4800×1600`) plus 3/4 hero, rear, and close-up angles.
   - Run `python3 templates/overlay_compare.py` to generate `warped_photo.jpg`, posterized magenta `edges_over_photo.jpg`, `blend50.jpg`, and `4up.jpg`.
   - Build a 12-panel compact review pack via `python3 templates/build_review_pack.py` (every file guaranteed `<= 1400 px`, `< 250 KB`).
3. **Geometry-First Zero-Ghosting Audit (Check Geometry BEFORE Paint!):**
   - Inspect `blend50.jpg` and `12_edges.jpg` (1 preview per read call) for **0 px ghosting** across:
     - **Wheels & gear:** tire outer diameters, bogie wheel counts, strut `(s)` stations, ground contact height, gear-door outlines.
     - **Openings & cadences:** door stations & heights, window belt height/size/span and blank-plug cadences, cockpit pane geometry.
     - **Silhouettes & fairings:** fin LE sweep & dorsal fillet, slim aerodynamic pylons, recessed dark exhaust nozzles, blunt beveled tailcones/APU openings, winglets/chevrons.
4. **Quantitative CIEDE2000 Color Gate:**
   - Run `python3 templates/ciede2000_probes.py --max-de 5.0` (verifies Sharma 2005 Table 1 at startup).
   - Enforce sunlit white sRGB luma `∈ [0.90, 0.95]` (`|R - B| <= 12`), deep navies `luma <= 0.14`, and all core brand probes **`ΔE00 <= 5.0`**.
5. **Automated Moving-Part & Pivot Verification (`templates/inspect_moving_parts.py`):** Run `python3 templates/inspect_moving_parts.py path/to/model.glb --strict` (with `--expect-kind`, e.g., `rotor_main=1,rotor_tail=1` for helicopters, `propeller_or_fan=12` for LTA Pathfinder 1, `propeller_or_fan=3,lateral_thruster=1` for Zeppelin NT, `propeller_or_fan=2` for twinjets) to verify every moving part listed in `BLUEPRINT.md` is detected with exact count, shaft axis/cant, non-zero radius, and centered zero-wobble pivot (`eccentricity <= 0.25`).
6. **X-Ray Multi-Layer Diff Overlays (`templates/xray_multilayer_overlay.py`):** For aircraft cutaways / Unified Multi-Layer models, render camera-matched passes for Exterior (`L0`), Structure (`L1`), Systems/Propulsion/Gear (`L2`), and Interior/Seats (`L3`) and composite color-coded multi-layer overlays directly over the real photo (`Cyan=Exterior`, `Amber=Structure`, `Magenta=Systems`, `Emerald=Interior`), verifying zero protrusion (`--strict`).
7. **Interior Decoration, Seat Texture Compare & Exact Airline Seat-Layout 1:1 Lock (`templates/seatmap_overlay.py`):** For aircraft cabins, match every cabin class's seat shells, upholstery weave/stitching, lighting sconces, side tables, overhead bins, galleys, and bulkheads line-by-line and color-by-color (`ΔE00 <= 5.0`) against real airline passenger photographs (e.g., United `UA857` B77W Polaris 1-2-1 / Premium Plus 2-4-2 / Economy 3-4-3). Author `seatmap_spec.json` matching the airline's exact seat-selection chart (row numbers, abreast layout, odd/even stagger, exits, galleys, lavatories, wing-overlap rows, tapered tail rows) and generate BOTH the **Real-vs-Rendered Seat Layout Compare Pack** (`--seatmap-image ... --topdown-render ...` -> `seatmap_overlay_4up.jpg`, `seatmap_blend50.jpg`, `seatmap_edges_over_map.jpg`, `seatmap_3d_blueprint.jpg`) AND the **Seat Texture & Decoration Compare Overlay** (`--seat-photo ... --seat-render ... --seat-probes-json ...` -> `seat_texture_compare_4up.jpg`, `seat_texture_blend50.jpg`, `seat_texture_edges_over_photo.jpg` with CIEDE2000 `ΔE00 <= 5.0` fabric/shell/trim swatch strip), verifying 1:1 `Seat_<row><letter>` parity (`--blueprint --strict`).
8. **Self-Adjustment Loop:** If ANY ghosting, thickness flaw, plastic material cue, sky hole, moving-part pivot/count failure, X-Ray protrusion, interior/seatmap mismatch, or `ΔE00 > 5.0` remains, edit the model/material/livery, rebuild, re-render, and re-compare before inviting verification.

### Stage 4: Mandatory Independent Read-Only Visual Verification
Never ship on self-review alone. Hand off ONLY the compact review pack (`00_index.md`, `01_sheet.jpg`..`12_edges.jpg`, `blend50.jpg`), `color_metrics.json`, `refs/`, and automated test logs to an **independent read-only verifier**:
1. **Error-First Audit:** The verifier inspects every downscaled plate (strictly 1 image per read call) against the real reference photos and lists **every defect first** (geometry offset, double-ghosted doors/wheels/windows/fins, paper-thin edges, plastic materials, color shift, clipping, sky holes) before issuing an explicit **`[PASS]` (`APPROVED`)** or **`[FAIL]` (`CHANGES REQUESTED`)** verdict.
2. **Blind Recognition Check (Hero Assets):** Give a separate 1-turn subagent **ONLY** a single unlabelled hero render JPEG (no model name, no filename hint, no prompt hint) and ask: *"What exact real-world object is this, how confident are you (%), does it look AAA/photo-real or toy/plastic, and what looks off?"*

### Stage 5: Fix → Rebuild → Re-Compare → Re-Verify Until `[PASS]`
1. Fix every cited defect at its root cause (never bend paint to hide misaligned mesh geometry; never tweak hex codes to compensate for a broken ORM/tone-mapping rig).
2. Rebuild, re-render matched angles + fresh overlays + fresh CIEDE2000 probes, verify all automated unit/render tests pass with `0` console/page errors, and re-submit until the independent verifier returns **`[PASS]`**.
3. **Publish Full Model Bundle + Organized Diff Pack Together in Consistent Kebab-Case Folder (`3d-models/<category>/<kebab-slug>/`) (Mandatory):** Immediately after independent Stage 4 `[PASS]`, publish the actual **1:1 real-world meter grounded `model.glb` (`y = 0.000 m`)**, `metadata.json`, `README.md`, watertight `print/<slug>_<scale>.stl` + `.3mf`, AND the canonical 5-subfolder `diff/` pack (`manifest.json`, `INDEX.md`, `ATTRIBUTION.md`, `exterior/`, `xray/`, `interior/`, `seatmap/`, `renders/`, each JPEG `<= 1400 px` and `<= 250 KB`) together inside ONE consistent lowercase kebab-case folder (`aircraft/<manufacturer>-<model>/`, e.g. `boeing-737-800`, `lta-pathfinder-1`, `robinson-r66-turbine`; `airports/<icao>-<name>/`, e.g. `ksfo-san-francisco`) using `templates/publish_diff.py` — **NEVER publish orphan `diff/`-only folders without `model.glb`**:
   ```bash
   python3 templates/publish_diff.py \
     --category aircraft --slug <manufacturer-model-slug> \
     --icao <ICAO> --title "<Display Name>" \
     --glb path/to/model.glb \
     --scale-factor <meters_per_glb_unit> --forward-axis <x|z> \
     --print-scale <1:200|1:48|1:72|1:350|1:500> \
     --review-dir path/to/review \
     --xray-dir path/to/xray \
     --interior-dir path/to/interior \
     --seatmap-dir path/to/seatmap \
     --seatmap-spec path/to/seatmap_spec.json \
     --sources path/to/refs/SOURCES.md \
     --models-repo path/to/3d-models
   ```
   - **Public License Gate (All 5 Subfolders):** Publish ONLY original 3D renders/blueprints (`renders/`, `interior/cockpit_360.jpg`, `seatmap/seatmap_3d_blueprint.jpg`) and composites derived from freely licensed (`CC BY`, `CC BY-SA`, `CC0`, `GFDL`, `Public Domain`) reference photographs, with full per-photo credits & license links in `diff/ATTRIBUTION.md` and zero machine-local paths in `diff/INDEX.md`. Strictly exclude copyrighted / All-Rights-Reserved third-party press photos, proprietary user photos, or copyrighted airline seatmap charts from public `diff/` folders (keeping quantitative metrics documented in `diff/INDEX.md`).
   - Rebuild `catalog.json` (`python3 -B scripts/build_catalog.py --root . --out catalog.json` — verify `0` orphan `diffPacks`) so every model and diff plate displays live at **`https://glintair.github.io/3d-models/?model=<category>/<slug>`** and **`https://glintair.github.io/3d-models/?model=<category>/<slug>&view=diff`**.
4. **Report Honestly & Print Clickable Diff-Photo URLs (Mandatory):** Cite iteration count, `ΔE00` summary, registration error, triangle/texture budgets, verifier verdict, any remaining known gap, **and ALWAYS print clickable `file://` URLs (or repository-relative paths) to the organized diff photo files in `<category>/<slug>/diff/` directly in the final delivery summary**:
   ```markdown
   ### Visual Diff & Verification Photos
   - **Organized Diff Pack (`<category>/<slug>/diff/`):** [manifest.json](file:///abs/path/to/3d-models/aircraft/<slug>/diff/manifest.json) | [INDEX.md](file:///abs/path/to/3d-models/aircraft/<slug>/diff/INDEX.md) | [ATTRIBUTION.md](file:///abs/path/to/3d-models/aircraft/<slug>/diff/ATTRIBUTION.md)
   - **Live Web Diff Gallery:** `https://glintair.github.io/3d-models/?model=aircraft/<slug>&view=diff`
   - **Exterior 4-Up Diff (`exterior/`):** [side_port_4up.jpg](file:///abs/path/to/3d-models/aircraft/<slug>/diff/exterior/side_port_4up.jpg)
   - **X-Ray Multi-Layer Overlay (`xray/`):** [xray_side_port_multilayer_4up.jpg](file:///abs/path/to/3d-models/aircraft/<slug>/diff/xray/xray_side_port_multilayer_4up.jpg)
   - **Interior & Cabin Photomatch (`interior/`):** [cabin_business_4up.jpg](file:///abs/path/to/3d-models/aircraft/<slug>/diff/interior/cabin_business_4up.jpg)
   - **1:1 Airline Seat Layout (`seatmap/`):** [seatmap_3d_blueprint.jpg](file:///abs/path/to/3d-models/aircraft/<slug>/diff/seatmap/seatmap_3d_blueprint.jpg)
   ```

---

## Unified Multi-Layer Peelable 3D Model Specification

Author aircraft, vehicle, and spacecraft assets as a **single Unified Multi-Layer Peelable Khronos glTF 2.0 `.glb`** (machine-readable schema: [`templates/unified_multilayer_spec.json`](../../templates/unified_multilayer_spec.json)) so ONE portable `.glb` powers Exterior inspection, Peel Layer 1 Interior Cutaway, Peel Layer 2 Structural Skeleton, 1:1 Window View, Garage/Hangar Floor grounding, and Watertight 3D Print export without duplicating geometry.

### 1. Grounding & Scale (`y = 0` Garage / Hangar Floor Ready)
- **Coordinate System:** Right-handed **Y-up**, **`1 unit = 1 real-world meter`**, glTF standard `flipY = false` UVs.
- **Floor Grounding (`y = 0.000 ± 0.005 m`):** Place the lowest tire, wheel, skid, or structural base contact vertex strictly at **`y = 0.000 ± 0.005 m`** so every model sits firmly on a flat concrete garage, hangar, or apron floor with zero floating gap or sinking.

### 2. Canonical 3-Layer Peelable glTF 2.0 Node Hierarchy
```text
Model_Root
├── Layer0_Exterior                # Required (minimum accepted PR!): outer photo-matched shell
│   ├── Exterior_LowerHull         # Lower fuselage barrel, belly fairing, keel, solid beltline rim
│   ├── Exterior_UpperCrown        # Upper roof split cleanly along the cabin window beltline with
│   │                              # solid cutaway rim wall thickness (>= 0.03 m) so Layer 1 peels/lifts
│   │                              # the roof cleanly without clipping wings, engines, tail, or gear
│   ├── Exterior_Wings             # Wings, winglets/sharklets, flap canoes, closed trailing edges
│   ├── Exterior_Tail              # Vertical & horizontal stabilizers, dorsal fillet, blunt APU cone
│   ├── Exterior_Engines           # Nacelles, pylons, beveled cowls, barrels + spinning Fan_* rotors
│   ├── Exterior_Gear              # Landing gear & beveled doors (cleanly hideable for cruise Window View & gear-up 3D print)
│   └── Exterior_Glass             # Cockpit windshields & cabin window glazing (cleanly hideable for 3D print/peel)
├── Layer1_Interior                # Optional: nested strictly 1:1 inside Layer0_Exterior hull (0 protruding vertices!)
│   ├── Interior_Cockpit           # 360° watertight flight deck + 0..1 planar UV screen slots:
│   │                              # slot_pfd, slot_nd, slot_eicas, slot_mcdu
│   └── Interior_Cabin             # 1:1 cabin rows, aisles, galleys, double-deck floors where applicable,
│                                  # clean stripe-free window shades, slot_ife seatback media slot
├── Layer2_Skeleton                # Optional: nested strictly 1:1 inside Layer0_Exterior hull & airfoils (0 protruding vertices!)
│   ├── Skeleton_Structure         # Circumferential frames, stringers, pressure bulkheads, keel beam
│   ├── Skeleton_WingSpars_Fuel    # Front/rear wing spars, ribs, center wing box, integral fuel tanks
│   ├── Skeleton_Propulsion        # Internal engine cores/compressors/turbines concentric inside nacelles
│   ├── Skeleton_Gear_Hydraulics   # Wheel wells, trunnions, retract actuators, hydraulic lines
│   └── Skeleton_Avionics_APU      # Forward avionics bay racks, radar bulkhead, tailcone APU assembly
└── Window_Anchors                 # Optional: glTF empty transform nodes (local -Z = forward look vector)
    ├── Anchor_Seat_A              # Port window seat eye position + outward/wingward look vector
    ├── Anchor_Seat_F              # Starboard window seat eye position + outward/wingward look vector
    ├── Anchor_Cockpit_Captain     # Captain left-seat eye position + forward look vector
    └── Anchor_Cockpit_FO          # First officer right-seat eye position + forward look vector
```

### 3. Step-by-Step Contributor Workflow (Blender & Procedural)
1. **Build `Layer0_Exterior` First (Minimum Accepted PR):** Model photo-matched meter-scale geometry, parent sub-meshes under `Layer0_Exterior`, ground lowest contact vertices to `y = 0.000 ± 0.005 m`, and lock silhouette/details to real photographs via 50/50 blend and magenta-edge overlays.
2. **Add Peelable Roof + `Layer1_Interior` (Optional):** Split the fuselage along the cabin window beltline into `Exterior_LowerHull` and `Exterior_UpperCrown` with closed cutaway rim walls (`>= 0.03 m`), then build 360° watertight `Interior_Cockpit` (`slot_pfd`, `slot_nd`, `slot_eicas`, `slot_mcdu`) and `Interior_Cabin` (stripe-free window shades + `slot_ife`) strictly inside the hull envelope (`0` protruding vertices).
3. **Add `Layer2_Skeleton` (Optional):** Author internal frames/bulkheads, wing spars/fuel tanks, engine cores, gear hydraulics, and avionics/APU strictly inside `Layer0_Exterior` hull and airfoil volumes (`0` protruding vertices).
4. **Add `Window_Anchors` (Optional):** Place empty glTF transform nodes `Anchor_Seat_A`, `Anchor_Seat_F`, `Anchor_Cockpit_Captain`, and `Anchor_Cockpit_FO` with local `-Z` aimed along each natural sightline so Window View reuses the exact same 1:1 exterior wings, engines, and interior cabin frame.
5. **Run Pre-PR Validation:**
   ```bash
   python3 -B templates/validate_unified_glb.py path/to/model.glb
   ```
   Confirm: detected layers (`Layer0_Exterior` minimum, plus any added layers), `y = 0.000 ± 0.005 m` grounding, `0` protruding vertices in `Layer1_Interior` & `Layer2_Skeleton`, valid `Window_Anchors` & `0..1` screen UVs, clean PBR/texture budgets, clear Seat A/F Window View sightlines, and watertight `.stl`/`.3mf` print export (`openEdges == 0`, `nonManifoldEdges == 0`).
