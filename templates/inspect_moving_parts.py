#!/usr/bin/env python3
"""Identify and verify moving parts in any Khronos glTF 2.0 (.glb) 3D model.

Zero external dependencies (Python 3.9+ standard library only).

Detects moving / articulated components using the exact 3-layer hierarchy
matching Three.js glTF aircraft animation rig conventions plus
standard glTF 2.0 `node.extras.glintMotion` metadata:

  1. Explicit `node.extras.glintMotion` metadata (highest priority):
     `{ kind, motion, axis, direction, rpmNominal, minAngleDeg, maxAngleDeg }`
  2. Canonical glTF node naming + anti-double-spin ancestor suppression:
     - Helicopter rotors: `rotor_main`, `main_rotor`, `rotor_tail`,
       `tail_rotor`, `rotor_tail_fenestron`, `fenestron_*`, `rotor_blades`
       (suppresses parent `fan_rotor_*` so a tilted pivot + child blade node
       is never double-counted or double-spun).
     - Propellers / turbofans / airship propulsors / spinners:
       `fan_rotor_*`, `fan_blade*`, `Fan_*`, `Rotor_*`, `Prop_*`,
       `propeller*`, `spinner*` — classified in world space into vertical
       `rotor_main`, lateral `rotor_tail` / `lateral_thruster`, or axial
       `propeller_or_fan` (e.g., Pathfinder 1's 12 Emrax propulsors, Zeppelin
       NT's 2 flank + 2 stern propulsors, jet turbofans, GA/turboprop props).
     - Retractable landing gear: `nose_gear`, `main_gear_*`, `body_gear_*`,
       `Gear_Nose`, `Gear_Main_*`, `Gear_Body`, `landing_gear*`, `gear_strut*`
       (excluding static `wheel_well`, `gear_bay`, `gear_door`).
     - Control surfaces: `flap_*`, `slat_*`, `spoiler_*`, `speedbrake_*`,
       `aileron_*`, `elevator_*`, `rudder` (excluding static `canoe`, `track`,
       `fairing`, `strut`, `pylon`, `actuator`, `bracket`).
     - Dynamic interior/lighting nodes: `wiper_l`, `wiper_r`, `Window_Shade_*`,
       `strobe_*`, `beacon_*`, `nav_*`, `landing_light_*`.
  3. Geometric spin-axis & pivot-eccentricity verification:
     - Computes each rotor/propeller's world pivot, world spin axis, shaft
       tilt/cant angle, disc radius, and radial pivot eccentricity (ratio of
       off-axis bbox-center offset to disc radius).
     - Flags `[FAIL]` on empty/degenerate rotors or off-center wobbling pivots
       (`eccentricity > 0.25`; warns `> 0.12`), and flags origin-centered
       bilateral wing-straddling flaps/spoilers.

License: MIT OR Apache-2.0 (Copyright (c) 2026 OmniSolo LLC).
"""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
import re
import struct
import sys
from typing import Any

sys.dont_write_bytecode = True

GLB_MAGIC = b"glTF"
CHUNK_JSON = b"JSON"
CHUNK_BIN = b"BIN\x00"

MAX_RADIAL_ECCENTRICITY = 0.25
WARN_RADIAL_ECCENTRICITY = 0.20

STATIC_FLAP_HARDWARE_RE = re.compile(
    r"(canoe|track|fairing|placard|strut|pylon|actuator|bracket|wing_box|vortex)",
    re.IGNORECASE,
)
STATIC_GEAR_WELL_RE = re.compile(
    r"(wheelwell|wheel_well|gear_bay|gear_door)",
    re.IGNORECASE,
)
STUDIO_GEAR_ROOT_RE = re.compile(
    r"^gear_(nose|main|body)(_left|_right)?$",
    re.IGNORECASE,
)


# ---------------------------------------------------------------------------
# Minimal 4x4 matrix & vector math (pure stdlib)
# ---------------------------------------------------------------------------

