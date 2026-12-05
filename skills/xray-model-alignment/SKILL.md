---
name: xray-model-alignment
description: >-
  Build and verify 1:1 geometry-aligned 3D X-Ray / cutaway and exploded
  assembly engines directly from loaded glTF/GLB meshes. Enforces canonical
  body-frame extraction, 64-station hull & airfoil triangle slicing, automatic
  multi-engine clustering, direct reuse of real fan/gear/interior subtrees,
  zero protruding internal vertices, 50/50 X-Ray-over-real-photo sheet
  verification, and 100% zero-leak teardown. Use whenever creating or auditing
  interactive 3D cutaway, ghosted glass, half-slice, or exploded views.
---

# 1:1 Model-Aligned X-Ray & Cutaway Skill

Generic hand-typed bounding-box cutaway templates always poke through curved noses, misalign with engines, miss double-deck humps, and double-render proxy fans over real rotors. **Never hardcode cutaway coordinates.** Always derive internal structures directly from the loaded 3D mesh triangles.

---

## 1. Canonical Body-Frame Extraction (Orientation-Agnostic)

Extract a deterministic right-handed body frame `(port, up, fwd)` directly from the loaded hull/fuselage and vertical stabilizer geometry so `+X`-forward, `+Z`-forward, `-Z`-forward, or scaled assets all align identically:
- Compute initial longitudinal axis via PCA on hull vertices; orient `+fwd` toward the nose and `+up` toward the vertical stabilizer/dorsal crown.
- Refine longitudinal pitch with **Theil–Sen robust median slope** across the mid-body crown (`x ∈ [0.20, 0.70]`) so vertical fins never skew the centerline (`crown` elevation spread `<= 0.008 R`).
- Exclude helper nodes (`anchor`, `turntable`, existing internal cutaway nodes) before bounding/slicing.

---

## 2. 64-Station Hull & Airfoil Triangle Slicing

Slice the **actual loaded mesh triangles** in body space rather than approximating with ellipsoids or cylinders:
- **Fuselage / Hull Slicing:** Slice across **`64` axial stations** (`36` polar contour rays, `28` vertical Y-bins) to extract exact per-station `r(theta)`, `yBot`, `yTop`, and `halfWidthAtY(y)`.
  - Automatically conforms ribs, stringers, pressure bulkheads, cabin floors, ceilings, and underfloor cargo bays to nose radome taper, aft tailcone upsweep, and double-deck humps (e.g., B747/A380 upper decks).
- **Aerodynamic Surface Slicing:** Slice wings (`28` spanwise stations × `9` chord samples), vertical stabilizer (`18` stations), and horizontal stabilizer (`14` stations) to loft front/rear spars, ribs, and integral fuel tanks strictly inside the true cambered, swept, flexing airfoil volume.
- **Safety Inset:** Inset every generated internal structural frame/floor/spar by a small positive skin clearance (`~1.5–3%` local thickness) so no internal vertex ever clips the outer ghosted glass skin.

---

## 3. Automatic Multi-Engine Clustering & Real Subtree Reuse

Never spawn duplicate fake fans, fake landing gear, or overlapping proxy interiors when the loaded `.glb` already contains real articulated geometry:
1. **Multi-Engine Nacelle & Fan Clustering:**
   - Discover every engine nacelle and fan mesh automatically via spatial clustering (`2` engines on twinjets, `4` on quadjets, `0` on gliders/aft-unmounted configurations).
   - Seat precision multi-stage internal cores concentrically inside each real nacelle (`centerOffset < 0.15 m`, target `0.000 m`).
2. **Direct Real Subtree Reuse:**
   - **Spinning Rotors (fans / turbines / propellers):** Move or tag existing rotor nodes directly into the Propulsion X-Ray layer (keep solid PBR, un-glassed, un-clipped, live-spinning).
   - **Landing Gear (2/4/6/16-wheel assemblies):** Reuse loaded landing-gear subtrees directly in the Landing Gear layer (solid PBR, exploding cleanly downward, wheel wells aligned to real trunnions).
   - **Loaded Interiors & Unified Peel Layers:** When a model follows the Unified Multi-Layer Peelable glTF 2.0 hierarchy ([`templates/unified_multilayer_spec.json`](../../templates/unified_multilayer_spec.json)), reuse `Layer0_Exterior` (`Exterior_LowerHull` + peelable `Exterior_UpperCrown`), `Layer1_Interior` (`Interior_Cockpit`, `Interior_Cabin`), and `Layer2_Skeleton` (`Skeleton_Structure`, `Skeleton_WingSpars_Fuel`, `Skeleton_Propulsion`, `Skeleton_Gear_Hydraulics`, `Skeleton_Avionics_APU`) directly — assert that duplicate procedural proxy seats, engine cores, or spars are **NOT** spawned, and validate `0` protruding vertices via `templates/validate_unified_glb.py`!
   - **Upper-Deck & Cockpit Alignment:** Anchor the flight deck directly to the real windshield bounding box so double-deck aircraft automatically place the cockpit inside the upper hump.

