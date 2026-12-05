---
name: pbr-lookdev-calibration
description: >-
  Calibrate physically based rendering (PBR) LookDev rigs, tone mapping
  (Khronos Neutral vs AgX), glTF ORM textures, outdoor sky PMREM environments,
  anti-plastic AAA materials, and Sharma (2005) CIEDE2000 ΔE00 <= 5.0 color
  gates across WebGPU, WebGL2, and native real-time renderers. Use whenever
  authored brand colors look washed out, whites render grey, navies turn
  cobalt, painted surfaces look mirror-like or plastic, or setting up lighting
  presets.
---

# PBR LookDev Calibration & Colorimetry Skill

## 1. Tone-Mapping Selection: Khronos `Neutral` vs. `AgX`

Never default blindly to `AgX` for every subject. Choose tone mapping by radiometric goal:

| Subject Class | Tone Mapper | Exposure | Why |
|---|---|---:|---|
| Daylight brand exteriors, product renders, liveries, self-luminous subjects | **Khronos `NeutralToneMapping`** | `1.00` | Linear up to `0.76` (preserves brand chroma) + dark-toe Fresnel cancellation `min(0.04, x - 6.25x²)`. Drops synthetic mean `ΔE00` from `11.35 -> 2.54` and dark navy `#05164D` from `6.87 -> 0.96`. |
| Interiors, cockpits, spacecraft, metallic hero showcases, twilight/night/airports | **`AgXToneMapping`** | `0.86–1.08` | Smooth cinematic highlight roll-off over `16.5` EV (`[-12.47, +4.03]`), preventing harsh clipping on emissive displays, sunbeams, golden horizons, and bloomed lights. |

**Why Boosting `AgX` Exposure Fails for Daylight Whites:**
- Under `AgX` (`exp 1.08`), linear `1.0` compresses to sRGB `0.792` (`#CACACA`, `78.9%` luma), and `AGX_INSET` cross-bleeds `13.7% G + 11.2% B` into `R` and `9.5% R + 7.7% B` into `G`.
- Raising `AgX` exposure to `2.625–2.81` to pull white to `90%` pushes every colored midtone into AgX's desaturating shoulder, making color accuracy **worse** (`ΔE00: 11.35 -> 18.11`). Switch to Khronos `Neutral` instead.

---

## 2. Prevent the glTF ORM `roughnessMap` Multiplication Trap

Standard glTF 2.0 packs **O**cclusion (`R`), **R**oughness (`G`), and **M**etalness (`B`) into a single shared ORM texture.

- **The Trap:** Per the glTF spec, final roughness is `material.roughness * roughnessMap.g`. If an exported mesh bakes `G ≈ 0.24` and runtime paint code sets `material.roughness = 0.24` without handling `roughnessMap`, effective roughness becomes `0.24 × 0.24 = 0.058` — turning painted enamel into a mirror under clearcoat and coating dark/saturated paint in a milky sky reflection veil.
- **Mandatory Fix:**
  1. When overriding scalar `roughness` or `metalness`, **stash and detach** `material.roughnessMap = null` / `material.metalnessMap = null` (unless the caller explicitly requests `preserveOrmMaps: true`), then set `material.needsUpdate = true`.
  2. **NEVER call `.dispose()` on detached maps** — `material.aoMap` shares the exact same GPU texture handle!
  3. Always preserve `aoMap` and `normalMap` intact.
  4. Write an automated render-harness assertion confirming `hasRoughnessMap === false`, `hasMetalnessMap === false`, `hasAoMap === true`, and `hasNormalMap === true` after paint overrides.

---

## 3. Outdoor Sky PMREM Ground Neutrality & Calibrated Daylight Rig

Bright blue lower-hemisphere sky bounce (`[0.18, 0.28, 0.40]`) inside a PMREM environment map lifts dark navy (`#05164D`, red linear albedo `0.0015`) by **`12×`** in red and **`3.5×`** in green, shifting deep navy into washed-out cobalt and tinting sunlit white cyan.

- **Neutral Ground PMREM Rule:**
  - Set lower-hemisphere ground bounce to neutral tarmac/earth linear RGB **`[0.14, 0.14, 0.135]`** (scaled by daylight factor).
  - Lower default exterior sky altitude to `~2000 m` (avoid stratospheric deep cobalt) and mildly desaturate PMREM horizon/mid/zenith bands (`22–38%`).
