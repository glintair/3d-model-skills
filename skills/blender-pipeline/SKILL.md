---
name: blender-pipeline
description: >-
  Reproducible headless Blender (bpy) and interactive blender-mcp workflow for
  authoring Unified Multi-Layer Peelable Khronos glTF 2.0 (.glb) 3D models,
  baking packed ORM/normal PBR textures, repairing split STL meshes, and
  exporting garage-grounded assets ready for real-time WebGPU/WebGL2 LookDev
  and watertight 3D printing.
---

# Blender (`bpy` / `blender-mcp`) → Unified Multi-Layer `.glb` Pipeline Skill

Pair with [`3d-model-photomatch`](../3d-model-photomatch/SKILL.md), [`pbr-lookdev-calibration`](../pbr-lookdev-calibration/SKILL.md), [`interior-360-cockpit`](../interior-360-cockpit/SKILL.md), and [`3d-print-export`](../3d-print-export/SKILL.md) whenever sculptural surfaces, Boolean cutouts, Cycles/Eevee AO & normal baking, or watertight STL repairs exceed pure procedural mesh builders.

---

## 1. Reproducible CLI Scripts vs. Interactive `blender-mcp`

- **Reproducible `bpy` Scripts (Required for Versioned Pipelines):** Author deterministic standalone Python scripts run headlessly (`blender -b --factory-startup --python build_model.py -- <args>`) so any contributor or CI runner can rebuild the exact `.glb` cleanly without unsaved manual GUI state.
- **Interactive `blender-mcp` Prototyping:**
  - Use live code execution to iterate quickly on modifiers (`SUBSURF` with weighted edge creases, `BEVEL`, `SOLIDIFY`, `SHRINKWRAP`), UV seams, and beltline roof splits.
  - Treat Blender viewport previews as rapid clay/proportion sanity checks only — **never** substitute Blender Cycles/Eevee renders for final calibrated real-time WebGPU/WebGL2 (`Neutral 1.00` / `AgX`) 50/50 photomatch verification.
  - Persist final modeling logic back into clean scripts; keep raw multi-hundred-MB `.blend` dumps and copyrighted reference photos out of public Git repositories.

---

## 2. Grounding, Meter Scale & Unified Multi-Layer Peelable Hierarchy

Follow [`templates/unified_multilayer_spec.json`](../../templates/unified_multilayer_spec.json) so a single exported `.glb` seamlessly powers Exterior display, Peel Layer 1 Interior Cutaway, Peel Layer 2 Structural Skeleton, 1:1 Window View, Garage/Hangar Floor grounding, and Watertight 3D Printing:

1. **Exact Meter Scale & `y = 0` Garage / Hangar Floor Grounding:**
   - Author in real-world meters (`scene.unit_settings.system = 'METRIC'`, `scale_length = 1.0`).
   - Because Blender is **Z-up** and glTF 2.0 is right-handed **Y-up** (`export_yup=True`), place the lowest tire, wheel, skid, or base contact vertex at **`Z = 0.000 ± 0.005 m` in Blender** so the exported `.glb` sits strictly at **`y = 0.000 ± 0.005 m`** on a concrete garage/hangar floor with zero floating gap or sinking.
   - Apply rotation and scale (`bpy.ops.object.transform_apply(location=False, rotation=True, scale=True)`), make normals consistently outward (`normals_make_consistent`), and keep clean non-mirrored UV islands (`flipY = false` glTF convention) for text, emblems, and liveries.

2. **Authoring the Canonical 3-Layer Peelable Hierarchy in Blender:**
   - Parent meshes under named **Blender Empty objects** (`bpy.data.objects.new(name, None)`) rather than Collections alone, because the Khronos glTF exporter serializes Empty parent chains as deterministic glTF scene nodes:
   - **`Layer0_Exterior`** *(Minimum accepted PR!)*:
     - `Exterior_LowerHull` & `Exterior_UpperCrown`: split the fuselage cleanly along the cabin window beltline (`bpy.ops.mesh.bisect` or clean loop split) and add solid closed rim walls (`SOLIDIFY` / beveled lip `>= 0.03 m` thick) so Layer 1 peels/lifts the roof cleanly without clipping wings, engines, tail, or gear.
     - `Exterior_Wings`: wings, winglets/sharklets, flap-track canoes, and control surfaces with closed non-zero airfoil trailing edges.
     - `Exterior_Tail`: vertical/horizontal stabilizers, dorsal fillet, rudder/elevators, and blunt beveled APU tailcone (never pinched needle tips).
     - `Exterior_Engines`: nacelles, pylons, beveled intake cowls, acoustic barrels, and spinning `Fan_*` child rotor nodes.
     - `Exterior_Gear`: nose/main/body struts, bogies, tires, and solid beveled gear doors (cleanly hideable for cruise Window View and gear-up 3D printing).
     - `Exterior_Glass`: cockpit windshields and cabin window glazing (cleanly hideable for 3D printing and glare-free peel views).
   - **`Layer1_Interior`** *(Optional; nested strictly 1:1 inside `Layer0_Exterior` fuselage hull — **`0` protruding vertices**)*:
     - `Interior_Cockpit`: 360° watertight flight deck + flat planar `0..1` UV interactive screen quads (`slot_pfd`, `slot_nd`, `slot_eicas`, `slot_mcdu`).
     - `Interior_Cabin`: 1:1 cabin rows, aisles, galleys, double-deck upper/lower floors where applicable, smooth shadow-free curved pull-down window shades, and `slot_ife` seatback media screen quad.
   - **`Layer2_Skeleton`** *(Optional; nested strictly 1:1 inside `Layer0_Exterior` hull & airfoil volumes — **`0` protruding vertices**)*:
     - `Skeleton_Structure` (frames, stringers, pressure bulkheads, keel beam)
     - `Skeleton_WingSpars_Fuel` (front/rear wing spars, ribs, center wing box, integral fuel tanks)
     - `Skeleton_Propulsion` (internal multi-stage engine cores aligned concentrically inside `Exterior_Engines` nacelles)
     - `Skeleton_Gear_Hydraulics` (wheel wells, trunnions, retract actuators, hydraulic lines)
     - `Skeleton_Avionics_APU` (avionics bay racks, radar bulkhead, tailcone APU assembly)
   - **`Window_Anchors`** *(Optional; Blender Empty nodes powering 1:1 unified Window View & Cockpit POV)*:
     - `Anchor_Seat_A` (port window eye + outward/wingward sightline)
     - `Anchor_Seat_F` (starboard window eye + outward/wingward sightline)
     - `Anchor_Cockpit_Captain` (captain left-seat eye + forward sightline)
     - `Anchor_Cockpit_FO` (first officer right-seat eye + forward sightline)
     - Orient each Empty so its exported glTF local **`-Z` axis** points along the desired camera viewing direction (standard glTF 2.0 camera convention).

