---
name: interior-360-cockpit
description: >-
  Build and verify 360-degree watertight, photo-complex 3D interiors, flight
  decks, vehicle cabins, and architectural rooms with tactile non-plastic PBR
  materials, solid structural thickness, shadow-free window shades, and live
  interactive CanvasTexture/VideoTexture screens. Enforces a mandatory 6-angle
  watertight enclosure audit, sub-millimeter safe crease-angle normal smoothing,
  tight-frustum sunbeam shadows, and multi-frame interactive playback proof.
---

# 360° Watertight Interiors, Cockpits & Interactive Screens Skill

Interiors fail in three classic ways: (1) looking complete from one hero camera while exposing sky holes when panning left, right, up, down, or behind; (2) reading like flat virtual plastic with raw box/cylinder controls; and (3) shipping dead static painted textures on displays that should be live and interactive.

---

## 1. Mandatory 6-Direction 360° Watertight Enclosure Audit

Before approving ANY cockpit, cabin, or interior room, render and inspect **ALL 6 camera directions** from the exact occupant eye-point (`fov 55°–68°`, downscaled via `templates/make_preview.py <= 1400 px < 250 KB`, strictly 1 image per read call):

| Direction | Camera Aim | Mandatory Sealing & Detail Checks |
|---|---|---|
| **1. Forward** | `0° yaw, -6° pitch` | Thick solid windscreen pillars & glare brow, recessed beveled main instrument panel, crisp silkscreened legends, recessed OLED display glass, center-post hardware (e.g., standby magnetic compass). |
| **2. Left 90°** | `+90° yaw` | Side window structural frame + crank/latch, sun visor, side console cabinet (tiller, oxygen box, map case), sealed sidewall-to-floor and sidewall-to-ceiling joints. |
| **3. Right 90°** | `-90° yaw` | Opposite station console, corner windscreen pillar seam, continuous wrap-around glareshield cowling. |
| **4. Straight Up** | `+70°..+85° pitch` | Complete overhead panel matrix, eyebrow window surrounds, closed ceiling dome/vault — **ZERO sky gaps around overhead edges**. |
| **5. Straight Down** | `-60°..-75° pitch` | Under-panel shroud, pedal wells, rudder/brake linkages, pedestal base, sealed textured floor deck/carpet — **ZERO ground or sky holes under pedals**. |
| **6. 180° Aft** | `180° yaw` | Complete rear bulkhead wall, dense circuit-breaker panels (e.g., P6/P18 collared rows & bus labels), jumpseat/door/cabin divider — **ZERO open void behind the seats**. |

**Rule:** Never hide holes by clamping camera orbit angles. Seal the 3D shell completely in geometry.

---

## 2. Sub-Millimeter Safe Normal Smoothing & Zero-Primitive Hardware

1. **NEVER Use Fixed-Centimeter Normal Welders:** Standard helpers like Three.js `BufferGeometryUtils.toCreasedNormals()` hardcode a `1e2 = 1 cm` spatial hash that silently collapses millimeter-scale bezels, Korry switch caps, knurled knobs, and toggle guards into mangled facets.
   - Always compute crease-angle normals with a **bounding-diagonal relative tolerance** (`tol = clamp(diag * 1e-5, 1e-7, 1e-5)`), preserving `0.5 mm` micro-bevels cleanly.
2. **Zero Raw Primitives on Hero Controls:** Reject unshaped `BoxGeometry` / `CylinderGeometry` / `CapsuleGeometry` switches, levers, or seats. Author reusable parametric hardware kits:
   - Multi-tier fluted/scalloped CNC rotary knobs with concentric skirts & pointer bars.
   - Beveled illuminated pushbuttons (Korry switches), guarded toggle switch cages, switch guard rails, sculpted throttle/gear/flap levers, contoured seats with headrests & armrests, and realistic floor stanchions.
3. **Photo-Level Complexity:** Match the visual density of real cockpit/cabin photographs — dense circuit breakers, full radio/transponder/audio/fire pedestal, side window cranks, sun visors, coiled mic cords, laminated checklists, seatback tray latches, safety cards, dado grilles, and overhead luggage bin seams.