- **Calibrated Exterior Neutral Daylight Rig:**
  - `sunLight`: `#FFFBF4` (~5800 K), intensity `3.8`, broadside daylight elevation `34°`, azimuth `58°`.
  - `scene.environmentIntensity`: `0.34` (outdoor sky) / `0.80` (indoor hangar).
  - `hemiFill`: sky `#7A8FA8`, ground `#22201E`, intensity `0.12`.
- **Calibrated Exterior Gloss Paint Defaults:**
  - `clearcoat: 0.60`, `clearcoatRoughness: 0.055`, `metalness: 0.03`, `roughness: 0.26`, `envMapIntensity: 0.90`, `specularIntensity: 0.45` (eliminates double-layer dielectric Fresnel veil from `clearcoat: 1.0` + specular base).

---

## 4. Anti-Plastic AAA Material Recipes

Uniform flat roughness and uniform specular reflectance make any 3D asset read as virtual plastic. Break up micro-response per real-world material physics:

| Material Class | Metalness | Roughness | Extra PBR / Texture Rules |
|---|---:|---:|---|
| Gloss Automotive / Aviation Paint | `0.02–0.04` | `0.24–0.28` | `clearcoat 0.55–0.65`, `clearcoatRoughness 0.05–0.06`, `specularIntensity 0.45`; subtle panel seams + gentle micro-normal waviness |
| Satin Brushed Aluminum / Corogard | `0.55–0.75` | `0.32–0.44` | Directional brushed micro-grain + subtle actuator/airflow weathering streaks |
| Machined Metal Switches / Fasteners | `0.85–0.95` | `0.22–0.32` | Preserved sub-mm beveled edges catch crisp highlights |
| Powder-Coated Aviation Enamel | `0.08–0.18` | `0.52–0.66` | Fine micro-stipple normal + subtle roughness variation; anodized frame `metalness 0.12–0.25` |
| Matte Pebbled Leather / Worn Rubber | `0.00` | `0.70–0.78` | Pebble grain micro-normal; zero glossy plastic sheen |
| Woven Fabric / Tailored Upholstery | `0.00` | `0.80–0.90` | `KHR_materials_sheen` + stitched seam normal + contact AO |
| Smoked AR-Coated OLED Glass | `0.05` | `0.08–0.14` | Deep `#05080E` base, `clearcoat 1.0`, `ior 1.52`, `transparent: true`, `depthWrite: false`; **avoid** multi-pass `transmission > 0` |
| Weathered Concrete / Asphalt | `0.00` | `0.82–0.92` | Expansion-joint micro-normal, subtle tire/weathering mottling; drop roughness dynamically only for wet/rain puddles |

---

## 5. Quantitative CIEDE2000 (`ΔE00 <= 5.0`) Verification Gate

1. Use exact **Sharma, Wu & Dalal (2005) CIEDE2000** (`templates/ciede2000_probes.py`), asserting Table 1 reference pairs (`2.0425` and `27.1492`) on startup.
2. Sample median RGB from the inner 60% of each clean uniform paint region; reject/relocate any probe flagged `suspect` (`stddev_luma > 0.03` or `hue_diff > 25°`).
3. **Mandatory Pass Gates:**
   - Sunlit white sRGB luminance **`∈ [0.90, 0.95]`** and neutral balance **`|R - B| <= 12`**.
   - Dark navy (`#05164D`) sRGB luminance **`<= 0.14`** and `B > R + 45`.
   - All primary brand color probes **`ΔE00 <= 5.0`** vs published kit targets (and vs neutral-daylight white-balanced reference photographs).
4. **WebGPU / WebGL2 Sampler Safety:** Never bind the same 1×1 fallback `Texture` instance to multiple node material slots (`normal`, `roughness`, `emissive`, `clouds`) — allocate distinct fallback textures per slot to avoid backend sampler aliasing.
5. **High-Threshold Bloom Separation:** Keep daylight bloom disabled (or `threshold >= 2.4`); for dusk/night presets set `bloomThreshold` (`1.15–1.65`) strictly above paint luminance (`< 1.0`) so only true emissives (strobes, nav lights, avionics LEDs, runway lights) bloom.