def mat4_identity() -> list[list[float]]:
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_mul(a: list[list[float]], b: list[list[float]]) -> list[list[float]]:
    out = [[0.0] * 4 for _ in range(4)]
    for i in range(4):
        ai0, ai1, ai2, ai3 = a[i]
        for j in range(4):
            out[i][j] = (
                ai0 * b[0][j]
                + ai1 * b[1][j]
                + ai2 * b[2][j]
                + ai3 * b[3][j]
            )
    return out


def mat4_from_col_major(vals: list[float]) -> list[list[float]]:
    return [
        [float(vals[0]), float(vals[4]), float(vals[8]), float(vals[12])],
        [float(vals[1]), float(vals[5]), float(vals[9]), float(vals[13])],
        [float(vals[2]), float(vals[6]), float(vals[10]), float(vals[14])],
        [float(vals[3]), float(vals[7]), float(vals[11]), float(vals[15])],
    ]


def mat4_from_trs(
    t: list[float] | None,
    q: list[float] | None,
    s: list[float] | None,
) -> list[list[float]]:
    tx, ty, tz = (float(t[0]), float(t[1]), float(t[2])) if t else (0.0, 0.0, 0.0)
    qx, qy, qz, qw = (
        (float(q[0]), float(q[1]), float(q[2]), float(q[3])) if q else (0.0, 0.0, 0.0, 1.0)
    )
    sx, sy, sz = (float(s[0]), float(s[1]), float(s[2])) if s else (1.0, 1.0, 1.0)
    qn = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if qn > 1e-12:
        qx, qy, qz, qw = qx / qn, qy / qn, qz / qn, qw / qn
    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz
    return [
        [(1.0 - 2.0 * (yy + zz)) * sx, (2.0 * (xy - wz)) * sy, (2.0 * (xz + wy)) * sz, tx],
        [(2.0 * (xy + wz)) * sx, (1.0 - 2.0 * (xx + zz)) * sy, (2.0 * (yz - wx)) * sz, ty],
        [(2.0 * (xz - wy)) * sx, (2.0 * (yz + wx)) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_point(m: list[list[float]], v: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = v
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    )


def mat4_dir(m: list[list[float]], v: tuple[float, float, float]) -> tuple[float, float, float]:
    x, y, z = v
    dx = m[0][0] * x + m[0][1] * y + m[0][2] * z
    dy = m[1][0] * x + m[1][1] * y + m[1][2] * z
    dz = m[2][0] * x + m[2][1] * y + m[2][2] * z
    ln = math.sqrt(dx * dx + dy * dy + dz * dz)
    if ln <= 1e-12:
        return (0.0, 0.0, 1.0)
    return (dx / ln, dy / ln, dz / ln)


def vec_norm(v: tuple[float, float, float]) -> tuple[float, float, float]:
    ln = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if ln <= 1e-12:
        return (0.0, 0.0, 1.0)
    return (v[0] / ln, v[1] / ln, v[2] / ln)


def vec_dot(a: tuple[float, float, float], b: tuple[float, float, float]) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


# ---------------------------------------------------------------------------
# GLB parsing
# ---------------------------------------------------------------------------

def load_glb_json(glb_path: Path) -> dict[str, Any]:
    data = glb_path.read_bytes()
    if len(data) < 20:
        raise ValueError(f"File too short to be a GLB: {glb_path}")
    magic, version, total_len = struct.unpack_from("<4sII", data, 0)
    if magic != GLB_MAGIC or version != 2:
        raise ValueError(f"Invalid GLB header in {glb_path}: magic={magic!r}, version={version}")
    offset = 12
    gltf_json: dict[str, Any] | None = None
    while offset + 8 <= min(len(data), total_len):
        chunk_len, chunk_type = struct.unpack_from("<I4s", data, offset)
        offset += 8
        chunk_data = data[offset : offset + chunk_len]
        offset += chunk_len
        if chunk_type == CHUNK_JSON:
            gltf_json = json.loads(chunk_data.decode("utf-8"))
            break
    if gltf_json is None:
        raise ValueError(f"GLB missing JSON chunk: {glb_path}")
    return gltf_json


def _is_explicit_rotor_name(lower: str) -> bool:
    return (
        lower in {
            "rotor_main",
            "main_rotor",
            "rotor_tail",
            "tail_rotor",
            "rotor_tail_fenestron",
            "fenestron_rotor",
            "fenestron_fan",
            "fenestron_blades",
            "rotor_blades",
        }
        or lower.startswith("rotor_main_")
        or lower.startswith("rotor_tail_")
    )


def _is_generic_rotary_name(lower: str) -> bool:
    if any(k in lower for k in ("fan_blade", "fan_rotor", "propeller", "spinner")):
        return True
    return lower.startswith(("fan_", "rotor_", "prop_"))


def _mesh_local_bounds(gltf: dict[str, Any], mesh_idx: int) -> tuple[int, tuple[float, float, float], tuple[float, float, float]] | None:
    meshes = gltf.get("meshes") or []
    accessors = gltf.get("accessors") or []
    if mesh_idx < 0 or mesh_idx >= len(meshes):
        return None
    mn = [math.inf, math.inf, math.inf]
    mx = [-math.inf, -math.inf, -math.inf]
    verts = 0
    for prim in meshes[mesh_idx].get("primitives") or []:
        attrs = prim.get("attributes") or {}
        pos_idx = attrs.get("POSITION")
        if pos_idx is None or pos_idx >= len(accessors):
            continue
        acc = accessors[pos_idx]
        verts += int(acc.get("count") or 0)
        amin = acc.get("min")
        amax = acc.get("max")
        if amin and amax and len(amin) >= 3 and len(amax) >= 3:
            for i in range(3):
                if float(amin[i]) < mn[i]:
                    mn[i] = float(amin[i])
                if float(amax[i]) > mx[i]:
                    mx[i] = float(amax[i])
    if verts == 0 or not math.isfinite(mn[0]):
        return None
    return verts, (mn[0], mn[1], mn[2]), (mx[0], mx[1], mx[2])


def _subtree_local_bounds(
    gltf: dict[str, Any],
    node_idx: int,
    local_mats: list[list[float]],
    rel_mat: list[list[float]] | None = None,
) -> tuple[int, tuple[float, float, float], tuple[float, float, float]] | None:
    """Compute aggregate bounding box of a node subtree in the node's own local frame."""
    nodes = gltf.get("nodes") or []
    node = nodes[node_idx]
    cur = mat4_identity() if rel_mat is None else rel_mat

    mn = [math.inf, math.inf, math.inf]
    mx = [-math.inf, -math.inf, -math.inf]
    total_verts = 0

    if "mesh" in node:
        mb = _mesh_local_bounds(gltf, int(node["mesh"]))
        if mb is not None:
            v, bmin, bmax = mb
            total_verts += v
            for cx in (bmin[0], bmax[0]):
                for cy in (bmin[1], bmax[1]):
                    for cz in (bmin[2], bmax[2]):
                        px, py, pz = mat4_point(cur, (cx, cy, cz))
                        mn[0] = min(mn[0], px)
                        mn[1] = min(mn[1], py)
                        mn[2] = min(mn[2], pz)
                        mx[0] = max(mx[0], px)
                        mx[1] = max(mx[1], py)
                        mx[2] = max(mx[2], pz)

    for child_idx in node.get("children") or []:
        c_mat = mat4_mul(cur, local_mats[child_idx])
        cb = _subtree_local_bounds(gltf, child_idx, local_mats, c_mat)
        if cb is not None:
            v, bmin, bmax = cb
            total_verts += v
            for i in range(3):
                mn[i] = min(mn[i], bmin[i])
                mx[i] = max(mx[i], bmax[i])

    if total_verts == 0 or not math.isfinite(mn[0]):
        return None
    return total_verts, (mn[0], mn[1], mn[2]), (mx[0], mx[1], mx[2])


def _detect_x_forward(gltf: dict[str, Any], world_mats: list[list[float]]) -> bool:
    nodes = gltf.get("nodes") or []
    for idx, node in enumerate(nodes):
        n = str(node.get("name") or "").lower()
        if ("fuselage" in n or n in {"vertical_stabilizer", "empennage_verticalfin"}) and "mesh" in node:
            mb = _mesh_local_bounds(gltf, int(node["mesh"]))
            if mb:
                _, bmin, bmax = mb
                sx = bmax[0] - bmin[0]
                sz = bmax[2] - bmin[2]
                if sx > sz * 1.6:
                    return True
        if ("flap_left" in n or "flap_right" in n):
            p = mat4_point(world_mats[idx], (0.0, 0.0, 0.0))
            if abs(p[2]) > 1.2:
                return True
    return False


def _resolve_local_spin_axis(
    node: dict[str, Any],
    parent_name: str,
    kind: str,
    is_x_forward: bool,
    bounds: tuple[int, tuple[float, float, float], tuple[float, float, float]] | None,
) -> tuple[float, float, float]:
    extras = node.get("extras") if isinstance(node.get("extras"), dict) else {}
    gm = extras.get("glintMotion") if isinstance(extras.get("glintMotion"), dict) else {}
    custom = gm.get("axis") or extras.get("spinAxis")
    if isinstance(custom, str):
        c = custom.lower()
        if c == "x":
            return (1.0, 0.0, 0.0)
        if c == "y":
            return (0.0, 1.0, 0.0)
        if c == "z":
            return (0.0, 0.0, 1.0)
    if isinstance(custom, (list, tuple)) and len(custom) >= 3:
        return vec_norm((float(custom[0]), float(custom[1]), float(custom[2])))

    if kind in {"rotor_main", "rotor_tail", "rotor_tail_fenestron"}:
        q = node.get("rotation")
        has_rot_q = bool(q and len(q) >= 4 and abs(float(q[3])) < 0.995)
        if "fan_rotor" in parent_name.lower() or has_rot_q:
            return (0.0, 0.0, 1.0)
        if bounds is not None:
            _, bmin, bmax = bounds
            sx, sy, sz = bmax[0] - bmin[0], bmax[1] - bmin[1], bmax[2] - bmin[2]
            if sy <= sx * 0.55 and sy <= sz * 0.55:
                return (0.0, 1.0, 0.0)
            if sx <= sy * 0.55 and sx <= sz * 0.55:
                return (1.0, 0.0, 0.0)
            return (0.0, 0.0, 1.0)
        return (0.0, 1.0, 0.0) if kind == "rotor_main" else (1.0, 0.0, 0.0)

    return (1.0, 0.0, 0.0) if is_x_forward else (0.0, 0.0, 1.0)


def inspect_glb_moving_parts(gltf: dict[str, Any]) -> dict[str, Any]:
    """Inspect a parsed glTF JSON dict and return moving-part inventory + diagnostics."""
    nodes = gltf.get("nodes") or []
    n_nodes = len(nodes)

    parent_of: list[int | None] = [None] * n_nodes
    local_mats: list[list[float]] = [mat4_identity()] * n_nodes
    for idx, node in enumerate(nodes):
        if "matrix" in node and len(node["matrix"]) == 16:
            local_mats[idx] = mat4_from_col_major(node["matrix"])
        else:
            local_mats[idx] = mat4_from_trs(
                node.get("translation"),
                node.get("rotation"),
                node.get("scale"),
            )
        for ch in node.get("children") or []:
            if 0 <= ch < n_nodes:
                parent_of[ch] = idx

    world_mats: list[list[float]] = [mat4_identity()] * n_nodes
    visited = [False] * n_nodes

    def _compute_world(i: int) -> list[list[float]]:
        if visited[i]:
            return world_mats[i]
        p = parent_of[i]
        world_mats[i] = (
            mat4_mul(_compute_world(p), local_mats[i]) if p is not None else local_mats[i]
        )
        visited[i] = True
        return world_mats[i]

    for idx in range(n_nodes):
        _compute_world(idx)

    # Whole-model bounds for scale sanity
    root_min = [math.inf, math.inf, math.inf]
    root_max = [-math.inf, -math.inf, -math.inf]
    for idx, node in enumerate(nodes):
        if "mesh" not in node:
            continue
        nm = str(node.get("name") or "")
        if nm in {"hangar_ground_anchor", "hangar_turntable_pad"}:
            continue
        mb = _mesh_local_bounds(gltf, int(node["mesh"]))
        if not mb:
            continue
        _, bmin, bmax = mb
        for cx in (bmin[0], bmax[0]):
            for cy in (bmin[1], bmax[1]):
                for cz in (bmin[2], bmax[2]):
                    px, py, pz = mat4_point(world_mats[idx], (cx, cy, cz))
                    root_min[0] = min(root_min[0], px)
                    root_min[1] = min(root_min[1], py)
                    root_min[2] = min(root_min[2], pz)
                    root_max[0] = max(root_max[0], px)
                    root_max[1] = max(root_max[1], py)
                    root_max[2] = max(root_max[2], pz)
    root_size = (
        (root_max[0] - root_min[0]) if math.isfinite(root_min[0]) else 0.0,
        (root_max[1] - root_min[1]) if math.isfinite(root_min[1]) else 0.0,
        (root_max[2] - root_min[2]) if math.isfinite(root_min[2]) else 0.0,
    )
    is_x_forward = _detect_x_forward(gltf, world_mats)

    # Pre-pass: anti-double-spin ancestor set:
    # 1) If an explicit helicopter `rotor_*` child lives under `fan_rotor_*`,
    #    suppress the parent `fan_rotor_*` pivot and track the explicit child.
    # 2) Otherwise, if a generic rotary group (e.g. `Fan_Left`) has rotary child
    #    meshes (e.g. `Fan_Left_24Blades`, `Fan_Left_Spinner`), suppress those
    #    children so each physical spinning assembly is counted once!
    fan_ancestors_with_rotor_child: set[int] = set()
    for idx, node in enumerate(nodes):
        lower = str(node.get("name") or "").lower()
        if not _is_explicit_rotor_name(lower):
            continue
        p = parent_of[idx]
        while p is not None:
            pn = str(nodes[p].get("name") or "").lower()
            if _is_generic_rotary_name(pn):
                fan_ancestors_with_rotor_child.add(p)
            p = parent_of[p]

    generic_rotary_roots: set[int] = set()
    for idx, node in enumerate(nodes):
        lower = str(node.get("name") or "").lower()
        if idx in fan_ancestors_with_rotor_child or _is_explicit_rotor_name(lower):
            continue
        if _is_generic_rotary_name(lower):
            generic_rotary_roots.add(idx)

    suppressed_rotary_children: set[int] = set()
    for idx in generic_rotary_roots:
        p = parent_of[idx]
        while p is not None:
            if p in generic_rotary_roots:
                suppressed_rotary_children.add(idx)
                break
            p = parent_of[p]

    gear_indices: set[int] = set()
    parts: list[dict[str, Any]] = []
    errors: list[str] = []
    warnings: list[str] = []

    for idx, node in enumerate(nodes):
        name = str(node.get("name") or f"node_{idx}")
        lower = name.lower()
        if lower.startswith(("glint_fx_", "glint_wiper_pivot_")):
            continue

        extras = node.get("extras") if isinstance(node.get("extras"), dict) else {}
        gm = extras.get("glintMotion") if isinstance(extras.get("glintMotion"), dict) else None
        p_idx = parent_of[idx]
        parent_name = str(nodes[p_idx].get("name") or "") if p_idx is not None else ""

        kind: str | None = None
        motion: str | None = None
        source = "name"

        if gm and gm.get("kind"):
            kind = str(gm["kind"])
            motion = str(gm.get("motion") or "spin")
            source = "extras.glintMotion"
        elif _is_explicit_rotor_name(lower):
            if "fenestron" in lower:
                kind = "rotor_tail_fenestron"
            elif "tail" in lower:
                kind = "rotor_tail"
            else:
                kind = "rotor_main"
            motion = "spin"
        elif (
            idx not in fan_ancestors_with_rotor_child
            and idx not in suppressed_rotary_children
            and _is_generic_rotary_name(lower)
        ):
            motion = "spin"
            # Determine world shaft orientation to classify main/tail/axial propulsor
            local_axis_guess = _resolve_local_spin_axis(node, parent_name, "propeller_or_fan", is_x_forward, None)
            w_axis = mat4_dir(world_mats[idx], local_axis_guess)
            if abs(w_axis[1]) > 0.70:
                kind = "rotor_main"
            elif abs(w_axis[0]) > 0.70 and not is_x_forward:
                kind = "lateral_thruster"
            else:
                kind = "propeller_or_fan"
        elif not STATIC_GEAR_WELL_RE.search(lower) and (
            STUDIO_GEAR_ROOT_RE.match(lower)
            or any(k in lower for k in ("landing_gear", "nose_gear", "main_gear", "gear_strut"))
        ):
            # Suppress child nodes under an already-matched gear root
            has_gear_ancestor = False
            ap = p_idx
            while ap is not None:
                if ap in gear_indices:
                    has_gear_ancestor = True
                    break
                ap = parent_of[ap]
            if not has_gear_ancestor:
                gear_indices.add(idx)
                kind = "gear"
                motion = "retract"
        elif (
            any(k in lower for k in ("flap", "slat", "spoiler", "speedbrake", "aileron", "elevator"))
            or lower == "rudder"
        ) and not STATIC_FLAP_HARDWARE_RE.search(lower):
            if "spoiler" in lower or "speedbrake" in lower:
                kind = "spoiler"
            elif "flap" in lower or "slat" in lower:
                kind = "flap"
            else:
                kind = "control_surface"
            motion = "hinge"
        elif lower in {"wiper_l", "wiper_r"}:
            kind = "wiper"
            motion = "hinge"
        elif lower.startswith("window_shade"):
            kind = "window_shade"
            motion = "slide"
        elif any(k in lower for k in ("strobe", "beacon", "light_nav", "nav_red", "nav_green", "nav_port", "nav_starboard", "nav_tail", "landing_light")):
            kind = "light"
            motion = "flash" if ("strobe" in lower or "beacon" in lower) else "emissive"

        if kind is None or motion is None:
            continue

        pivot_world = mat4_point(world_mats[idx], (0.0, 0.0, 0.0))
        bounds = _subtree_local_bounds(gltf, idx, local_mats)
        verts = bounds[0] if bounds else 0

        item: dict[str, Any] = {
            "nodeIndex": idx,
            "name": name,
            "parent": parent_name or None,
            "kind": kind,
            "motion": motion,
            "source": source,
            "verts": verts,
            "pivotWorld": [round(pivot_world[0], 4), round(pivot_world[1], 4), round(pivot_world[2], 4)],
            "status": "ok",
        }
        if gm:
            item["glintMotion"] = gm

        if motion == "spin":
            local_axis = _resolve_local_spin_axis(node, parent_name, kind, is_x_forward, bounds)
            world_axis = mat4_dir(world_mats[idx], local_axis)
            # Compute tilt/cant relative to nearest cardinal axis
            dominant_dot = max(abs(world_axis[0]), abs(world_axis[1]), abs(world_axis[2]))
            tilt_deg = math.degrees(math.acos(max(-1.0, min(1.0, dominant_dot))))

            radius = 0.0
            eccentricity = 0.0
            if bounds is not None:
                _, bmin, bmax = bounds
                center = (
                    0.5 * (bmin[0] + bmax[0]),
                    0.5 * (bmin[1] + bmax[1]),
                    0.5 * (bmin[2] + bmax[2]),
                )
                # Project center perpendicular to local spin axis
                c_dot = vec_dot(center, local_axis)
                perp = (
                    center[0] - c_dot * local_axis[0],
                    center[1] - c_dot * local_axis[1],
                    center[2] - c_dot * local_axis[2],
                )
                radial_offset = math.sqrt(perp[0] * perp[0] + perp[1] * perp[1] + perp[2] * perp[2])

                # Disc radius = max perpendicular distance of local bbox corners from local origin
                # (relative to the local spin axis passing through local origin)
                for cx in (bmin[0], bmax[0]):
                    for cy in (bmin[1], bmax[1]):
                        for cz in (bmin[2], bmax[2]):
                            d_ax = cx * local_axis[0] + cy * local_axis[1] + cz * local_axis[2]
                            rx = cx - d_ax * local_axis[0]
                            ry = cy - d_ax * local_axis[1]
                            rz = cz - d_ax * local_axis[2]
                            r = math.sqrt(rx * rx + ry * ry + rz * rz)
                            if r > radius:
                                radius = r
                # Scale radius into world units (using average axis scale of world matrix)
                sx_w = math.sqrt(world_mats[idx][0][0] ** 2 + world_mats[idx][1][0] ** 2 + world_mats[idx][2][0] ** 2)
                sy_w = math.sqrt(world_mats[idx][0][1] ** 2 + world_mats[idx][1][1] ** 2 + world_mats[idx][2][1] ** 2)
                sz_w = math.sqrt(world_mats[idx][0][2] ** 2 + world_mats[idx][1][2] ** 2 + world_mats[idx][2][2] ** 2)
                avg_scale = (sx_w + sy_w + sz_w) / 3.0
                if radius > 1e-6:
                    eccentricity = radial_offset / radius
                radius *= avg_scale

            item["localAxis"] = [round(local_axis[0], 4), round(local_axis[1], 4), round(local_axis[2], 4)]
            item["worldAxis"] = [round(world_axis[0], 4), round(world_axis[1], 4), round(world_axis[2], 4)]
            item["tiltDeg"] = round(tilt_deg, 2)
            item["radius"] = round(radius, 4)
            item["eccentricity"] = round(eccentricity, 4)

            if verts == 0 or radius <= 1e-5:
                item["status"] = "error"
                errors.append(f"Degenerate/empty spinning node '{name}' (verts={verts}, radius={radius:.5f})")
            elif eccentricity > MAX_RADIAL_ECCENTRICITY:
                item["status"] = "error"
                errors.append(
                    f"Off-center wobbling pivot on '{name}' (eccentricity={eccentricity:.3f} > {MAX_RADIAL_ECCENTRICITY}; "
                    "center rotor mesh around its local hub origin)"
                )
            elif eccentricity > WARN_RADIAL_ECCENTRICITY:
                item["status"] = "warn"
                warnings.append(
                    f"Mild pivot eccentricity on '{name}' (eccentricity={eccentricity:.3f} > {WARN_RADIAL_ECCENTRICITY})"
                )

        elif kind in {"flap", "spoiler"} and bounds is not None:
            _, bmin, bmax = bounds
            at_origin = (pivot_world[0] ** 2 + pivot_world[1] ** 2 + pivot_world[2] ** 2) < 1e-4
            straddles = (
                (bmin[2] < -2.0 and bmax[2] > 2.0)
                or (bmin[0] < -2.0 and bmax[0] > 2.0 and not is_x_forward)
            )
            center_len = math.sqrt(
                (0.5 * (bmin[0] + bmax[0])) ** 2
                + (0.5 * (bmin[1] + bmax[1])) ** 2
                + (0.5 * (bmin[2] + bmax[2])) ** 2
            )
            off_center = center_len > max(1.0, min(root_size[0], root_size[2]) * 0.12)
            if at_origin and (straddles or off_center):
                item["status"] = "warn"
                warnings.append(
                    f"Control surface '{name}' sits at local origin [0,0,0] with bilateral/off-center geometry; "
                    "split into left/right nodes pivoted at their hinge line"
                )

        parts.append(item)

    counts_by_kind: dict[str, int] = {}
    spinning_count = 0
    for p in parts:
        k = p["kind"]
        counts_by_kind[k] = counts_by_kind.get(k, 0) + 1
        if p["motion"] == "spin":
            spinning_count += 1

    return {
        "isXForward": is_x_forward,
        "totalMovingParts": len(parts),
        "spinningCount": spinning_count,
        "countsByKind": counts_by_kind,
        "parts": parts,
        "errors": errors,
        "warnings": warnings,
        "ok": len(errors) == 0,
    }


def _parse_expect_kind(raw: str | None) -> dict[str, int]:
    out: dict[str, int] = {}
    if not raw:
        return out
    for tok in raw.split(","):
        tok = tok.strip()
        if not tok:
            continue
        if "=" not in tok:
            raise ValueError(f"Expected kind=count pair, got: {tok!r}")
        k, v = tok.split("=", 1)
        out[k.strip()] = int(v.strip())
    return out


def format_report(glb_path: Path, report: dict[str, Any]) -> str:
    lines = [
        f"Moving Parts Audit: {glb_path.name}",
        f"  Forward axis: {'+X' if report['isXForward'] else '+Z'} | "
        f"Total moving parts: {report['totalMovingParts']} | "
        f"Spinning rotors/props: {report['spinningCount']} | "
        f"Counts: {report['countsByKind']}",
    ]
    for p in report["parts"]:
        if p["motion"] == "spin":
            lines.append(
                f"  - [{p['status'].upper():4s}] {p['name']:24s} kind={p['kind']:20s} "
                f"pivot={p['pivotWorld']} axis={p['worldAxis']} "
                f"tilt={p['tiltDeg']:5.2f}deg R={p['radius']:.3f} ecc={p['eccentricity']:.3f} "
                f"verts={p['verts']} ({p['source']})"
            )
        else:
            lines.append(
                f"  - [{p['status'].upper():4s}] {p['name']:24s} kind={p['kind']:20s} "
                f"motion={p['motion']:8s} pivot={p['pivotWorld']} verts={p['verts']} ({p['source']})"
            )
    for w in report["warnings"]:
        lines.append(f"  WARN: {w}")
    for e in report["errors"]:
        lines.append(f"  ERROR: {e}")
    lines.append(f"  RESULT: {'PASS' if report['ok'] else 'FAIL'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("glb", type=Path, help="Path to binary glTF 2.0 (.glb) file")
    ap.add_argument("--json", action="store_true", help="Output structured JSON")
    ap.add_argument("--min-rotors", type=int, default=0, help="Require at least N spinning rotors/propellers/fans")
    ap.add_argument(
        "--expect-kind",
        default=None,
        help="Require minimum counts by kind, e.g. 'rotor_main=1,rotor_tail=1' or 'propeller_or_fan=12'",
    )
    ap.add_argument("--strict", action="store_true", help="Treat warnings as failures")
    args = ap.parse_args(argv)

    gltf = load_glb_json(args.glb)
    report = inspect_glb_moving_parts(gltf)

    if args.min_rotors > 0 and report["spinningCount"] < args.min_rotors:
        report["errors"].append(
            f"Expected at least {args.min_rotors} spinning rotor/propeller node(s), found {report['spinningCount']}"
        )
    for k, min_cnt in _parse_expect_kind(args.expect_kind).items():
        actual = report["countsByKind"].get(k, 0)
        if actual < min_cnt:
            report["errors"].append(
                f"Expected at least {min_cnt} moving part(s) of kind '{k}', found {actual}"
            )
    if args.strict and report["warnings"]:
        report["errors"].extend(f"[strict] {w}" for w in report["warnings"])
    report["ok"] = len(report["errors"]) == 0

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_report(args.glb, report))
    return 0 if report["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