---

## 3. Packed `ORM` Baking, Split-STL Repair & Khronos glTF 2.0 Export

1. **Cycles / Eevee Baking into Packed glTF `ORM`:**
   - Pack **Ambient Occlusion (`R`)**, calibrated **Roughness (`G`)**, and **Metalness (`B`)** into one shared `ORM` image (`<= 2048 px`) paired with an OpenGL `+Y` tangent-space `normalMap`.
   - Always keep scalar `roughnessFactor = 1.0` and `metallicFactor = 1.0` on materials with an ORM texture bound (preventing the `roughnessFactor × roughnessMap` mirror-finish multiplication trap).
   - Keep `maxTextureDim <= 2048 px` and every primitive `< 65,535` vertices for Uint16 mobile/WebGL safety.
2. **Split-STL Watertight Repair (Public-Domain CAD / Print Archives):**
   - Align split halves on mating cut planes, weld seam vertices cleanly (`remove_doubles` / cyclic zipper stitching), repair flipped normals and non-manifold edges, and simplify with shape-preserving quadric decimation before UV unwrapping and baking.
3. **Standard Khronos glTF 2.0 Export Settings:**
   ```python
   bpy.ops.export_scene.gltf(
       filepath=str(out_glb),
       export_format="GLB",
       export_yup=True,
       export_texcoords=True,
       export_normals=True,
       export_tangents=True,
       export_materials="EXPORT",
       export_apply=True,
   )
   ```
   Preserve canonical node and material names (`Layer0_Exterior`, `Layer1_Interior`, `Layer2_Skeleton`, `Window_Anchors`, `Mat_Fuselage_Paint`, `Mat_Tail_Paint`, `Mat_Nacelle_Paint`, `Mat_Winglet_Paint`, `Fan_*`, `slot_*`).

---

## 4. Step-by-Step Contributor Workflow & Verification Gates

1. **Stage A — Minimum Accepted PR (`Layer0_Exterior`):** Build photo-matched exterior geometry grounded at `y = 0.000 ± 0.005 m` with solid structural thickness and zero paper-thin walls.
2. **Stage B — Optional Interior, Skeleton & Window Anchors:** Add clean beltline roof split (`Exterior_LowerHull` / `Exterior_UpperCrown`), 360° watertight `Layer1_Interior`, 1:1 `Layer2_Skeleton`, and `Window_Anchors` inside the same `.glb`.
3. **Stage C — Automated Structural & Grounding Validation:**
   ```bash
   python3 -B templates/validate_unified_glb.py path/to/model.glb
   ```
   Require `PASS` with `y = 0.000 ± 0.005 m` grounding, **`0` protruding vertices** in `Layer1_Interior` & `Layer2_Skeleton`, valid anchor positions/sightlines, clean `0..1` screen slot UVs, and zero local path leaks in glTF metadata.
4. **Stage D — Visual, Peel, Window View & Watertight 3D Print Checks:**
   - Inspect all 3 peel layers (`Exterior` → `Interior` → `Skeleton`), concrete garage/hangar floor grounding, and Seat A/F Window View sightlines in a calibrated WebGL2/WebGPU viewer (downscaling review plates via `templates/make_preview.py <= 1400 px < 250 KB`).
   - Verify watertight `.stl`/`.3mf` printability (`openEdges == 0`, `nonManifoldEdges == 0`, `>= 1.0 mm` minimum wall/trailing-edge thickness at target print scale).
   - **Mandatory Final Summary — Print Diff-Photo URLs:** Always print clickable `file://` URLs (or workspace-relative paths) to the generated WebGL2/WebGPU diff and comparison sheets (`*_4up.jpg`, `*_blend50.jpg`, `*_edges_over_photo.jpg`, or `compare_*.jpg`) directly in the final delivery summary.
5. **License Hygiene:** Use only self-authored meshes or verified open/public-domain sources (`CC0`, `CC BY 4.0` with attribution, U.S. Gov Public Domain); strip unauthorized trademarks or protected agency/airline logos before publishing.
