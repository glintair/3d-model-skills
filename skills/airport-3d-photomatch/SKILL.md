---
name: airport-3d-photomatch
description: >-
  Reconstruct any 3D airport or large-scale architectural campus to 1:1
  geodetic registration against current aerial satellite orthophotos and 1:1
  architectural silhouette & night-lighting match against real multi-angle
  day/night photographs. Enforces WGS-84-to-ENU measurement, structure-only
  core exports with water/lawn/plants isolated in a separate togglable
  Airport_Landscape_Overlay layer, reality night photo building & streetlight
  illumination, mandatory build -> screenshot -> 50/50 orthophoto & day/night
  photo compare -> adjust loop, solid structural thickness (jetbridges,
  towers, canopies — zero paper-thin walls), AAA non-plastic concrete/glass/metal
  PBR materials, Day/Golden-Hour/Night/Weather lighting discipline, and
  independent visual verification within strict preview image budgets.
---

# 3D Airport & Geodetic Architecture Photomatch Skill

**Core Principle:** The current satellite orthophoto beneath the site and real multi-angle Day & Night architectural photographs are the sole measuring stick — **never hand-estimate coordinates, runway headings, building angles, heights, or night illumination**.

### Structure-Only Core vs. Togglable `Airport_Landscape_Overlay` (Mandatory)
- **Core Airport Scene (Default ON):** Render strictly built airport infrastructure — buildings (terminals, concourses, ATC towers, hangars, parking garages, hotels, skybridges, canopies, jetbridges), runways/taxiways/aprons/markings, street/apron/runway/tower lights & poles, and relevant structures (transit viaducts, terminal access roads, radar domes, fuel farms, windsocks).
- **Water, Lawns & Plants Overlay (Default OFF):** Isolate ALL water polygons/shorelines, mowed lawns/turf/meadows/marshes, and 3D trees/plants/landscaping under a separate togglable **`Airport_Landscape_Overlay`** node (`includeLandscapeOverlay: false` by default in both live 3D viewports and standalone `.glb` exports) so real satellite imagery shows through unobstructed and exported architectural models remain pure built structure.

---

## 1. Geodetic Ground-Truth Acquisition (Zero Guessing)

1. **Single Shared Geodetic Origin `(refLat, refLon, elevationM)`:** Lock every runway, taxiway, apron, building, and live traffic coordinate to one exact WGS-84 reference point so satellite tiles and 3D geometry align pixel-for-pixel.
2. **Authoritative Surveyed Sources:**
   - **Runways:** Use official national AIP / FAA NASR surveyed threshold coordinates and widths. Treat 4-decimal-place community tables (rounding error `10–17 m`) and hand-traced polygons as cross-checks only.
   - **Terminals, Concourses, Towers, Garages, Hangars, Aprons, Taxiways:** Extract exact WGS-84 footprints from OpenStreetMap (query one feature class at a time to avoid Overpass timeouts) cross-checked directly against **current** `z=15–16` satellite orthophotos (never outdated imagery caches; verify capture vintage and reject empty placeholder tiles).
   - **Build Today's Site:** Exclude structures tagged `construction` / `proposed` that do not exist in current imagery.
3. **Consistent Tangent-Plane ENU Projection:**
   - `eastM = (lon - refLon) * 111320.0 * cos(refLat)`
   - `northM = (lat - refLat) * 111132.0`
   - Match the exact formula used by the renderer's satellite tile mapper.
4. **Quantitative Registration Gate:** Every runway threshold within **`±5 m`** of projected survey coordinates, heading within **`±0.5°`**, and every hero building center within **`±5 m`** of its WGS-84 bounding box.

---

## 2. Multi-Source Multi-Angle Visual Ground Truth (HD Satellite + Human Photos)

1. **NEVER rely solely on vector footprints or a single coarse top-down tile — fuse ALL 4 real-world visual sources** into a scratch `refs/` folder with `SOURCES.md`:
   - **HD Satellite & Oblique Aerial Photography (`z=16–18` / high-res aerials):** Measure exact roof ridges, wave/arch trusses, skylights, HVAC penthouses, jetbridge dock angles, runway/taxiway markings, blast pads, apron expansion joints, parking garage decks, and transit viaducts.
   - **Human Ground-Level, Terminal-Window & Spotter Photos From Multiple Angles:** Collect real photographs taken by people from landside curbside drop-offs, airside terminal windows, spotting viewpoints, and 2–4 distinct compass azimuths around each control tower, terminal canopy, skybridge, hangar, and landmark building.
   - **Structural & Material Close-Ups:** Real jetbridge tunnels/rotundas/wheel columns, control tower sloped mullions/catwalks, roof cantilever fascia depth, curtain-wall tint, weathered concrete joints, and runway touchdown skid zones.
   - **Multi-Condition Lighting & Weather Photos:** Real Day, Golden Hour (long shadows), Night (apron floodlights, lit concourses, runway/PAPI/ALSF lights), and Wet Rain concrete reflections.