---

## 3. Anti-Plastic PBR Materials & Clean Shadow-Free Window Shades

- **Tactile Non-Plastic Surfaces:**
  - **Powder-coated panels:** Micro-stipple normal + roughness breakup (`roughness 0.52–0.66`, subtle `metalness 0.08–0.18`; anodized bezel frames `metalness 0.12–0.25`).
  - **Machined metal controls & fasteners:** Brushed aluminum (`metalness 0.85–0.95, roughness 0.22–0.32`).
  - **Glareshields, yokes & grips:** Matte pebbled leather (`roughness 0.72–0.78`) and worn rubber (`roughness 0.68–0.74`).
  - **Upholstery & crew sheepskin:** Matte woven fabric / tailored leather (`roughness 0.80–0.90`, `KHR_materials_sheen`, subtle stitched seam normals, floor contact AO).
  - **OLED Display Glass:** Deep smoked anti-reflective glass (`#05080E`, `roughness 0.08–0.14`, `clearcoat 1.0`, `ior 1.52`, `transparent: true`, `depthWrite: false`) — **NEVER** use multi-pass `transmission > 0` on cockpit displays.
- **Clean Shadow-Free Window Shades (Common Regression Trap!):**
  - Build pull-down window blinds as smooth, gently curved solid matte ivory thermoformed shells with a crisp recessed finger-pull notch.
  - Eliminate shadow acne, self-shadow banding, overlapping geometry z-fighting, and double-shadow stripes cast **onto** the shade itself (`castShadow`/`receiveShadow` tuned + clean bias + non-overlapping depth clearance inside the window reveal).
  - For widebodies with electrochromic windows (e.g., B787 Dreamliner), omit pull-down blinds entirely and model tall shade-free dimmable oval reveals with an illuminated dimmer button below.

---

## 4. Tight-Frustum Directional Sunbeam Shadows & Dynamic Mood Lighting

- **Tight-Frustum Cockpit Shadows:** Configure the directional sun shadow camera tightly around the flight deck (`±2.5–3.0 m` ortho bounds, `2048×2048` soft shadow map, calibrated depth bias) so sunlight casts realistic crisp diagonal shadows of windscreen mullions and glareshield brows across the instrument panel, displays, and pedestal.
- **Time-of-Day & Weather Response:** Verify Day, Golden Hour (warm low grazing sunbeams + underside bounce), Dusk, and Night (glowing backlit silkscreen legends, subtle floodlight wash, warm cabin cove LEDs, crisp emissive displays without clipping).

---

## 5. Live Interactive `CanvasTexture` / `VideoTexture` Screen Slots

Turn cockpit avionics and cabin entertainment screens into genuinely live, interactive surfaces:
1. **Canonical Planar UV Quads:** Export every display as an un-distorted flat `0..1` UV quad (`flipY = false` glTF convention, named canonically per [`templates/unified_multilayer_spec.json`](../../templates/unified_multilayer_spec.json): `slot_pfd`, `slot_nd`, `slot_eicas`, `slot_mcdu` inside `Layer1_Interior/Interior_Cockpit`, and `slot_ife` inside `Layer1_Interior/Interior_Cabin`) seated cleanly behind its beveled glass bezel. Place `Window_Anchors` (`Anchor_Seat_A`, `Anchor_Seat_F`, `Anchor_Cockpit_Captain`, `Anchor_Cockpit_FO`) inside the same `.glb` and validate with `templates/validate_unified_glb.py`.
2. **Raycast Pointer Picking & Hover Feedback:** Wire pointer click/hover raycasting against interactive screen quads, panel controls, and window shades, emitting structured `{ slot, uv: [u, v], action }` callbacks to the host application.
3. **Live Telemetry + Embedded Animated Media Player:**
   - **Flight/Vehicle Displays:** Drive real-time pitch/roll attitude, speed/altitude tapes, moving map range/modes, engine telemetry, and local/UTC clocks into dedicated `CanvasTexture` slots.
   - **Cabin Media Screen:** Support native `VideoTexture` playback when an external `<video>` stream is supplied, paired with a zero-error **60 fps procedural `CanvasTexture` animation fallback** (e.g., interactive live flight map, animated orbital Earth timelapse, live nose/wing camera horizon, world clock) with clickable Play/Pause, Next/Prev Channel, and timeline scrubber directly on the 3D screen UV.
