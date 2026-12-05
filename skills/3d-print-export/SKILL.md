---
name: 3d-print-export
description: >-
  Convert real-time photomatch glTF/GLB 3D models into watertight, manifold
  .stl and multi-color .3mf files engineered for FDM and SLA/MSLA 3D printing.
  Enforces scale-aware >= 1.0 mm minimum wall, trailing-edge, and strut
  thickness, Boolean/voxel manifold union, SLA hollowing/drain-hole safety,
  gear-up display stand sockets, multi-color .3mf / water-slide decal export
  from declarative paint kits, and automated printability verification.
---

# Photomatch `.glb` → Watertight 3D Print Export (`.stl` / `.3mf`) Skill

Real-time glTF 2.0 models built for WebGPU/WebGL2 contain intersecting sub-meshes, hollow interior shells, thin aerodynamic trailing edges, and delicate landing-gear antennas that shred or fail in FDM and SLA slicers. Follow this deterministic pipeline to turn any photomatch `.glb` into a crisp, museum-grade physical print.

---

## 1. Choose Print Scale & Enforce Scale-Aware `>= 1.0 mm` Minimum Thickness

Convert real-world meter dimensions into target print millimeters first (`scale = L_print_mm / (L_real_m * 1000)` — common aviation/space scales: `1:200`, `1:144`, `1:100`, `1:72`).

**Hard Minimum Physical Dimensions (At Final Printed Scale):**

| Feature | SLA / MSLA Resin (`0.05 mm` layer) | FDM (`0.4 mm` nozzle) | How to Fix Before Union |
|---|---:|---:|---|
| Airfoil trailing edges (wings, fins, H-stab, winglets) | `>= 1.0 mm` | `>= 1.2–1.6 mm` (`3–4` perimeters) | Thicken trailing edge into a crisp flat micro-bevel wedge (`0.8–1.2 mm` height) instead of a knife edge |
| Engine intake cowl lip & nacelle barrel walls | `>= 1.0 mm` | `>= 1.2–1.6 mm` | Offset inner intake duct inward/outward so cowl wall never thins below minimum; fuse spinner + fan hub solidly to inner nacelle core |
| Landing gear struts & axles (if gear-down) | `>= 1.2–1.5 mm` | `>= 1.8–2.4 mm` | Reinforce main/nose oleo struts (`1.3–1.8×` scale diameter) and slightly flatten tire bottoms (`0.3 mm` flat spot) for bed adhesion & stability |
| Thin doors, flap-track canoes, strakes | `>= 1.0 mm` | `>= 1.2 mm` | Ensure closed 3D solid slabs merged directly into parent wing/fuselage |
| Delicate probes, pitot tubes, VHF whip antennas | Omit or thicken `>= 1.0 mm` | Omit or thicken `>= 1.6 mm` | Replace razor-thin antennas with durable thickened dorsal blades or optional post-print wire pins |

---

## 2. Clean Preparation & Watertight Manifold Union

Never export a raw multi-mesh `.glb` straight to `.stl` — overlapping un-unioned shells create internal slicer walls, missing layers, and trapped liquid resin.

1. **Strip Non-Print Runtime Geometry:**
   - Remove transparent glass planes (`Exterior_Glass`), emissive glow billboards, helper/camera anchors (`Window_Anchors`), turntable pads, and internal peel layers (`Layer1_Interior`, `Layer2_Skeleton`) unless explicitly printing an open cutaway.
   - In Unified Multi-Layer Peelable `.glb` assets (`templates/unified_multilayer_spec.json`), hide `Exterior_Gear` for clean gear-up prints and retain `Layer0_Exterior` (`Exterior_LowerHull` + `Exterior_UpperCrown` + `Exterior_Wings` + `Exterior_Tail` + `Exterior_Engines`) as the watertight outer shell; verify grounding (`y = 0.000 ± 0.005 m`) and zero protrusions first via `templates/validate_unified_glb.py`.
   - Seal recessed cockpit/cabin window cutouts flush (or emboss shallow `0.25–0.4 mm` panel recesses so windows read cleanly under paint/primer without creating open holes into the hull).
2. **Choose Manifold Union Strategy:**
   - **Option A — Exact CSG / Manifold Boolean Union (Preferred for Hard-Surface Aerospace & Architecture):**
     - Ensure every individual sub-mesh (fuselage, wings, tail, pylons, nacelles, fairing) is already a closed oriented solid (`normals_make_consistent`, zero open boundary edges).
     - Perform exact Boolean union (e.g., `manifold3d`, Blender `Boolean(solver='EXACT')`, or OpenCascade) so crisp panel creases, wing-body fairings, and sharp dihedral angles remain razor-sharp with minimal triangle bloat.
   - **Option B — High-Resolution Voxel Remesh + Sharp-Preserving Decimate (Complex Assemblies):**
     - When sub-meshes have minor self-intersections or complex sculpted organic forms, run a watertight voxel remesh at print-space resolution **`voxel_size <= 0.12–0.15 mm`** (resin) or **`<= 0.25 mm`** (FDM), followed by quadric edge-collapse decimation (`preserve_boundaries=True`, chordal error `< 0.05 mm`) to keep file size fast for slicers.