2. Downscale previews (`templates/make_preview.py <= 1400 px < 250 KB`) and inspect every photo (1 image per read call) to measure:
   - Roof profile & overhang clearances (tension tents, wave canopies, domes, arched vaults, flat parapets) and true fascia depth.
   - Control tower proportions (shaft taper, cantilevered cab overhang, sloped anti-glare window mullions, catwalk, radome/antennas).
   - Secondary landmarks (skybridges, hotels, parking garages, rail stations, signature hangars, real concourse extensions) and realistic per-gate jetbridge spacing.
3. **Never Blanket Satellite Imagery:** Clip concrete aprons strictly to real ramp boundaries — never lay giant generic rectangles across real parking lots, roadways, or grass infields.

---

## 3. Solid Structural Thickness & AAA Non-Plastic Materials

### Solid Structural Thickness Checklist (ZERO Paper-Thin Walls)
- **Jetbridges:** Closed 3D telescopic tunnels with solid wall thickness, articulated rotunda drums, grounded dual-wheel drive columns, and dock hoods — NEVER flat ribbons or floating sticks.
- **Control Towers:** Solid tapered concrete/steel shaft, cantilevered structural cab floor slab (`>= 0.8–1.5 m` fascia), angled 3D mullion struts framing recessed tinted cab glass, solid roof cap + radar mast.
- **Terminal Canopies, Roofs & Facades:** Thick structural roof slabs/trusses (`>= 0.6–2.0 m` fascia), deep exterior mullions & recessed window reveals (never flat decals), closed parapet walls, and grounded plinths meeting the apron with zero floating gaps or z-fighting.

### AAA Non-Plastic PBR Material Matrix
| Architectural Surface | Metalness | Roughness | Tactile / Weathering Cues |
|---|---:|---:|---|
| Portland Concrete Aprons | `0.00` | `0.82–0.92` | Matte slab joint grid, subtle oil/tire wear, chalked yellow lead-in lines (zero shiny plastic tarmac!) |
| Asphalt Runways | `0.00` | `0.78–0.88` | Touchdown rubber skid marks, weathered centerline/threshold paint; drop roughness dynamically only when wet/rain |
| Architectural Metal / Cladding | `0.40–0.75` | `0.38–0.55` | Panel seam breakup, brushed aluminum mullions vs matte precast concrete (`roughness 0.78–0.88`) |
| PTFE Tension Roof Fabrics | `0.00` | `0.55–0.68` | Subtle warm translucency / backlit interior glow at dusk & night without clipping to flat `#FFFFFF` in daylight |
| Curtain-Wall Glazing | `0.05` | `0.08–0.14` | Deep tinted `clearcoat 0.85–1.0, ior 1.52`, crisp sky reflections + warm interior concourse depth at night (avoid multi-pass `transmission > 0`) |

---

## 4. Day / Golden-Hour / Night / Weather Lighting Discipline