---

## 4. Model-Specific Real Engineering Architecture

Never stamp one identical generic interior across different vehicle/aircraft classes. Differentiate internal architecture to match real engineering drawings:
- **Narrowbody Twins:** e.g., B737 single-aisle `3-3` cabin + open circular belly MLG wheel wells vs. A320 wider `3.95 m` fuselage + chamfered **LD3-45 containerized cargo hold** + sidestick flight deck.
- **Composite vs. Metallic Widebodies:** e.g., B787 dark **CFRP carbon-composite barrel frames** + `1-2-1` Business / `3-3-3` Economy vs. B777 `6.20 m` hull + `3-4-3` + **6-wheel triple-axle MLG** bays + flat-blade APU tailcone.
- **Double-Deck Quadjets:** e.g., B747 forward **Nose First-Class cabin** beneath upper-deck Flight Deck + authentic internal **staircase** + `2-2` Upper Deck + `3-4-3` Main Deck + `4×` staggered underwing cores + `4-bogie 16-wheel` wing & body wheel wells.

---

## 5. X-Ray Visual Modes & Fresnel Shader Discipline

Support clean interactive inspection modes without rebuilding geometry on camera orbit or turntable yaw:
- **`glass` (X-Ray Shell):** Fresnel rim-lit translucent shell (`depthWrite: false`, front-side, soft cyan/ice rim glow proportional to `pow(1 - |N·V|, 2.2)`) keeping internal solid PBR layers razor-sharp.
- **`slice` (Half-Cutaway):** Clean longitudinal clipping plane bisecting only the exterior skin while preserving solid interior/reused subtrees.
- **`peel` & Staggered `explode (0..1)`:** Progressive skin fade + radial/vertical layer separation with per-layer visibility bitmask and isolated-layer dim-ghosting.

---

## 6. Mandatory Quantitative & Visual Verification Gates

1. **Zero-Protrusion Vertex Validation:**
   - Transform every vertex of every generated internal mesh back into body coordinates and test strict containment inside the sliced hull/wing/fin envelope.
   - **Hard Gate:** `protrudingVertices === 0` (across tens of thousands of checked vertices), `engineCount === expectedEngines`, `maxEngineCenterOffset < 0.15 m`, and exact real fan/gear/interior reuse counts.
2. **100% Zero-Leak Teardown Snapshot Assertion:**
   - Snapshot every node in the loaded model before enabling X-Ray (`parent`, `visible`, `position`, `quaternion`, `scale`, `material`, `side`, `renderOrder`, `castShadow`).
   - Cycle through `glass`, `slice`, `peel`, `explode`, layer isolation, and turntable yaw, then call `teardown(scene)` and `dispose(scene)`.
   - **Hard Gate:** Every single node matches its pre-X-Ray snapshot to `< 1e-6`, and `0` cutaway helper nodes remain attached.
3. **Color-Coded Multi-Layer X-Ray Diff Overlay Over Real Photos (`templates/xray_multilayer_overlay.py`):**
   - Render dead-90° telephoto (`fov ~6°`) X-Ray passes (`Layer0_Exterior`, `Skeleton_Structure`, `Skeleton_Propulsion`/`Gear`/`Avionics`, `Layer1_Interior`, and/or combined `glass`/`slice` cutaway) at the exact same registered camera as your exterior photomatch review sheets.
   - Run `python3 templates/xray_multilayer_overlay.py --photo <real_photo.jpg> --exterior ... --structure ... --systems ... --interior ... --out-dir <out> --strict` to composite color-coded multi-layer overlays directly onto the real photograph (`Cyan #22D3EE = L0 Exterior`, `Amber #F59E0B = L1 Structure`, `Magenta #EC4899 = L2 Systems/Propulsion/Gear`, `Emerald #10B981 = L3 Interior/Seats`), verifying `protrusionRatio <= 0.002` and pixel-for-pixel alignment of cockpit, doors, cabin windows, engine cores, wing spars, and gear wheel bays.
   - Publish passed plates into `<category>/<slug>/diff/xray/` via `templates/publish_diff.py --xray-dir <out>` so they surface automatically in the **X-Ray Multi-Layer** section on `https://glintair.github.io/3d-models`.
   - Pass independent read-only verification before declaring complete.
   - **Mandatory Final Summary — Print Diff-Photo URLs:** Always print clickable `file://` URLs (or workspace-relative paths) to the generated **Multi-Layer X-Ray Over Photo** (`xray/*_multilayer_4up.jpg`, `xray/*_multilayer_over_photo.jpg`) and **Half-Cutaway** comparison sheets in the final delivery summary.
