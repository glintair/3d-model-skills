# Changelog

All notable changes to `glintair/3d-model-skills` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.5.0] - 2026-12-04

### Added
- **Organized 5-Subfolder Diff Pack Schema & `manifest.json` (`templates/publish_diff.py`):**
  - Standardizes every model's verification pack under `3d-models/<category>/<slug>/diff/` into `exterior/`, `xray/`, `interior/`, `seatmap/`, and `renders/` alongside machine-readable `manifest.json` (`schemaVersion: 1`), repo-relative `INDEX.md`, and `ATTRIBUTION.md`, automatically displayed per model in the live **Photomatch Diffs** gallery at `https://glintair.github.io/3d-models`.
- **Multi-Layer X-Ray Diff Overlay Tool (`templates/xray_multilayer_overlay.py`, `skills/xray-model-alignment/SKILL.md`):**
  - Composites color-coded camera-matched internal layer passes (`Cyan = L0 Exterior`, `Amber = L1 Structure`, `Magenta = L2 Systems/Propulsion/Gear`, `Emerald = L3 Interior/Seats`) directly onto real photographs (`*_multilayer_over_photo.jpg`, `*_multilayer_4up.jpg`, per-layer plates) with `--strict` zero-protrusion containment verification.
- **Interior Decoration Photomatch & Exact Airline Seat-Selection Layout 1:1 Verification (`templates/seatmap_overlay.py`, `skills/interior-360-cockpit/SKILL.md`, `skills/3d-model-photomatch/SKILL.md`):**
  - Makes real-photo passenger cabin decoration matching (e.g., United `UA857` B77W Polaris 1-2-1 / Premium Plus 2-4-2 / Economy 3-4-3, `ΔE00 <= 5.0`) and 1:1 airline seat-selection chart parity (`seatmap_spec.json`, `Seat_<row><letter>` GLB node audit, `seatmap_3d_blueprint.jpg`, and orthographic 4-up/50-50/magenta-edge seatmap overlays) mandatory in the aircraft 3D model build flow.
  - Bumps `templates/unified_multilayer_spec.json` to `v1.2.0` (`diffPackSchema`, `xrayMultilayerOverlay`, `interiorAndSeatMap`) and adds `--seatmap-spec` parity checking to `templates/validate_unified_glb.py`.

## [1.4.0] - 2026-12-04

### Added
- **Moving-Parts Identification, Rigging & Pivot Verification (`skills/3d-model-photomatch/SKILL.md`, `templates/inspect_moving_parts.py`):**
  - Requires an explicit `## Moving Parts & Articulation` table in `BLUEPRINT.md` before modeling (helicopter main & tail/Fenestron rotors, LTA Pathfinder 1's 12 propulsors, Zeppelin NT's 4 propulsors, jet turbofans, propellers, landing gear, control surfaces, wipers/shades, lights).
  - Adds zero-dependency `templates/inspect_moving_parts.py` identifying every moving part via `node.extras.glintMotion` or canonical rig names with anti-double-spin ancestor suppression, world shaft-axis/tilt/cant classification, and radial pivot-eccentricity wobble checks (`<= 0.25`).
  - Bumps `templates/unified_multilayer_spec.json` to `v1.1.0` with the `"movingParts"` schema and integrates `moving_parts` checks into `templates/validate_unified_glb.py`.

## [1.3.0] - 2026-12-04

### Added
- **Mandatory `diff/` Subfolder Organization in `glintair/3d-models`:** Updated `skills/3d-model-photomatch/SKILL.md` and `skills/airport-3d-photomatch/SKILL.md` to require publishing every independent-QA `[PASS]` model's license-clean verification diff pack (`INDEX.md`, `ATTRIBUTION.md`, `hero_clean.jpg`, contact sheets, and `*_4up.jpg` / `*_blend50.jpg` / `*_edges_over_photo.jpg`, each `<= 1400 px` and `<= 250 KB`) into `<category>/<slug>/diff/` of the 3D-models repository with a strict public license gate.
- **Standalone Diff-Pack Publisher (`templates/publish_diff.py`):** Pure Python + Pillow script that enforces the CC/PD/GFDL public license gate from `SOURCES.md`, excludes copyrighted/All-Rights-Reserved press photos & mixed sheets, caps JPEG size (`<= 1400 px`, `<= 250 KB`), sanitizes local filesystem paths in `INDEX.md`, and generates `ATTRIBUTION.md`.

## [1.2.0] - 2026-12-03

### Added
- **Mandatory Final Summary Diff-Photo URLs** across `3d-model-photomatch`, `airport-3d-photomatch`, `xray-model-alignment`, `interior-360-cockpit`, and `blender-pipeline`: agents must now generate visual diff sheets (`pixelgrid`/`egrid`, `4up`, `blend50`, `edges_over_photo`, 12-panel pack / 360° / X-Ray / orthophoto sheets) and print clickable `file://` URLs to those diff photos directly in their final summary.
- **Machine-Readable `file_urls` Output in Templates:** `templates/overlay_compare.py`, `templates/build_review_pack.py`, and `templates/barrel_register.py` now emit resolved `file://` URIs for generated diff photos.
- **Visual Walkthrough Demo Gallery in `README.md` (`docs/images/` + `docs/images/ATTRIBUTION.md`):** Added 7 compact demo pictures illustrating pixel grids, A350/A380 4-up magenta-edge & 50/50 blend diffs, B738 50/50 X-Ray alignment, Unified 3-Layer peelable `.glb`, 6-direction 360° watertight cockpit audit, and the interactive browser console.