- **Daylight:** Calibrated `AgX` (`exposure ~0.94–1.00`) with neutral-ground outdoor sky PMREM so concrete never acquires a cyan cast and white tension roofs retain sculptural shading (`<= 95%` sRGB luma).
- **Golden Hour / Dusk:** Low grazing warm sun casting long directional shadows from towers, concourses, and jetbridges across aprons + warm amber interior terminal illumination.
- **Night (Reality Night Photo Building & Streetlight Illumination — Mandatory):** Photo-match every airport's night lighting against **real night photographs** of that exact airport — NEVER flat uniform neon/white cubes and NEVER dead pitch-black silhouettes! Use deep night ambient + high-threshold bloom (`>= 1.15–1.20`) with:
  - Architectural curtain-wall interior glazing (`2700K–4200K`) with visible dark mullions, primary structural columns, opaque spandrel bands, and realistic ~25–30% dim/unlit bay variation (never blown-out flat white walls).
  - Authentic signature roof/facade/tower uplighting matching real landmarks (e.g. backlit PTFE tent peaks, kinetic gateway pylons & arch washes, amber-gold vaulted concourses, luminous geodesic domes, illuminated clear-span skybridges, crimson canopy soffits, tower collar rings & shaft washes).
  - Dim industrial/cargo hangar skylights (`emissiveStrength ~0.10–0.14`) so cargo roofs never outshine passenger terminals.
  - Anti-glare low-emissive ATC tower cabs (`~0.18–0.28` cyan-amber console bounce, never blinding white beacons), realistic curbside/roadway HPS & LED street light poles with appropriately sized ground light pools, high-mast apron floodlights, aviation red roof beacons, and crisp FAA/ICAO runway/taxiway/PAPI/ALSF lighting.
- **Weather (Overcast / Rain / Fog / Snow):** Wet-surface specular reflection on runways/aprons in rain, physically scaled atmospheric fog distance (attenuated at steep top-down camera pitch `>= 65°` so satellite orthophotos remain sharp), and muted overcast skylight.

---

## 5. Mandatory Build → Screenshot → 50/50 Compare → Adjust & Independent Audit Loop

Never ship on code review or self-inspection alone:
1. **Render 4 Mandatory Verification Plates (`1280×800` / `2×`):**
   - **View A — Top-Down 50/50 Orthophoto Registration:** Render straight-down over live satellite tiles and generate a **50/50 orthophoto-to-3D blend** verifying zero ghost double-buildings, zero shifted runways, and zero opaque rectangles covering real roads/parking.
   - **View B — 3/4 Oblique Daytime Hero & Landmark Close-Ups:** Side-by-side against Stage 2 real architectural photos verifying roof profiles, tower geometry, jetbridge/canopy thickness, and non-plastic PBR materials.
   - **View C — Golden Hour & Night:** Verifying grazing shadows, approach/runway/taxiway lighting hierarchy, and interior terminal warmth.
   - **View D — Weather (Rain / Fog / Overcast):** Verifying wet concrete speculars and pitch-attenuated fog readability.
2. **Self-Adjustment Loop:** Downscale every plate with `templates/make_preview.py` (`<= 1400 px`, `< 250 KB`) and open **ONE image per read call**. Fix every registration offset, paper-thin edge, plastic sheen, or lighting defect, rebuild, re-render, and re-compare until clean.
3. **Independent Read-Only Verifier:** Pass ONLY the compact plates, 50/50 orthophoto overlay, and `refs/` photos to an independent verifier performing an error-first `[PASS]`/`[FAIL]` audit. Iterate until **`[PASS]`** with zero blocking visual or geodetic discrepancies.
4. **Performance, Apron Grounding & 3D Print Compatibility:** Batch static geometry into merged vertex buffers, simplify OSM taxiway/apron polylines with Douglas-Peucker (`~3–4 m` tolerance), and verify `0` console/page errors and smooth 60 FPS WebGL/WebGPU framing. Anchor active runway, apron, and hangar floor planes at **`y = 0.000 ± 0.005 m`** so Unified Multi-Layer aircraft and ground vehicles sit firmly on aprons without floating or sinking, and seat community airport `.glb` structures on closed solid base plinths (`>= 1.0 mm` at print scale) for clean watertight `.stl`/`.3mf` export.
5. **Organize Passed Diff Pack into `3d-models/airports/<ICAO>/diff/` & Print Diff-Photo URLs (Mandatory):** Immediately after independent `[PASS]`, organize and commit the airport's license-clean verification diff pack (`INDEX.md`, `ATTRIBUTION.md`, top-down 50/50 orthophoto blend `*_topdown_5050.jpg`, multi-angle Day/Night `*_edges_over_photo.jpg` / `*_blend50.jpg` / `*_compare.jpg` / `*_night_compare.jpg`, each `<= 1400 px`, `<= 250 KB` JPEG — strictly excluding any copyrighted / All-Rights-Reserved third-party photos from the public repo) into `airports/<ICAO>/diff/` of the 3D-models repository (`templates/publish_diff.py --category airports --slug <ICAO>`), rebuild `catalog.json`, and ALWAYS print clickable `file://` URLs (or repository-relative paths) to the organized diff photos directly in the final delivery summary.