4. **Mandatory Multi-Frame Animation Proof:** Verify interactive screens with at least **3 time-stepped screenshots (`t = 0s, 2s, 4s`)** across multiple channels showing real moving imagery, active HUD controls, and `0` runtime/console errors.

---

## 6. Passenger Cabin Decoration Photomatch & Exact Airline Seat-Selection Map 1:1 Lock

Aircraft passenger cabins MUST follow the exact same real-photo-matched & diff-overlay verification discipline as aircraft exteriors:
1. **Interior Decoration Photomatch (`diff/interior/`):**
   - Collect real passenger cabin photographs covering every cabin class on the target aircraft + airline configuration (e.g., United `UA857` Boeing 777-300ER — Polaris 1-2-1 staggered suites with slate/navy shell, veined marble side table, brass sconce lamp, striped upholstery; Premium Plus 2-4-2 purple recliners; Economy 3-4-3 slimline seats, Sky Interior curved overhead bins, galleys, bulkheads, and mood lighting).
   - Match seat shell contours, privacy dividers, armrests, headrests, IFE bezels, overhead bins, bulkhead monuments, carpet runners, and cabin color palettes **line-by-line and color-by-color (`CIEDE2000 ΔE00 <= 5.0`)** via matched-angle `cabin_*_4up.jpg` / `*_blend50.jpg` / `*_edges_over_photo.jpg` overlays.
2. **Exact Airline Seat-Selection Layout 1:1 Parity (`templates/seatmap_overlay.py` -> `diff/seatmap/`):**
   - Author `seatmap_spec.json` directly from the airline's seat-selection map: exact `totalSeats`, every cabin class (`layout`, `seatLetters`, `seatType`, `staggerPattern`, exact non-contiguous `rowNumbers`, `missingSeats`/tapered aft rows), `wingOverlapRows`, exit doors, galleys, lavatories, and `decorPalette`.
   - Name individual 3D seat nodes canonically (`Seat_<row><letter>`, e.g. `Seat_1A`, `Seat_9D`, `Seat_30K`) and/or embed `Interior_Cabin.extras.glintSeatMap` so 3D rows, aisles, odd/even staggered pod orientations, exit rows, and monuments match the airline's seat chart 1:1.
   - Verify with `python3 templates/seatmap_overlay.py --spec seatmap_spec.json --glb <model.glb> --seatmap-image <airline_seatmap.png> --topdown-render <cabin_topdown.png> --blueprint --out-dir <out> --strict` and publish via `templates/publish_diff.py --interior-dir ... --seatmap-dir ... --seatmap-spec ...` (publishing freely licensed composites plus GlintAir's original `seatmap_3d_blueprint.jpg` and `seatmap_spec.json`).

---

## 7. Geometry & Mobile Performance Budgets

- **Uint16 Primitive Safety:** Keep every individual mesh primitive strictly **`< 65,535` vertices** when supporting mobile/WebGL2 Uint16 index buffers.
- **Triangle & Texture Hygiene:** Keep full cockpit+cabin interiors `<= 75k–85k` triangles, `maxTextureDim <= 2048 px`, and explicitly dispose procedural textures/geometries on view unmount.
- **Independent Verification & Final Summary Diff Links:** Submit the 6-direction 360° watertight sweep, matched real-photo cabin comparisons, airline seat-map overlays, shade close-ups, and multi-frame media playback plates to an independent read-only verifier until `[PASS]`. Always print clickable `file://` URLs (or workspace-relative paths) to the organized `diff/interior/` and `diff/seatmap/` sheets directly in the final delivery summary.