### Changed
- Unified all live 3D model preview links in `README.md` to `https://glintair.github.io/3d-models/`.

## [1.1.0] - 2026-12-03

### Added
- **Unified Multi-Layer Peelable 3D Model Specification** across `skills/3d-model-photomatch/SKILL.md`, `skills/blender-pipeline/SKILL.md`, `skills/interior-360-cockpit/SKILL.md`, `skills/xray-model-alignment/SKILL.md`, `skills/3d-print-export/SKILL.md`, and `skills/airport-3d-photomatch/SKILL.md`:
  - `y = 0.000 ± 0.005 m` right-handed Y-up meter grounding for concrete garage/hangar/apron floors.
  - Canonical 3-layer peelable glTF 2.0 node hierarchy (`Layer0_Exterior` with beltline-split `Exterior_LowerHull` & `Exterior_UpperCrown`, `Layer1_Interior` with `Interior_Cockpit` + `slot_pfd`/`slot_nd`/`slot_eicas`/`slot_mcdu` and `Interior_Cabin` + `slot_ife`, `Layer2_Skeleton` with 5 canonical engineering subsystems, and `Window_Anchors` with `Anchor_Seat_A`/`Anchor_Seat_F`/`Anchor_Cockpit_Captain`/`Anchor_Cockpit_FO`).
  - Step-by-step Blender & procedural contributor workflow (Layer 0 minimum PR → optional Layer 1 + Layer 2 + Window_Anchors → grounding, sightline & watertight 3D print checks).
- **New Skill — `skills/blender-pipeline/SKILL.md`**: Engine-agnostic headless Blender (`bpy`) and `blender-mcp` workflow for Unified Multi-Layer `.glb` creation, ORM/normal baking, and split-STL repair.
- **Machine-Readable Schema & Zero-Dependency Validator (`templates/`):**
  - `templates/unified_multilayer_spec.json`: Canonical node names, anchor conventions, grounding tolerances, PBR/UV budgets, and 3D-print tolerances.
  - `templates/validate_unified_glb.py`: Pure Python 3 stdlib `.glb` validator with legacy single-layer compatibility, exact axial cross-section 0-protrusion checks, anchor sightline checks, embedded PNG/JPEG/WebP resolution checks, metadata path-leak detection, and built-in `--selftest`.

## [1.0.0] - 2026-12-02

### Added
- **Six modular, repo-agnostic 3D agent skills** compatible with Claude Code, Cursor, Codex, and any `.agents/skills`-compatible coding agent:
  - `skills/3d-model-photomatch` (`SKILL.md` + `REFERENCE.md`): 5-stage real-photo-first 3D modeling workflow, barrel-axis 50/50 blend & magenta edge zero-ghosting audit, solid structural thickness checklist, independent read-only verification protocol, blind recognition check, and strict preview image budget (`<= 1400 px`, `< 250 KB`).
  - `skills/pbr-lookdev-calibration` (`SKILL.md`): Khronos `NeutralToneMapping` vs `AgXToneMapping` calibration math, glTF ORM `roughnessMap` multiplication trap fix, outdoor sky PMREM ground neutrality, anti-plastic material recipes, and Sharma (2005) CIEDE2000 `ΔE00 <= 5.0` color probe gates.
  - `skills/xray-model-alignment` (`SKILL.md`): Canonical body-frame extraction, 64-station fuselage & airfoil triangle contour slicing, automatic multi-engine clustering & real mesh subtree reuse, 0-protruding-vertex validation, X-Ray-over-photo sheet matching, and zero-leak teardown verification.
  - `skills/interior-360-cockpit` (`SKILL.md`): Mandatory 6-direction 360° watertight enclosure sweep, sub-millimeter safe crease-angle normal smoothing, solid thickness & shadow-free window shades, tactile photo-complex hardware density, and interactive `CanvasTexture`/`VideoTexture` live screen slot design.
  - `skills/airport-3d-photomatch` (`SKILL.md`): Exact WGS-84-to-ENU geodetic registration (`±5 m`), mandatory build → screenshot → 50/50 orthophoto & real-photo compare loop, solid jetbridge/tower/canopy structural thickness, AAA concrete/glass PBR materials, and Day/Golden-Hour/Night/Weather lighting discipline.
  - `skills/3d-print-export` (`SKILL.md`): Watertight manifold `.glb` → `.stl`/`.3mf` export workflow for FDM & SLA 3D printing (Boolean/voxel union, scale-aware `>= 1.0 mm` minimum trailing-edge/strut thickening, gear-up display stand sockets, and multi-color `.3mf` / decal export from declarative paint kits).
- **Five standalone, Pillow-only Python verification templates (`templates/`):**
  - `templates/make_preview.py`: Context-budget JPEG downscaler (`<= 1400 px`, `< 250 KB`).
  - `templates/barrel_register.py`: Pixel-picking grid, barrel-crown inverse-affine E-space registration, and numerical self-test (`<= 1.5 px`).
  - `templates/overlay_compare.py`: 50/50 photo-to-render blend, posterized magenta edge overlay, and 2×2 diagnostic sheet generator.
  - `templates/ciede2000_probes.py`: Exact Sharma (2005) CIEDE2000 color probe evaluator with startup Table-1 verification and CI threshold gating.
  - `templates/build_review_pack.py`: 12-panel compact review pack and markdown index builder for independent visual verification.
- Dual MIT (`LICENSE-MIT`) and Apache-2.0 (`LICENSE-APACHE`) licensing, `README.md`, `CONTRIBUTING.md`, and `.gitignore`.