3. **Resin (SLA/MSLA) Hollowing & Drain Safety:**
   - For solid hulls thicker than `18–20 mm`, hollow to `2.0–2.5 mm` wall thickness AND add **at least two `2.5–3.5 mm` drain/vent holes** on the hidden ventral belly or inside the display-stand socket to prevent suction cupping and trapped uncured resin.

---

## 3. Gear-Up In-Flight Display Stand & Smart Part Splitting

1. **Gear-Up In-Flight Configuration (Recommended for `1:200` / `1:144` Desktop Models):**
   - Hide/remove landing-gear sub-meshes and open wheel wells; close belly & nose gear doors completely flush with the fuselage contour.
   - Compute the **true 3D center of mass (`CoG`)** of the assembled airframe (slightly forward of wing center box) and Boolean-subtract a **keyed rectangular or oval mounting socket** (`6–10 mm` deep, `0.20–0.30 mm` clearance per wall for resin/FDM fit) perpendicular to the ventral keel.
   - Export a matching **swept display stand** (pitched `+6°..+10°` climb attitude, weighted broad base) with a keyed peg matching the socket.
2. **Smart Support-Minimizing Part Splits (Larger Scales `>= 1:100`):**
   - Split tall wings or long fuselages along natural panel breaks (e.g., wing-root joint or mid-fuselage station) using keyed alignment pins/dovetails (`0.20–0.25 mm` tolerance) so top painted surfaces print cleanly facing upward with minimal support scars.

---

## 4. Multi-Color `.3mf` & Water-Slide Decal Export from Declarative Paint Kits

Leverage existing declarative paint kits / UV liveries directly for physical color finishes:

- **Path A — Native Multi-Color `.3mf` (Bambu AMS / Prusa MMU / PolyJet):**
  - Keep brand palette compact (`<= 4–8` discrete filament/resin colors: e.g., gloss white hull, navy belly/tail, accent red/gold stripe, dark grey/metallic nacelles & Corogard wings).
  - Project sharp vector paint boundaries onto the manifold outer surface (knife-project / boundary-aligned triangle split) and assign per-face material/extruder IDs inside **`.3mf`** (`3D Manufacturing Format`, preserving exact units in millimeters and crisp non-bleeding color seams without blurry low-res vertex painting).
- **Path B — Print-Ready Water-Slide Decal Sheet (Crispest Typography & Logos):**
  - For small scales (`1:200`, `1:144`) where `0.4 mm` nozzles cannot resolve tiny airline titles, flags, registrations, or cockpit frames, export the declarative paint kit's port, starboard, vertical fin, nacelle, and winglet artwork as a **`600 DPI` physical-millimeter PDF/PNG/SVG decal sheet** scaled directly to `L_print_mm` (`scale_px_per_mm = 600 / 25.4`), including:
    - Matching registration ruler (`50 mm` calibration bar) to verify `100%` printer scaling.
    - Separate white-ink underbase mask for light artwork applied over dark painted tails.
    - `1.5 mm` bleed margins and mirror-verified port/starboard orientation.

---

## 5. Mandatory Pre-Flight Printability Audit

Before handing a `.stl` or `.3mf` file to a printer or publishing it, verify EVERY quantitative check:

1. **Topological Manifold Checks (Zero Errors):**
   - `non_manifold_edges == 0`
   - `boundary_edges (open holes) == 0`
   - `inverted_normals == 0`
   - `degenerate_zero_area_tris == 0`
   - `connected_components == expected_part_count` (strictly `1` for unibody prints; exact part count for keyed multi-part kits).
2. **Dimensional & Thickness Check:**
   - Bounding box in millimeters matches target print scale (`L_print_mm ± 0.1 mm`, units explicitly `mm` in `.3mf`).
   - Minimum wall/trailing-edge thickness verified `>= 1.0 mm` (SLA) or `>= 1.2 mm` (FDM).
3. **Visual Slicer / Cross-Section Check:**
   - Render 4 orthogonal views + 1 mid-wing/fuselage cross-section slice (or slicer layer preview), downscale via `templates/make_preview.py` (`<= 1400 px`, `< 250 KB`), and inspect visually (1 image per read call) to confirm zero missing thin features, zero internal floating shells, and crisp silhouette preservation against the photomatch reference.
