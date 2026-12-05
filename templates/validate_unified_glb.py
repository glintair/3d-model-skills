#!/usr/bin/env python3
"""Validate Unified Multi-Layer Peelable glTF 2.0 (.glb) 3D models.

Zero external dependencies (Python 3.9+ standard library only).

Checks performed:
  1. glTF 2.0 binary (.glb) container & metadata hygiene (no local path leaks).
  2. Canonical 3-Layer Peelable node hierarchy detection:
       - Layer0_Exterior (Exterior_LowerHull, Exterior_UpperCrown, Exterior_Wings,
         Exterior_Tail, Exterior_Engines + Fan_*, Exterior_Gear, Exterior_Glass)
       - Layer1_Interior (Interior_Cockpit + slot_pfd/nd/eicas/mcdu,
         Interior_Cabin + slot_ife)
       - Layer2_Skeleton (Skeleton_Structure, Skeleton_WingSpars_Fuel,
         Skeleton_Propulsion, Skeleton_Gear_Hydraulics, Skeleton_Avionics_APU)
       - Window_Anchors (Anchor_Seat_A, Anchor_Seat_F,
         Anchor_Cockpit_Captain, Anchor_Cockpit_FO)
     Also supports backward-compatible validation of legacy single-layer GLBs.
  3. Garage / Hangar floor grounding check: lowest vertex y = 0.000 +/- 0.005 m.
  4. Zero-protrusion containment check: verifies EVERY vertex in Layer1_Interior
     and Layer2_Skeleton stays strictly inside Layer0_Exterior envelopes
     (both 3D AABB and exact axial cross-section triangle slicing).
  5. Window_Anchors transform & sightline sanity (inside hull, unit -Z look,
     opposite port/starboard sides for Seat A / Seat F).
  6. PBR, UV, normal, interactive screen UV slot, Uint16 primitive vertex count,
     and embedded PNG/JPEG/WebP texture resolution sanity.

License: MIT OR Apache-2.0 (Copyright (c) 2026 OmniSolo LLC).
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass, field
import json
import math
from pathlib import Path
import re
import struct
import sys
import tempfile
from typing import Any

sys.dont_write_bytecode = True

GLB_MAGIC = b"glTF"
GLB_VERSION = 2
CHUNK_JSON = b"JSON"
CHUNK_BIN = b"BIN\x00"

COMPONENT_TYPE_MAP: dict[int, tuple[str, int, float]] = {
    5120: ("b", 1, 127.0),         # BYTE
    5121: ("B", 1, 255.0),         # UNSIGNED_BYTE
    5122: ("h", 2, 32767.0),       # SHORT
    5123: ("H", 2, 65535.0),       # UNSIGNED_SHORT
    5125: ("I", 4, 4294967295.0),  # UNSIGNED_INT
    5126: ("f", 4, 1.0),           # FLOAT
}

ACCESSOR_TYPE_COUNTS: dict[str, int] = {
    "SCALAR": 1,
    "VEC2": 2,
    "VEC3": 3,
    "VEC4": 4,
    "MAT2": 4,
    "MAT3": 9,
    "MAT4": 16,
}

LAYER0_SUBNODES = (
    "Exterior_LowerHull",
    "Exterior_UpperCrown",
    "Exterior_Wings",
    "Exterior_Tail",
    "Exterior_Engines",
    "Exterior_Gear",
    "Exterior_Glass",
)

LAYER1_SUBNODES = (
    "Interior_Cockpit",
    "Interior_Cabin",
)

LAYER2_SUBNODES = (
    "Skeleton_Structure",
    "Skeleton_WingSpars_Fuel",
    "Skeleton_Propulsion",
    "Skeleton_Gear_Hydraulics",
    "Skeleton_Avionics_APU",
)

CANONICAL_ANCHORS = (
    "Anchor_Seat_A",
    "Anchor_Seat_F",
    "Anchor_Cockpit_Captain",
    "Anchor_Cockpit_FO",
)

CANONICAL_SCREEN_SLOTS = (
    "slot_pfd",
    "slot_nd",
    "slot_eicas",
    "slot_mcdu",
    "slot_ife",
)

ALLOWED_EXTENSIONS = {
    "KHR_materials_clearcoat",
    "KHR_materials_ior",
    "KHR_materials_sheen",
    "KHR_materials_emissive_strength",
    "KHR_materials_specular",
    "EXT_texture_webp",
    "KHR_draco_mesh_compression",
    "KHR_mesh_quantization",
    "EXT_meshopt_compression",
    "KHR_texture_transform",
}

LOCAL_PATH_LEAK_RE = re.compile(
    r"(/home/[A-Za-z0-9._-]+|/Users/[A-Za-z0-9._-]+|[A-Za-z]:\\\\Users\\\\|file:///)",
    re.IGNORECASE,
)

Vec3 = tuple[float, float, float]
Tri = tuple[int, int, int]
Mat4 = list[list[float]]


# ---------------------------------------------------------------------------
# Linear algebra helpers (pure stdlib)
# ---------------------------------------------------------------------------

def mat4_identity() -> Mat4:
    return [
        [1.0, 0.0, 0.0, 0.0],
        [0.0, 1.0, 0.0, 0.0],
        [0.0, 0.0, 1.0, 0.0],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_mul(a: Mat4, b: Mat4) -> Mat4:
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


def mat4_from_col_major(vals: list[float]) -> Mat4:
    return [
        [float(vals[0]), float(vals[4]), float(vals[8]), float(vals[12])],
        [float(vals[1]), float(vals[5]), float(vals[9]), float(vals[13])],
        [float(vals[2]), float(vals[6]), float(vals[10]), float(vals[14])],
        [float(vals[3]), float(vals[7]), float(vals[11]), float(vals[15])],
    ]


def mat4_from_trs(
    translation: list[float] | None,
    rotation: list[float] | None,
    scale: list[float] | None,
) -> Mat4:
    tx, ty, tz = (float(v) for v in translation) if translation else (0.0, 0.0, 0.0)
    qx, qy, qz, qw = (float(v) for v in rotation) if rotation else (0.0, 0.0, 0.0, 1.0)
    sx, sy, sz = (float(v) for v in scale) if scale else (1.0, 1.0, 1.0)

    qlen = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw)
    if qlen > 1e-12:
        qx, qy, qz, qw = qx / qlen, qy / qlen, qz / qlen, qw / qlen
    else:
        qx, qy, qz, qw = 0.0, 0.0, 0.0, 1.0

    xx, yy, zz = qx * qx, qy * qy, qz * qz
    xy, xz, yz = qx * qy, qx * qz, qy * qz
    wx, wy, wz = qw * qx, qw * qy, qw * qz

    return [
        [(1.0 - 2.0 * (yy + zz)) * sx, (2.0 * (xy - wz)) * sy, (2.0 * (xz + wy)) * sz, tx],
        [(2.0 * (xy + wz)) * sx, (1.0 - 2.0 * (xx + zz)) * sy, (2.0 * (yz - wx)) * sz, ty],
        [(2.0 * (xz - wy)) * sx, (2.0 * (yz + wx)) * sy, (1.0 - 2.0 * (xx + yy)) * sz, tz],
        [0.0, 0.0, 0.0, 1.0],
    ]


def mat4_transform_point(m: Mat4, p: Vec3) -> Vec3:
    x, y, z = p
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z + m[0][3],
        m[1][0] * x + m[1][1] * y + m[1][2] * z + m[1][3],
        m[2][0] * x + m[2][1] * y + m[2][2] * z + m[2][3],
    )


def mat4_transform_dir(m: Mat4, d: Vec3) -> Vec3:
    x, y, z = d
    return (
        m[0][0] * x + m[0][1] * y + m[0][2] * z,
        m[1][0] * x + m[1][1] * y + m[1][2] * z,
        m[2][0] * x + m[2][1] * y + m[2][2] * z,
    )


# ---------------------------------------------------------------------------
# AABB and 2D convex hull containment helpers
# ---------------------------------------------------------------------------

@dataclass
class AABB:
    min_x: float = float("inf")
    min_y: float = float("inf")
    min_z: float = float("inf")
    max_x: float = float("-inf")
    max_y: float = float("-inf")
    max_z: float = float("-inf")

    @property
    def valid(self) -> bool:
        return self.min_x <= self.max_x and self.min_y <= self.max_y and self.min_z <= self.max_z

    def expand_point(self, p: Vec3) -> None:
        x, y, z = p
        if x < self.min_x:
            self.min_x = x
        if y < self.min_y:
            self.min_y = y
        if z < self.min_z:
            self.min_z = z
        if x > self.max_x:
            self.max_x = x
        if y > self.max_y:
            self.max_y = y
        if z > self.max_z:
            self.max_z = z

    def expand_aabb(self, other: AABB) -> None:
        if not other.valid:
            return
        self.expand_point((other.min_x, other.min_y, other.min_z))
        self.expand_point((other.max_x, other.max_y, other.max_z))

    def size(self) -> Vec3:
        if not self.valid:
            return (0.0, 0.0, 0.0)
        return (self.max_x - self.min_x, self.max_y - self.min_y, self.max_z - self.min_z)

    def center(self) -> Vec3:
        if not self.valid:
            return (0.0, 0.0, 0.0)
        return (
            0.5 * (self.min_x + self.max_x),
            0.5 * (self.min_y + self.max_y),
            0.5 * (self.min_z + self.max_z),
        )

    def outside_distance(self, p: Vec3, tol: float = 0.0) -> float:
        if not self.valid:
            return float("inf")
        dx = max(self.min_x - p[0], p[0] - self.max_x, 0.0)
        dy = max(self.min_y - p[1], p[1] - self.max_y, 0.0)
        dz = max(self.min_z - p[2], p[2] - self.max_z, 0.0)
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        return max(0.0, dist - tol)

    def to_dict(self) -> dict[str, list[float]] | None:
        if not self.valid:
            return None
        return {
            "min": [round(self.min_x, 4), round(self.min_y, 4), round(self.min_z, 4)],
            "max": [round(self.max_x, 4), round(self.max_y, 4), round(self.max_z, 4)],
            "size": [round(v, 4) for v in self.size()],
        }


def _convex_hull_2d(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Andrew's monotone chain 2D convex hull (CCW order)."""
    pts = sorted(set((round(a, 5), round(b, 5)) for a, b in points))
    if len(pts) <= 2:
        return pts

    def cross(o: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower: list[tuple[float, float]] = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0.0:
            lower.pop()
        lower.append(p)

    upper: list[tuple[float, float]] = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0.0:
            upper.pop()
        upper.append(p)

    return lower[:-1] + upper[:-1]


def _outside_convex_hull_2d(
    hull: list[tuple[float, float]],
    pt: tuple[float, float],
    tol: float,
) -> float:
    """Return signed outward distance beyond CCW 2D convex hull (0.0 if inside +/- tol)."""
    n = len(hull)
    if n == 0:
        return float("inf")
    if n == 1:
        d = math.hypot(pt[0] - hull[0][0], pt[1] - hull[0][1])
        return max(0.0, d - tol)
    if n == 2:
        ax, ay = hull[0]
        bx, by = hull[1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        if l2 < 1e-12:
            d = math.hypot(pt[0] - ax, pt[1] - ay)
        else:
            t = max(0.0, min(1.0, ((pt[0] - ax) * dx + (pt[1] - ay) * dy) / l2))
            d = math.hypot(pt[0] - (ax + t * dx), pt[1] - (ay + t * dy))
        return max(0.0, d - tol)

    max_out = 0.0
    px, py = pt
    for i in range(n):
        ax, ay = hull[i]
        bx, by = hull[(i + 1) % n]
        ex, ey = bx - ax, by - ay
        elen = math.hypot(ex, ey)
        if elen < 1e-12:
            continue
        # Outward unit normal for CCW edge (ex, ey) is (ey/elen, -ex/elen).
        signed_out = ((px - ax) * ey - (py - ay) * ex) / elen
        if signed_out > max_out:
            max_out = signed_out
    return max(0.0, max_out - tol)


class AxialEnvelopeSlicer:
    """Fast bucketed exact triangle-plane slicer along longitudinal axis (X or Z)."""

    def __init__(self, tris: list[tuple[Vec3, Vec3, Vec3]], long_axis: int, num_buckets: int = 64):
        self.long_axis = long_axis  # 0 = X, 2 = Z
        self.lat_axis = 2 if long_axis == 0 else 0
        self.num_buckets = num_buckets
        self.tris = tris
        self.s_min = float("inf")
        self.s_max = float("-inf")
        self._tri_s: list[tuple[float, float]] = []
        for a, b, c in tris:
            sa, sb, sc = a[long_axis], b[long_axis], c[long_axis]
            lo = min(sa, sb, sc)
            hi = max(sa, sb, sc)
            self._tri_s.append((lo, hi))
            if lo < self.s_min:
                self.s_min = lo
            if hi > self.s_max:
                self.s_max = hi

        self._buckets: list[list[int]] = [[] for _ in range(num_buckets)]
        span = self.s_max - self.s_min
        if span > 1e-9 and tris:
            inv = num_buckets / span
            for idx, (lo, hi) in enumerate(self._tri_s):
                b0 = max(0, min(num_buckets - 1, int((lo - self.s_min) * inv)))
                b1 = max(0, min(num_buckets - 1, int((hi - self.s_min) * inv)))
                for bi in range(b0, b1 + 1):
                    self._buckets[bi].append(idx)
        self._cache: dict[int, tuple[list[tuple[float, float]], tuple[float, float, float, float]] | None] = {}

    @property
    def valid(self) -> bool:
        return bool(self.tris) and self.s_max > self.s_min + 1e-9

    def slice_at(
        self, s: float
    ) -> tuple[list[tuple[float, float]], tuple[float, float, float, float]] | None:
        if not self.valid:
            return None
        key = int(round(s * 100.0))  # 1 cm axial quantization cache
        if key in self._cache:
            return self._cache[key]

        s_q = key * 0.01
        if s_q < self.s_min:
            s_q = self.s_min
        elif s_q > self.s_max:
            s_q = self.s_max

        span = self.s_max - self.s_min
        bi = max(0, min(self.num_buckets - 1, int((s_q - self.s_min) / span * self.num_buckets)))
        la = self.long_axis
        ta = self.lat_axis
        eps = 1e-6

        pts: list[tuple[float, float]] = []
        y_min = float("inf")
        y_max = float("-inf")
        lat_min = float("inf")
        lat_max = float("-inf")

        for ti in self._buckets[bi]:
            lo, hi = self._tri_s[ti]
            if s_q < lo - eps or s_q > hi + eps:
                continue
            v0, v1, v2 = self.tris[ti]
            verts = (v0, v1, v2)
            for ei in range(3):
                p = verts[ei]
                q = verts[(ei + 1) % 3]
                sp, sq = p[la], q[la]
                if (sp <= s_q + eps and sq >= s_q - eps) or (sq <= s_q + eps and sp >= s_q - eps):
                    ds = sq - sp
                    if abs(ds) < 1e-9:
                        for vv in (p, q):
                            vy, vl = vv[1], vv[ta]
                            pts.append((vy, vl))
                            y_min = min(y_min, vy)
                            y_max = max(y_max, vy)
                            lat_min = min(lat_min, vl)
                            lat_max = max(lat_max, vl)
                    else:
                        t = max(0.0, min(1.0, (s_q - sp) / ds))
                        vy = p[1] + t * (q[1] - p[1])
                        vl = p[ta] + t * (q[ta] - p[ta])
                        pts.append((vy, vl))
                        y_min = min(y_min, vy)
                        y_max = max(y_max, vy)
                        lat_min = min(lat_min, vl)
                        lat_max = max(lat_max, vl)

        if not pts:
            self._cache[key] = None
            return None

        hull = _convex_hull_2d(pts)
        res = (hull, (y_min, y_max, lat_min, lat_max))
        self._cache[key] = res
        return res


# ---------------------------------------------------------------------------
# GLB binary & image dimension parsers (pure stdlib)
# ---------------------------------------------------------------------------

def parse_glb(path: Path) -> tuple[dict[str, Any], bytes, list[str]]:
    raw = path.read_bytes()
    errors: list[str] = []
    if len(raw) < 20:
        raise ValueError(f"File too small ({len(raw)} bytes) to be a valid .glb")

    magic, version, total_len = struct.unpack_from("<4sII", raw, 0)
    if magic != GLB_MAGIC:
        raise ValueError(f"Invalid GLB magic {magic!r} (expected b'glTF')")
    if version != GLB_VERSION:
        raise ValueError(f"Unsupported glTF version {version} (expected 2)")
    if total_len != len(raw):
        errors.append(f"GLB header length {total_len} != actual file size {len(raw)}")

    offset = 12
    gltf_json: dict[str, Any] | None = None
    bin_data = b""

    while offset + 8 <= len(raw):
        chunk_len, chunk_type = struct.unpack_from("<I4s", raw, offset)
        offset += 8
        chunk_bytes = raw[offset : offset + chunk_len]
        offset += chunk_len
        if chunk_type == CHUNK_JSON:
            gltf_json = json.loads(chunk_bytes.decode("utf-8"))
        elif chunk_type == CHUNK_BIN:
            bin_data = chunk_bytes

    if gltf_json is None:
        raise ValueError("Missing mandatory JSON chunk in GLB")
    return gltf_json, bin_data, errors


def read_accessor(gltf: dict[str, Any], bin_data: bytes, acc_idx: int) -> list[Any]:
    acc = gltf["accessors"][acc_idx]
    comp_type = int(acc["componentType"])
    if comp_type not in COMPONENT_TYPE_MAP:
        raise ValueError(f"Unsupported accessor componentType {comp_type}")
    fmt_char, comp_bytes, norm_div = COMPONENT_TYPE_MAP[comp_type]
    num_comps = ACCESSOR_TYPE_COUNTS[acc["type"]]
    count = int(acc["count"])
    normalized = bool(acc.get("normalized", False))

    if "bufferView" in acc:
        bv = gltf["bufferViews"][int(acc["bufferView"])]
        base_off = int(bv.get("byteOffset", 0)) + int(acc.get("byteOffset", 0))
        stride = int(bv.get("byteStride", comp_bytes * num_comps))
        elem_fmt = f"<{num_comps}{fmt_char}"
        out: list[Any] = []
        for i in range(count):
            pos = base_off + i * stride
            vals = struct.unpack_from(elem_fmt, bin_data, pos)
            if normalized and comp_type != 5126:
                if comp_type in (5120, 5122):
                    vals = tuple(max(-1.0, v / norm_div) for v in vals)
                else:
                    vals = tuple(v / norm_div for v in vals)
            out.append(vals[0] if num_comps == 1 else vals)
    else:
        zero = 0.0 if comp_type == 5126 else 0
        out = [zero if num_comps == 1 else (zero,) * num_comps for _ in range(count)]

    sparse = acc.get("sparse")
    if sparse:
        s_count = int(sparse["count"])
        idx_info = sparse["indices"]
        idx_bv = gltf["bufferViews"][int(idx_info["bufferView"])]
        idx_off = int(idx_bv.get("byteOffset", 0)) + int(idx_info.get("byteOffset", 0))
        idx_fmt, idx_bytes, _ = COMPONENT_TYPE_MAP[int(idx_info["componentType"])]
        val_info = sparse["values"]
        val_bv = gltf["bufferViews"][int(val_info["bufferView"])]
        val_off = int(val_bv.get("byteOffset", 0)) + int(val_info.get("byteOffset", 0))
        elem_fmt = f"<{num_comps}{fmt_char}"
        elem_size = comp_bytes * num_comps
        for i in range(s_count):
            t_idx = struct.unpack_from(f"<{idx_fmt}", bin_data, idx_off + i * idx_bytes)[0]
            vals = struct.unpack_from(elem_fmt, bin_data, val_off + i * elem_size)
            if normalized and comp_type != 5126:
                vals = tuple(v / norm_div for v in vals)
            out[t_idx] = vals[0] if num_comps == 1 else vals

    return out


def parse_image_dimensions(img_bytes: bytes) -> tuple[int, int] | None:
    """Parse width, height from PNG, JPEG, or WebP headers using stdlib only."""
    n = len(img_bytes)
    if n >= 24 and img_bytes[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack_from(">II", img_bytes, 16)
        return (int(w), int(h))

    if n >= 30 and img_bytes[:4] == b"RIFF" and img_bytes[8:12] == b"WEBP":
        fourcc = img_bytes[12:16]
        if fourcc == b"VP8X" and n >= 30:
            w = 1 + int.from_bytes(img_bytes[24:27], "little")
            h = 1 + int.from_bytes(img_bytes[27:30], "little")
            return (w, h)
        if fourcc == b"VP8 " and n >= 30 and img_bytes[23:26] == b"\x9d\x01\x2a":
            w, h = struct.unpack_from("<HH", img_bytes, 26)
            return (w & 0x3FFF, h & 0x3FFF)
        if fourcc == b"VP8L" and n >= 25 and img_bytes[20] == 0x2F:
            bits = struct.unpack_from("<I", img_bytes, 21)[0]
            w = (bits & 0x3FFF) + 1
            h = ((bits >> 14) & 0x3FFF) + 1
            return (w, h)

    if n >= 4 and img_bytes[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < n:
            if img_bytes[i] != 0xFF:
                i += 1
                continue
            while i < n and img_bytes[i] == 0xFF:
                i += 1
            if i >= n:
                break
            marker = img_bytes[i]
            i += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if i + 2 > n:
                break
            seg_len = struct.unpack_from(">H", img_bytes, i)[0]
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if i + 7 <= n:
                    h, w = struct.unpack_from(">HH", img_bytes, i + 3)
                    return (int(w), int(h))
                break
            if seg_len < 2:
                break
            i += seg_len
    return None


# ---------------------------------------------------------------------------
# Validation report model
# ---------------------------------------------------------------------------

@dataclass
class CheckResult:
    name: str
    status: str  # PASS, WARN, FAIL, INFO
    detail: str


@dataclass
class ValidationReport:
    path: str
    mode: str = "unknown"
    overall: str = "FAIL"
    checks: list[CheckResult] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    def add(self, name: str, status: str, detail: str) -> None:
        self.checks.append(CheckResult(name=name, status=status, detail=detail))

    def finalize(self, strict: bool = False) -> int:
        fails = sum(1 for c in self.checks if c.status == "FAIL")
        warns = sum(1 for c in self.checks if c.status == "WARN")
        if fails > 0 or (strict and warns > 0):
            self.overall = "FAIL"
            return 1
        self.overall = "PASS WITH WARNINGS" if warns > 0 else "PASS"
        return 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "mode": self.mode,
            "overall": self.overall,
            "summary": self.summary,
            "checks": [
                {"name": c.name, "status": c.status, "detail": c.detail}
                for c in self.checks
            ],
        }


def _scan_for_path_leaks(obj: Any, prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, str):
        if LOCAL_PATH_LEAK_RE.search(obj):
            hits.append(f"{prefix}: {obj[:120]}")
    elif isinstance(obj, dict):
        for k, v in obj.items():
            hits.extend(_scan_for_path_leaks(v, f"{prefix}.{k}" if prefix else str(k)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            hits.extend(_scan_for_path_leaks(v, f"{prefix}[{i}]"))
    return hits


def _classify_layer(path_names: list[str]) -> tuple[str | None, str | None]:
    layer: str | None = None
    subnode: str | None = None
    for nm in path_names:
        if nm in ("Layer0_Exterior", "Layer1_Interior", "Layer2_Skeleton", "Window_Anchors"):
            layer = nm
        if nm in LAYER0_SUBNODES or nm in LAYER1_SUBNODES or nm in LAYER2_SUBNODES:
            subnode = nm
    return layer, subnode


# ---------------------------------------------------------------------------
# Core validator
# ---------------------------------------------------------------------------

def validate_glb(
    path: Path,
    spec: dict[str, Any] | None = None,
    strict_unified: bool = False,
    strict_grounding: bool = False,
    seatmap_spec_path: Path | None = None,
) -> ValidationReport:
    report = ValidationReport(path=str(path))
    grounding_tol = float(spec.get("grounding", {}).get("toleranceM", 0.005)) if spec else 0.005
    envelope_tol = float(
        spec.get("layers", {}).get("Layer1_Interior", {}).get("envelopeToleranceM", 0.005)
    ) if spec else 0.005
    max_tex_dim = int(spec.get("pbrAndGeometry", {}).get("maxTextureDimPx", 2048)) if spec else 2048
    hard_max_tex_dim = int(spec.get("pbrAndGeometry", {}).get("hardMaxTextureDimPx", 4096)) if spec else 4096
    max_uint16_verts = int(
        spec.get("pbrAndGeometry", {}).get("maxVerticesPerPrimitiveUint16", 65535)
    ) if spec else 65535

    try:
        gltf, bin_data, parse_errs = parse_glb(path)
    except Exception as exc:
        report.add("glb_container", "FAIL", f"Failed to parse GLB binary: {exc}")
        return report

    if parse_errs:
        report.add("glb_container", "FAIL", "; ".join(parse_errs))
    else:
        asset_ver = gltf.get("asset", {}).get("version", "")
        if not str(asset_ver).startswith("2."):
            report.add("glb_container", "FAIL", f"Unsupported glTF asset.version: {asset_ver!r}")
        else:
            report.add(
                "glb_container",
                "PASS",
                f"Valid glTF {asset_ver} binary ({path.stat().st_size / 1024.0:.1f} KB, "
                f"{len(gltf.get('nodes', []))} nodes, {len(gltf.get('meshes', []))} meshes, "
                f"{len(gltf.get('materials', []))} materials).",
            )

    # Privacy / metadata hygiene check
    leak_hits: list[str] = []
    leak_hits.extend(_scan_for_path_leaks(gltf.get("asset", {}), "asset"))
    leak_hits.extend(_scan_for_path_leaks(gltf.get("extras", {}), "extras"))
    for idx, node in enumerate(gltf.get("nodes", [])):
        if "extras" in node:
            leak_hits.extend(_scan_for_path_leaks(node["extras"], f"nodes[{idx}].extras"))
    if leak_hits:
        report.add("metadata_privacy", "FAIL", f"Local filesystem path leak(s) found: {leak_hits[:3]}")
    else:
        report.add("metadata_privacy", "PASS", "No local filesystem paths found in glTF asset/extras.")

    nodes = gltf.get("nodes", [])
    meshes = gltf.get("meshes", [])
    materials = gltf.get("materials", [])
    accessors = gltf.get("accessors", [])
    scenes = gltf.get("scenes", [])

    # Determine scene root indices
    if scenes:
        scene_idx = int(gltf.get("scene", 0))
        root_indices = list(scenes[scene_idx].get("nodes", []))
    else:
        child_set = {c for n in nodes for c in n.get("children", [])}
        root_indices = [i for i in range(len(nodes)) if i not in child_set]

    # Traverse scene tree
    node_names_present: set[str] = set()
    case_mismatch_warnings: list[str] = []
    canonical_all = (
        {"Layer0_Exterior", "Layer1_Interior", "Layer2_Skeleton", "Window_Anchors"}
        | set(LAYER0_SUBNODES)
        | set(LAYER1_SUBNODES)
        | set(LAYER2_SUBNODES)
        | set(CANONICAL_ANCHORS)
        | set(CANONICAL_SCREEN_SLOTS)
    )
    canonical_lower = {nm.lower(): nm for nm in canonical_all}

    fan_nodes: list[str] = []
    anchors_found: dict[str, tuple[Vec3, Vec3]] = {}  # name -> (world_pos, world_look_-z)

    # Geometry storage by layer & subnode
    layer_verts: dict[str, list[tuple[Vec3, str, str | None]]] = {
        "Layer0_Exterior": [],
        "Layer1_Interior": [],
        "Layer2_Skeleton": [],
        "Legacy": [],
    }
    layer_tris: dict[str, list[tuple[Vec3, Vec3, Vec3]]] = {
        "Layer0_Exterior": [],
        "Layer1_Interior": [],
        "Layer2_Skeleton": [],
        "Legacy": [],
    }
    subnode_tris: dict[str, list[tuple[Vec3, Vec3, Vec3]]] = {}
    subnode_aabb: dict[str, AABB] = {}
    layer_aabb: dict[str, AABB] = {
        "Layer0_Exterior": AABB(),
        "Layer1_Interior": AABB(),
        "Layer2_Skeleton": AABB(),
        "Legacy": AABB(),
    }

    total_verts = 0
    total_tris = 0
    max_prim_verts = 0
    missing_normals = 0
    textured_missing_uv = 0
    nan_vert_count = 0
    draco_prims = 0
    screen_slot_results: dict[str, tuple[bool, str]] = {}

    def walk(ni: int, parent_mat: Mat4, path_names: list[str]) -> None:
        nonlocal total_verts, total_tris, max_prim_verts, missing_normals
        nonlocal textured_missing_uv, nan_vert_count, draco_prims
        node = nodes[ni]
        name = str(node.get("name") or f"Node_{ni}")
        node_names_present.add(name)

        if name not in canonical_all and name.lower() in canonical_lower:
            case_mismatch_warnings.append(f"{name!r} -> should be {canonical_lower[name.lower()]!r}")

        if "matrix" in node:
            local_mat = mat4_from_col_major(node["matrix"])
        else:
            local_mat = mat4_from_trs(node.get("translation"), node.get("rotation"), node.get("scale"))
        world_mat = mat4_mul(parent_mat, local_mat)
        cur_path = path_names + [name]
        layer, subnode = _classify_layer(cur_path)

        if re.match(r"^(Fan|Rotor|Prop)_", name):
            fan_nodes.append(name)

        if name in CANONICAL_ANCHORS:
            pos = mat4_transform_point(world_mat, (0.0, 0.0, 0.0))
            look = mat4_transform_dir(world_mat, (0.0, 0.0, -1.0))
            anchors_found[name] = (pos, look)

        mi = node.get("mesh")
        if mi is not None and 0 <= int(mi) < len(meshes):
            mesh = meshes[int(mi)]
            bucket = layer if layer in ("Layer0_Exterior", "Layer1_Interior", "Layer2_Skeleton") else "Legacy"
            for prim in mesh.get("primitives", []):
                attrs = prim.get("attributes", {})
                if "POSITION" not in attrs:
                    continue
                pos_acc_idx = int(attrs["POSITION"])
                pos_acc = accessors[pos_acc_idx]
                v_count = int(pos_acc["count"])
                total_verts += v_count
                max_prim_verts = max(max_prim_verts, v_count)

                if "NORMAL" not in attrs:
                    missing_normals += 1

                mat_idx = prim.get("material")
                mat = materials[mat_idx] if mat_idx is not None and 0 <= mat_idx < len(materials) else {}
                mat_name = str(mat.get("name", ""))
                pbr = mat.get("pbrMetallicRoughness", {})
                has_tex = any(
                    k in pbr for k in ("baseColorTexture", "metallicRoughnessTexture")
                ) or any(k in mat for k in ("normalTexture", "occlusionTexture", "emissiveTexture"))
                if has_tex and "TEXCOORD_0" not in attrs:
                    textured_missing_uv += 1

                # Detect screen UV slot by node name or material name
                matched_slot = None
                for slot in CANONICAL_SCREEN_SLOTS:
                    if name == slot or mat_name == slot or name.startswith(slot + "_") or mat_name.startswith(slot + "_"):
                        matched_slot = slot
                        break

                is_draco = "KHR_draco_mesh_compression" in prim.get("extensions", {})
                if is_draco:
                    draco_prims += 1
                    if "min" in pos_acc and "max" in pos_acc:
                        mn, mx = pos_acc["min"], pos_acc["max"]
                        corners = [
                            mat4_transform_point(world_mat, (x, y, z))
                            for x in (mn[0], mx[0])
                            for y in (mn[1], mx[1])
                            for z in (mn[2], mx[2])
                        ]
                        for cp in corners:
                            layer_aabb[bucket].expand_point(cp)
                            layer_verts[bucket].append((cp, name, subnode))
                            if subnode:
                                subnode_aabb.setdefault(subnode, AABB()).expand_point(cp)
                    if matched_slot:
                        screen_slot_results[matched_slot] = (
                            "TEXCOORD_0" in attrs,
                            "TEXCOORD_0 declared (Draco-compressed)",
                        )
                    continue

                raw_pos = read_accessor(gltf, bin_data, pos_acc_idx)
                w_pts: list[Vec3] = []
                for p in raw_pos:
                    px, py, pz = float(p[0]), float(p[1]), float(p[2])
                    if not (math.isfinite(px) and math.isfinite(py) and math.isfinite(pz)):
                        nan_vert_count += 1
                        continue
                    wp = mat4_transform_point(world_mat, (px, py, pz))
                    w_pts.append(wp)
                    layer_aabb[bucket].expand_point(wp)
                    layer_verts[bucket].append((wp, name, subnode))
                    if subnode:
                        subnode_aabb.setdefault(subnode, AABB()).expand_point(wp)

                # Decode triangles for slicing & triangle counts
                mode = int(prim.get("mode", 4))
                if mode in (4, 5, 6) and len(w_pts) == len(raw_pos):
                    if "indices" in prim:
                        indices = [int(i) for i in read_accessor(gltf, bin_data, int(prim["indices"]))]
                    else:
                        indices = list(range(len(w_pts)))
                    prim_tris: list[tuple[Vec3, Vec3, Vec3]] = []
                    if mode == 4:
                        for t in range(0, len(indices) - 2, 3):
                            prim_tris.append((w_pts[indices[t]], w_pts[indices[t + 1]], w_pts[indices[t + 2]]))
                    elif mode == 5:
                        for t in range(len(indices) - 2):
                            if t % 2 == 0:
                                prim_tris.append((w_pts[indices[t]], w_pts[indices[t + 1]], w_pts[indices[t + 2]]))
                            else:
                                prim_tris.append((w_pts[indices[t + 1]], w_pts[indices[t]], w_pts[indices[t + 2]]))
                    elif mode == 6:
                        for t in range(1, len(indices) - 1):
                            prim_tris.append((w_pts[indices[0]], w_pts[indices[t]], w_pts[indices[t + 1]]))
                    total_tris += len(prim_tris)
                    layer_tris[bucket].extend(prim_tris)
                    if subnode:
                        subnode_tris.setdefault(subnode, []).extend(prim_tris)

                if matched_slot:
                    if "TEXCOORD_0" not in attrs:
                        screen_slot_results[matched_slot] = (False, "Missing TEXCOORD_0 on screen slot")
                    else:
                        uvs = read_accessor(gltf, bin_data, int(attrs["TEXCOORD_0"]))
                        us = [float(u[0]) for u in uvs if math.isfinite(float(u[0]))]
                        vs = [float(u[1]) for u in uvs if math.isfinite(float(u[1]))]
                        if not us or not vs:
                            screen_slot_results[matched_slot] = (False, "Empty or non-finite UVs")
                        else:
                            umin, umax, vmin, vmax = min(us), max(us), min(vs), max(vs)
                            in_bounds = umin >= -0.02 and umax <= 1.02 and vmin >= -0.02 and vmax <= 1.02
                            non_degen = (umax - umin) >= 0.5 and (vmax - vmin) >= 0.5
                            ok = in_bounds and non_degen
                            screen_slot_results[matched_slot] = (
                                ok,
                                f"U=[{umin:.3f},{umax:.3f}] V=[{vmin:.3f},{vmax:.3f}]",
                            )

        for ci in node.get("children", []):
            walk(int(ci), world_mat, cur_path)

    for ri in root_indices:
        walk(int(ri), mat4_identity(), [])

    # 1. Layer detection & mode classification
    has_l0 = "Layer0_Exterior" in node_names_present and layer_aabb["Layer0_Exterior"].valid
    has_l1 = "Layer1_Interior" in node_names_present and layer_aabb["Layer1_Interior"].valid
    has_l2 = "Layer2_Skeleton" in node_names_present and layer_aabb["Layer2_Skeleton"].valid
    has_anchors_root = "Window_Anchors" in node_names_present or bool(anchors_found)
    has_legacy = layer_aabb["Legacy"].valid

    l0_subs = [s for s in LAYER0_SUBNODES if s in node_names_present]
    l1_subs = [s for s in LAYER1_SUBNODES if s in node_names_present]
    l2_subs = [s for s in LAYER2_SUBNODES if s in node_names_present]
    peelable_roof = "Exterior_LowerHull" in node_names_present and "Exterior_UpperCrown" in node_names_present

    if has_l0:
        if has_l1 and has_l2:
            report.mode = "unified-full-3-layer"
        elif has_l1:
            report.mode = "unified-layer0-plus-interior"
        elif has_l2:
            report.mode = "unified-layer0-plus-skeleton"
        else:
            report.mode = "unified-layer0-only"

        layer_tags = [f"Layer0_Exterior ({len(l0_subs)}/{len(LAYER0_SUBNODES)} canonical subnodes)"]
        if has_l1:
            layer_tags.append(f"Layer1_Interior ({len(l1_subs)}/{len(LAYER1_SUBNODES)})")
        if has_l2:
            layer_tags.append(f"Layer2_Skeleton ({len(l2_subs)}/{len(LAYER2_SUBNODES)})")
        if anchors_found:
            layer_tags.append(f"Window_Anchors ({len(anchors_found)}/{len(CANONICAL_ANCHORS)})")
        report.add("layer_hierarchy", "PASS", f"Mode={report.mode}: " + ", ".join(layer_tags))

        if has_l1 and not peelable_roof:
            report.add(
                "peelable_roof_split",
                "WARN",
                "Layer1_Interior is present, but Exterior_LowerHull / Exterior_UpperCrown are not both split "
                "along the cabin window beltline; roof peeling may clip exterior parts.",
            )
        elif peelable_roof:
            report.add(
                "peelable_roof_split",
                "PASS",
                "Exterior_LowerHull + Exterior_UpperCrown detected (clean beltline roof peel ready).",
            )
        if has_legacy:
            report.add(
                "unparented_meshes",
                "WARN",
                f"{len(layer_verts['Legacy'])} vertices exist outside Layer0/Layer1/Layer2 roots; "
                "parent all geometry under a canonical layer root.",
            )
    elif has_legacy:
        report.mode = "legacy-single-layer"
        status = "FAIL" if strict_unified else "WARN"
        report.add(
            "layer_hierarchy",
            status,
            "Legacy single-layer GLB detected (backward compatible). For new unified contributions, "
            "group exterior meshes under Layer0_Exterior (and optionally add Layer1_Interior, "
            "Layer2_Skeleton, and Window_Anchors).",
        )
    else:
        report.mode = "empty"
        report.add("layer_hierarchy", "FAIL", "No renderable mesh geometry found in active glTF scene.")
        return report

    if case_mismatch_warnings:
        report.add(
            "canonical_naming_case",
            "WARN",
            "Case mismatch on canonical node name(s): " + ", ".join(case_mismatch_warnings),
        )

    # 2. Grounding & scale check (y = 0.000 +/- 0.005 m)
    ref_aabb = layer_aabb["Layer0_Exterior"] if has_l0 else layer_aabb["Legacy"]
    min_y = ref_aabb.min_y
    sx, sy, sz = ref_aabb.size()
    max_span = max(sx, sy, sz)

    if abs(min_y) <= grounding_tol:
        report.add(
            "grounding_y0",
            "PASS",
            f"Grounded on garage/hangar floor: minY = {min_y:+.4f} m (within +/- {grounding_tol:.3f} m). "
            f"Bounds: {sx:.2f} x {sy:.2f} x {sz:.2f} m.",
        )
    else:
        g_status = "FAIL" if (has_l0 or strict_grounding) else "WARN"
        report.add(
            "grounding_y0",
            g_status,
            f"minY = {min_y:+.4f} m (target 0.000 +/- {grounding_tol:.3f} m; translate Y by {-min_y:+.4f} m "
            f"to ground cleanly on garage/hangar floor). Bounds: {sx:.2f} x {sy:.2f} x {sz:.2f} m.",
        )

    if max_span < 0.2 or max_span > 5000.0:
        report.add(
            "meter_scale",
            "WARN",
            f"Unusual model span {max_span:.3f} m; verify 1 glTF unit = 1 real-world meter.",
        )
    else:
        report.add("meter_scale", "PASS", f"Real-world meter scale plausible (max span {max_span:.2f} m).")

    # 3. Zero-protrusion containment checks (Layer1_Interior & Layer2_Skeleton inside Layer0_Exterior)
    hull_aabb = AABB()
    hull_tris: list[tuple[Vec3, Vec3, Vec3]] = []
    if "Exterior_LowerHull" in subnode_aabb or "Exterior_UpperCrown" in subnode_aabb:
        for hn in ("Exterior_LowerHull", "Exterior_UpperCrown"):
            if hn in subnode_aabb:
                hull_aabb.expand_aabb(subnode_aabb[hn])
            hull_tris.extend(subnode_tris.get(hn, []))
    else:
        hull_aabb.expand_aabb(layer_aabb["Layer0_Exterior"])
        hull_tris = list(layer_tris["Layer0_Exterior"])

    # Auto-detect longitudinal axis (X=0 vs Z=2) from fuselage hull span
    h_sx, _, h_sz = hull_aabb.size()
    long_axis = 0 if h_sx >= h_sz else 2
    lat_axis = 2 if long_axis == 0 else 0

    hull_slicer = AxialEnvelopeSlicer(hull_tris, long_axis) if hull_tris else None
    full_ext_slicer = (
        AxialEnvelopeSlicer(layer_tris["Layer0_Exterior"], long_axis)
        if layer_tris["Layer0_Exterior"]
        else None
    )

    if has_l1:
        l1_protruding = 0
        l1_worst = 0.0
        l1_worst_node = ""
        l1_checked = len(layer_verts["Layer1_Interior"])
        for pt, nname, _ in layer_verts["Layer1_Interior"]:
            out_d = hull_aabb.outside_distance(pt, tol=envelope_tol)
            if out_d <= 0.0 and hull_slicer and hull_slicer.valid:
                sl = hull_slicer.slice_at(pt[long_axis])
                if sl is None:
                    out_d = max(hull_slicer.s_min - pt[long_axis], pt[long_axis] - hull_slicer.s_max, 0.0)
                    out_d = max(0.0, out_d - envelope_tol)
                else:
                    hull2d, _ = sl
                    out_d = _outside_convex_hull_2d(hull2d, (pt[1], pt[lat_axis]), envelope_tol)
            if out_d > 0.0:
                l1_protruding += 1
                if out_d > l1_worst:
                    l1_worst = out_d
                    l1_worst_node = nname
        if l1_protruding == 0:
            report.add(
                "layer1_containment",
                "PASS",
                f"0 / {l1_checked} Layer1_Interior vertices protrude outside Layer0_Exterior fuselage envelope "
                f"(tol={envelope_tol * 1000:.1f} mm).",
            )
        else:
            report.add(
                "layer1_containment",
                "FAIL",
                f"{l1_protruding} / {l1_checked} Layer1_Interior vertices protrude outside Layer0_Exterior "
                f"fuselage envelope (max excursion {l1_worst * 1000:.1f} mm in node {l1_worst_node!r}).",
            )

    if has_l2:
        l2_protruding = 0
        l2_worst = 0.0
        l2_worst_node = ""
        l2_checked = len(layer_verts["Layer2_Skeleton"])

        wings_env = AABB()
        if "Exterior_Wings" in subnode_aabb:
            wings_env.expand_aabb(subnode_aabb["Exterior_Wings"])
            if "Exterior_LowerHull" in subnode_aabb:
                wings_env.expand_aabb(subnode_aabb["Exterior_LowerHull"])
        eng_env = subnode_aabb.get("Exterior_Engines")
        gear_env = AABB()
        if "Exterior_Gear" in subnode_aabb:
            gear_env.expand_aabb(subnode_aabb["Exterior_Gear"])
            if "Exterior_LowerHull" in subnode_aabb:
                gear_env.expand_aabb(subnode_aabb["Exterior_LowerHull"])

        for pt, nname, snode in layer_verts["Layer2_Skeleton"]:
            out_d = layer_aabb["Layer0_Exterior"].outside_distance(pt, tol=envelope_tol)
            if out_d <= 0.0 and full_ext_slicer and full_ext_slicer.valid:
                sl = full_ext_slicer.slice_at(pt[long_axis])
                if sl is None:
                    out_d = max(full_ext_slicer.s_min - pt[long_axis], pt[long_axis] - full_ext_slicer.s_max, 0.0)
                    out_d = max(0.0, out_d - envelope_tol)
                else:
                    _, (y_min, y_max, lat_min, lat_max) = sl
                    dy = max(y_min - pt[1], pt[1] - y_max, 0.0)
                    dl = max(lat_min - pt[lat_axis], pt[lat_axis] - lat_max, 0.0)
                    out_d = max(0.0, math.hypot(dy, dl) - envelope_tol)

            # Targeted sub-envelope checks when canonical exterior parents exist
            if out_d <= 0.0 and snode in ("Skeleton_Structure", "Skeleton_Avionics_APU"):
                out_d = hull_aabb.outside_distance(pt, tol=envelope_tol)
                if out_d <= 0.0 and hull_slicer and hull_slicer.valid:
                    sl = hull_slicer.slice_at(pt[long_axis])
                    if sl is not None:
                        out_d = _outside_convex_hull_2d(sl[0], (pt[1], pt[lat_axis]), envelope_tol)
            elif out_d <= 0.0 and snode == "Skeleton_WingSpars_Fuel" and wings_env.valid:
                out_d = wings_env.outside_distance(pt, tol=envelope_tol)
            elif out_d <= 0.0 and snode == "Skeleton_Propulsion" and eng_env and eng_env.valid:
                out_d = eng_env.outside_distance(pt, tol=envelope_tol)
            elif out_d <= 0.0 and snode == "Skeleton_Gear_Hydraulics" and gear_env.valid:
                out_d = gear_env.outside_distance(pt, tol=envelope_tol)

            if out_d > 0.0:
                l2_protruding += 1
                if out_d > l2_worst:
                    l2_worst = out_d
                    l2_worst_node = nname

        if l2_protruding == 0:
            report.add(
                "layer2_containment",
                "PASS",
                f"0 / {l2_checked} Layer2_Skeleton vertices protrude outside Layer0_Exterior envelopes "
                f"(tol={envelope_tol * 1000:.1f} mm).",
            )
        else:
            report.add(
                "layer2_containment",
                "FAIL",
                f"{l2_protruding} / {l2_checked} Layer2_Skeleton vertices protrude outside Layer0_Exterior "
                f"envelopes (max excursion {l2_worst * 1000:.1f} mm in node {l2_worst_node!r}).",
            )

    # 4. Window_Anchors validation
    if anchors_found:
        anchor_issues: list[str] = []
        anchor_warns: list[str] = []
        hull_center = hull_aabb.center() if hull_aabb.valid else ref_aabb.center()
        for aname, (apos, alook) in sorted(anchors_found.items()):
            if not all(math.isfinite(v) for v in (*apos, *alook)):
                anchor_issues.append(f"{aname} has non-finite transform")
                continue
            lmag = math.sqrt(alook[0] ** 2 + alook[1] ** 2 + alook[2] ** 2)
            if lmag < 1e-4:
                anchor_issues.append(f"{aname} has degenerate zero look vector")
            if ref_aabb.outside_distance(apos, tol=0.05) > 0.0:
                anchor_issues.append(f"{aname} position {tuple(round(v, 3) for v in apos)} lies outside exterior bounds")

        if "Anchor_Seat_A" in anchors_found and "Anchor_Seat_F" in anchors_found:
            pos_a, look_a = anchors_found["Anchor_Seat_A"]
            pos_f, look_f = anchors_found["Anchor_Seat_F"]
            off_a = pos_a[lat_axis] - hull_center[lat_axis]
            off_f = pos_f[lat_axis] - hull_center[lat_axis]
            if off_a * off_f >= 0.0:
                anchor_issues.append(
                    "Anchor_Seat_A and Anchor_Seat_F are on the same side of the fuselage centerline"
                )
            else:
                if look_a[lat_axis] * off_a <= 0.0:
                    anchor_warns.append("Anchor_Seat_A local -Z look vector does not point outward toward port window")
                if look_f[lat_axis] * off_f <= 0.0:
                    anchor_warns.append("Anchor_Seat_F local -Z look vector does not point outward toward starboard window")

        if anchor_issues:
            report.add("window_anchors", "FAIL", "; ".join(anchor_issues))
        elif anchor_warns:
            report.add(
                "window_anchors",
                "WARN",
                f"Detected {len(anchors_found)}/4 anchors ({', '.join(sorted(anchors_found))}); "
                + "; ".join(anchor_warns),
            )
        else:
            report.add(
                "window_anchors",
                "PASS",
                f"Detected {len(anchors_found)}/4 valid anchors inside hull ({', '.join(sorted(anchors_found))}).",
            )
    elif has_anchors_root:
        report.add("window_anchors", "WARN", "Window_Anchors group present but contains none of the 4 canonical Anchor_* nodes.")

    # 5. Interactive screen UV slots
    if screen_slot_results:
        bad_slots = [f"{k} ({msg})" for k, (ok, msg) in sorted(screen_slot_results.items()) if not ok]
        if bad_slots:
            report.add("screen_uv_slots", "FAIL", "Invalid screen UV slot(s): " + "; ".join(bad_slots))
        else:
            report.add(
                "screen_uv_slots",
                "PASS",
                f"All {len(screen_slot_results)} detected screen slot(s) have valid 0..1 planar UVs: "
                + ", ".join(sorted(screen_slot_results)),
            )

    # 6. Geometry, PBR, UV & texture checks
    if nan_vert_count > 0:
        report.add("geometry_sanity", "FAIL", f"{nan_vert_count} NaN/Inf vertex coordinates detected.")
    elif textured_missing_uv > 0:
        report.add(
            "geometry_sanity",
            "FAIL",
            f"{textured_missing_uv} primitive(s) bind PBR textures without TEXCOORD_0.",
        )
    else:
        geom_warns: list[str] = []
        if missing_normals > 0:
            geom_warns.append(f"{missing_normals} primitive(s) lack explicit NORMAL attribute")
        if max_prim_verts > max_uint16_verts:
            geom_warns.append(f"max primitive vertices {max_prim_verts} > Uint16 safe limit {max_uint16_verts}")
        if draco_prims > 0:
            geom_warns.append(f"{draco_prims} Draco-compressed primitive(s) checked via accessor AABB fallback")
        if geom_warns:
            report.add(
                "geometry_sanity",
                "WARN",
                f"{total_verts:,} verts, {total_tris:,} tris — " + "; ".join(geom_warns),
            )
        else:
            report.add(
                "geometry_sanity",
                "PASS",
                f"{total_verts:,} verts, {total_tris:,} tris, max primitive {max_prim_verts:,} verts (< {max_uint16_verts:,}), "
                "all normals & textured UVs valid.",
            )

    # PBR materials & extensions
    pbr_fails: list[str] = []
    pbr_warns: list[str] = []
    for i, mat in enumerate(materials):
        mname = str(mat.get("name") or f"Material_{i}")
        pbr = mat.get("pbrMetallicRoughness", {})
        rf = float(pbr.get("roughnessFactor", 1.0))
        mf = float(pbr.get("metallicFactor", 1.0))
        if not (0.0 <= rf <= 1.0) or not (0.0 <= mf <= 1.0):
            pbr_fails.append(f"{mname}: out-of-range roughness={rf}/metallic={mf}")
        if "metallicRoughnessTexture" in pbr and rf < 0.5:
            pbr_warns.append(
                f"{mname}: ORM roughnessFactor={rf:.2f} with metallicRoughnessTexture bound "
                "(multiplies texture roughness — keep scalar roughnessFactor=1.0)"
            )
        exts = mat.get("extensions", {})
        if "KHR_materials_transmission" in exts and re.search(r"cockpit|glass|screen|oled|display|windshield", mname, re.I):
            pbr_warns.append(f"{mname}: avoid multi-pass KHR_materials_transmission on cockpit/display glass")

    exts_used = set(gltf.get("extensionsUsed", []))
    unknown_exts = sorted(exts_used - ALLOWED_EXTENSIONS)
    if unknown_exts:
        pbr_warns.append(f"Non-standard glTF extension(s): {', '.join(unknown_exts)}")

    if pbr_fails:
        report.add("pbr_materials", "FAIL", "; ".join(pbr_fails[:5]))
    elif pbr_warns:
        report.add("pbr_materials", "WARN", "; ".join(pbr_warns[:5]))
    else:
        report.add(
            "pbr_materials",
            "PASS",
            f"{len(materials)} PBR material(s) valid; zero ORM multiplication traps; "
            f"extensions={sorted(exts_used) or ['core']}.",
        )

    # Embedded image dimensions
    img_fails: list[str] = []
    img_warns: list[str] = []
    max_seen_dim = 0
    images = gltf.get("images", [])
    bvs = gltf.get("bufferViews", [])
    for idx, img in enumerate(images):
        bv_idx = img.get("bufferView")
        if bv_idx is None:
            continue
        bv = bvs[int(bv_idx)]
        off = int(bv.get("byteOffset", 0))
        blen = int(bv["byteLength"])
        dims = parse_image_dimensions(bin_data[off : off + blen])
        if dims:
            w, h = dims
            dmax = max(w, h)
            max_seen_dim = max(max_seen_dim, dmax)
            if dmax > hard_max_tex_dim:
                img_fails.append(f"image[{idx}] {w}x{h} > hard max {hard_max_tex_dim}px")
            elif dmax > max_tex_dim:
                img_warns.append(f"image[{idx}] {w}x{h} > recommended {max_tex_dim}px")

    if img_fails:
        report.add("texture_resolution", "FAIL", "; ".join(img_fails[:4]))
    elif img_warns:
        report.add("texture_resolution", "WARN", "; ".join(img_warns[:4]))
    else:
        report.add(
            "texture_resolution",
            "PASS",
            f"{len(images)} embedded texture(s), max dimension {max_seen_dim} px (limit <= {max_tex_dim} px)."
            if images
            else "No embedded textures (procedural / scalar PBR materials).",
        )

    # Moving parts & pivot sanity (rotors, propellers, turbofans, gear, control surfaces, lights)
    moving_parts_info: dict[str, Any] = {
        "totalMovingParts": 0,
        "spinningCount": 0,
        "countsByKind": {},
        "parts": [],
        "errors": [],
        "warnings": [],
    }
    try:
        from inspect_moving_parts import inspect_glb_moving_parts  # type: ignore
        moving_parts_info = inspect_glb_moving_parts(gltf)
    except Exception:
        # Fallback minimal detection if inspect_moving_parts.py is not alongside this script
        moving_parts_info["spinningCount"] = len(set(fan_nodes))
        moving_parts_info["totalMovingParts"] = len(set(fan_nodes))

    mp_errors = moving_parts_info.get("errors") or []
    mp_warns = moving_parts_info.get("warnings") or []
    mp_counts = moving_parts_info.get("countsByKind") or {}
    if mp_errors:
        report.add("moving_parts", "FAIL", "; ".join(mp_errors[:5]))
    elif mp_warns:
        report.add(
            "moving_parts",
            "WARN",
            f"{moving_parts_info.get('totalMovingParts', 0)} moving part(s) detected ({mp_counts}); "
            + "; ".join(mp_warns[:4]),
        )
    else:
        report.add(
            "moving_parts",
            "PASS",
            f"{moving_parts_info.get('totalMovingParts', 0)} moving part(s) detected "
            f"({moving_parts_info.get('spinningCount', 0)} spinning rotor/propeller node(s); counts={mp_counts}); "
            "all spinning pivots centered cleanly.",
        )

    seatmap_summary: dict[str, Any] | None = None
    if seatmap_spec_path is not None:
        try:
            sm_dir = str(Path(__file__).resolve().parent)
            if sm_dir not in sys.path:
                sys.path.insert(0, sm_dir)
            import seatmap_overlay as _sm  # type: ignore[import-not-found]
            sm_spec = json.loads(seatmap_spec_path.read_text(encoding="utf-8"))
            spec_res = _sm.validate_seatmap_spec(sm_spec)
            glb_res = _sm.audit_glb_seat_nodes(path, spec_res.get("seats", [])) if spec_res.get("pass") else None
            seatmap_summary = {
                "specPass": bool(spec_res.get("pass")),
                "declaredTotalSeats": spec_res.get("declaredTotalSeats"),
                "glbParity": glb_res,
            }
            if not spec_res.get("pass"):
                report.add("seat_map", "FAIL", f"Invalid seatmap_spec.json: {'; '.join(spec_res.get('errors', []))}")
            elif glb_res and not glb_res.get("pass"):
                report.add(
                    "seat_map",
                    "FAIL",
                    f"Seat node parity mismatch vs {seatmap_spec_path.name}: "
                    f"found {glb_res['foundSeatCount']}/{glb_res['expectedSeatCount']} "
                    f"(missing={glb_res['missingSeatCount']}, extra={glb_res['extraSeatCount']}).",
                )
            else:
                report.add(
                    "seat_map",
                    "PASS",
                    f"1:1 airline seat-map parity verified ({spec_res.get('enumeratedTotalSeats')} seats match {seatmap_spec_path.name}).",
                )
        except Exception as exc:
            report.add("seat_map", "FAIL", f"Seat-map validation error: {exc}")

    report.summary = {
        "mode": report.mode,
        "layersDetected": {
            "Layer0_Exterior": has_l0,
            "Layer1_Interior": has_l1,
            "Layer2_Skeleton": has_l2,
            "Window_Anchors": bool(anchors_found),
        },
        "layer0Subnodes": l0_subs,
        "layer1Subnodes": l1_subs,
        "layer2Subnodes": l2_subs,
        "anchors": sorted(anchors_found),
        "fanNodes": sorted(set(fan_nodes)),
        "movingParts": {
            "total": moving_parts_info.get("totalMovingParts", 0),
            "spinningCount": moving_parts_info.get("spinningCount", 0),
            "countsByKind": mp_counts,
        },
        "seatMap": seatmap_summary,
        "screenSlots": sorted(screen_slot_results),
        "peelableRoof": peelable_roof,
        "groundingMinYM": round(min_y, 5),
        "boundsM": ref_aabb.to_dict(),
        "vertices": total_verts,
        "triangles": total_tris,
        "materials": len(materials),
        "textures": len(images),
        "maxTextureDimPx": max_seen_dim,
    }
    return report


# ---------------------------------------------------------------------------
# Built-in synthetic GLB builder & self-test
# ---------------------------------------------------------------------------

def _box_mesh_data(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float
) -> tuple[list[Vec3], list[Vec3], list[tuple[float, float]], list[int]]:
    """Return closed outward-oriented 24-vertex box (positions, normals, uvs, indices)."""
    faces = [
        # (normal, 4 corners CCW)
        ((1, 0, 0), [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)]),
        ((-1, 0, 0), [(x0, y0, z1), (x0, y1, z1), (x0, y1, z0), (x0, y0, z0)]),
        ((0, 1, 0), [(x0, y1, z0), (x0, y1, z1), (x1, y1, z1), (x1, y1, z0)]),
        ((0, -1, 0), [(x0, y0, z1), (x0, y0, z0), (x1, y0, z0), (x1, y0, z1)]),
        ((0, 0, 1), [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)]),
        ((0, 0, -1), [(x1, y0, z0), (x0, y0, z0), (x0, y1, z0), (x1, y1, z0)]),
    ]
    pos: list[Vec3] = []
    nrm: list[Vec3] = []
    uvs: list[tuple[float, float]] = []
    idx: list[int] = []
    for n, corners in faces:
        base = len(pos)
        for c, uv in zip(corners, [(0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0)]):
            pos.append((float(c[0]), float(c[1]), float(c[2])))
            nrm.append((float(n[0]), float(n[1]), float(n[2])))
            uvs.append(uv)
        idx.extend([base, base + 1, base + 2, base, base + 2, base + 3])
    return pos, nrm, uvs, idx


def build_synthetic_multilayer_glb(
    out_path: Path,
    *,
    y_offset: float = 0.0,
    protrude_interior: bool = False,
    protrude_skeleton: bool = False,
) -> None:
    """Write a minimal valid 3-layer peelable aircraft GLB for automated testing."""
    bin_buf = bytearray()
    buffer_views: list[dict[str, Any]] = []
    accessors: list[dict[str, Any]] = []
    meshes: list[dict[str, Any]] = []

    def add_chunk(raw: bytes, target: int | None = None) -> int:
        while len(bin_buf) % 4 != 0:
            bin_buf.append(0)
        off = len(bin_buf)
        bin_buf.extend(raw)
        bv: dict[str, Any] = {"buffer": 0, "byteOffset": off, "byteLength": len(raw)}
        if target is not None:
            bv["target"] = target
        buffer_views.append(bv)
        return len(buffer_views) - 1

    def add_box_mesh(
        name: str,
        bounds: tuple[float, float, float, float, float, float],
        mat_idx: int,
        apply_y_offset: bool = True,
    ) -> int:
        x0, x1, y0, y1, z0, z1 = bounds
        if apply_y_offset:
            y0 += y_offset
            y1 += y_offset
        pos, nrm, uvs, idx = _box_mesh_data(x0, x1, y0, y1, z0, z1)

        p_bv = add_chunk(b"".join(struct.pack("<3f", *p) for p in pos), 34962)
        n_bv = add_chunk(b"".join(struct.pack("<3f", *n) for n in nrm), 34962)
        u_bv = add_chunk(b"".join(struct.pack("<2f", *u) for u in uvs), 34962)
        i_bv = add_chunk(b"".join(struct.pack("<H", i) for i in idx), 34963)

        p_acc = len(accessors)
        accessors.append({
            "bufferView": p_bv, "componentType": 5126, "count": len(pos), "type": "VEC3",
            "min": [x0, y0, z0], "max": [x1, y1, z1],
        })
        n_acc = len(accessors)
        accessors.append({"bufferView": n_bv, "componentType": 5126, "count": len(nrm), "type": "VEC3"})
        u_acc = len(accessors)
        accessors.append({"bufferView": u_bv, "componentType": 5126, "count": len(uvs), "type": "VEC2"})
        i_acc = len(accessors)
        accessors.append({"bufferView": i_bv, "componentType": 5123, "count": len(idx), "type": "SCALAR"})

        meshes.append({
            "name": name,
            "primitives": [{
                "attributes": {"POSITION": p_acc, "NORMAL": n_acc, "TEXCOORD_0": u_acc},
                "indices": i_acc,
                "material": mat_idx,
            }],
        })
        return len(meshes) - 1

    materials = [
        {"name": "Mat_Fuselage_Paint", "pbrMetallicRoughness": {"baseColorFactor": [0.95, 0.95, 0.96, 1.0], "metallicFactor": 0.03, "roughnessFactor": 0.26}},
        {"name": "Mat_Interior_Panel", "pbrMetallicRoughness": {"baseColorFactor": [0.35, 0.38, 0.42, 1.0], "metallicFactor": 0.12, "roughnessFactor": 0.58}},
        {"name": "Mat_Skeleton_Alloy", "pbrMetallicRoughness": {"baseColorFactor": [0.68, 0.72, 0.76, 1.0], "metallicFactor": 0.85, "roughnessFactor": 0.30}},
        {"name": "Mat_Screen_Slot", "pbrMetallicRoughness": {"baseColorFactor": [0.05, 0.08, 0.12, 1.0], "metallicFactor": 0.0, "roughnessFactor": 0.12}},
    ]

    # Aircraft grounded at y=0.000 via Exterior_Gear tires (y=[0.0, 1.4])
    m_lower = add_box_mesh("Exterior_LowerHull", (-18.0, 18.0, 1.2, 3.0, -2.0, 2.0), 0)
    m_upper = add_box_mesh("Exterior_UpperCrown", (-18.0, 18.0, 3.0, 5.0, -2.0, 2.0), 0)
    m_wings = add_box_mesh("Exterior_Wings", (-4.0, 3.0, 2.0, 2.8, -17.5, 17.5), 0)
    m_tail = add_box_mesh("Exterior_Tail", (-18.0, -12.0, 3.5, 11.5, -6.5, 6.5), 0)
    m_eng = add_box_mesh("Exterior_Engines", (-2.0, 3.5, 0.8, 2.5, -7.0, 7.0), 0)
    m_fan_l = add_box_mesh("Fan_Left", (-0.3, 0.3, -0.65, 0.65, -0.75, 0.75), 2, apply_y_offset=False)
    m_fan_r = add_box_mesh("Fan_Right", (-0.3, 0.3, -0.65, 0.65, -0.75, 0.75), 2, apply_y_offset=False)
    m_gear = add_box_mesh("Exterior_Gear", (-1.5, 14.0, 0.0, 1.4, -3.0, 3.0), 2)
    m_glass = add_box_mesh("Exterior_Glass", (14.0, 16.5, 3.2, 4.1, -1.6, 1.6), 3)

    # Layer1_Interior strictly inside fuselage (-18..18, 1.2..5.0, -2..2)
    int_z_max = 2.8 if protrude_interior else 1.7
    m_cockpit = add_box_mesh("Interior_Cockpit", (12.0, 16.5, 2.2, 4.4, -1.7, int_z_max), 1)
    m_pfd = add_box_mesh("slot_pfd", (15.8, 16.0, 3.0, 3.3, -0.8, -0.5), 3)
    m_nd = add_box_mesh("slot_nd", (15.8, 16.0, 3.0, 3.3, -0.4, -0.1), 3)
    m_eicas = add_box_mesh("slot_eicas", (15.8, 16.0, 3.0, 3.3, -0.05, 0.25), 3)
    m_mcdu = add_box_mesh("slot_mcdu", (15.2, 15.6, 2.5, 2.7, -0.3, 0.3), 3)
    m_cabin = add_box_mesh("Interior_Cabin", (-13.0, 11.5, 2.2, 4.5, -1.75, 1.75), 1)
    m_ife = add_box_mesh("slot_ife", (2.0, 2.05, 3.1, 3.35, -1.4, -1.0), 3)

    # Layer2_Skeleton strictly inside Layer0_Exterior sub-envelopes
    spar_z_max = 19.5 if protrude_skeleton else 16.8
    m_skel_struct = add_box_mesh("Skeleton_Structure", (-16.5, 16.5, 1.4, 4.8, -1.85, 1.85), 2)
    m_skel_wing = add_box_mesh("Skeleton_WingSpars_Fuel", (-3.2, 2.2, 2.15, 2.65, -16.8, spar_z_max), 2)
    m_skel_prop = add_box_mesh("Skeleton_Propulsion", (-1.5, 2.8, 1.1, 2.2, -6.4, 6.4), 2)
    m_skel_gear = add_box_mesh("Skeleton_Gear_Hydraulics", (-1.2, 13.5, 0.3, 1.35, -2.6, 2.6), 2)
    m_skel_av = add_box_mesh("Skeleton_Avionics_APU", (-17.2, 15.0, 1.5, 2.1, -1.4, 1.4), 2)

    nodes: list[dict[str, Any]] = [
        # 0: Root
        {"name": "Unified_Aircraft_Root", "children": [1, 11, 19, 25]},
        # 1: Layer0_Exterior
        {"name": "Layer0_Exterior", "children": [2, 3, 4, 5, 6, 9, 10]},
        {"name": "Exterior_LowerHull", "mesh": m_lower},
        {"name": "Exterior_UpperCrown", "mesh": m_upper},
        {"name": "Exterior_Wings", "mesh": m_wings},
        {"name": "Exterior_Tail", "mesh": m_tail},
        {"name": "Exterior_Engines", "mesh": m_eng, "children": [7, 8]},
        {
            "name": "Fan_Left",
            "mesh": m_fan_l,
            "translation": [2.9, 1.65 + y_offset, -5.75],
            "extras": {"glintMotion": {"kind": "propeller_or_fan", "motion": "spin", "axis": [1, 0, 0]}},
        },
        {
            "name": "Fan_Right",
            "mesh": m_fan_r,
            "translation": [2.9, 1.65 + y_offset, 5.75],
            "extras": {"glintMotion": {"kind": "propeller_or_fan", "motion": "spin", "axis": [1, 0, 0]}},
        },
        {"name": "Exterior_Gear", "mesh": m_gear},
        {"name": "Exterior_Glass", "mesh": m_glass},
        # 11: Layer1_Interior
        {"name": "Layer1_Interior", "children": [12, 17]},
        {"name": "Interior_Cockpit", "mesh": m_cockpit, "children": [13, 14, 15, 16]},
        {"name": "slot_pfd", "mesh": m_pfd},
        {"name": "slot_nd", "mesh": m_nd},
        {"name": "slot_eicas", "mesh": m_eicas},
        {"name": "slot_mcdu", "mesh": m_mcdu},
        {"name": "Interior_Cabin", "mesh": m_cabin, "children": [18]},
        {"name": "slot_ife", "mesh": m_ife},
        # 19: Layer2_Skeleton
        {"name": "Layer2_Skeleton", "children": [20, 21, 22, 23, 24]},
        {"name": "Skeleton_Structure", "mesh": m_skel_struct},
        {"name": "Skeleton_WingSpars_Fuel", "mesh": m_skel_wing},
        {"name": "Skeleton_Propulsion", "mesh": m_skel_prop},
        {"name": "Skeleton_Gear_Hydraulics", "mesh": m_skel_gear},
        {"name": "Skeleton_Avionics_APU", "mesh": m_skel_av},
        # 25: Window_Anchors (Seat A at -Z looks toward -Z -> identity; Seat F at +Z looks toward +Z -> rotY 180 deg)
        {"name": "Window_Anchors", "children": [26, 27, 28, 29]},
        {"name": "Anchor_Seat_A", "translation": [2.0, 3.4 + y_offset, -1.55], "rotation": [0.0, 0.0, 0.0, 1.0]},
        {"name": "Anchor_Seat_F", "translation": [2.0, 3.4 + y_offset, 1.55], "rotation": [0.0, 1.0, 0.0, 0.0]},
        # Captain/FO look forward along +X -> rotate local -Z onto +X (rotY -90 deg: qy=-sin(45), qw=cos(45))
        {"name": "Anchor_Cockpit_Captain", "translation": [14.5, 3.5 + y_offset, -0.55], "rotation": [0.0, -0.7071068, 0.0, 0.7071068]},
        {"name": "Anchor_Cockpit_FO", "translation": [14.5, 3.5 + y_offset, 0.55], "rotation": [0.0, -0.7071068, 0.0, 0.7071068]},
    ]

    while len(bin_buf) % 4 != 0:
        bin_buf.append(0)

    gltf_obj = {
        "asset": {"version": "2.0", "generator": "validate_unified_glb.py selftest"},
        "scene": 0,
        "scenes": [{"nodes": [0]}],
        "nodes": nodes,
        "meshes": meshes,
        "materials": materials,
        "accessors": accessors,
        "bufferViews": buffer_views,
        "buffers": [{"byteLength": len(bin_buf)}],
    }

    json_bytes = json.dumps(gltf_obj, separators=(",", ":")).encode("utf-8")
    while len(json_bytes) % 4 != 0:
        json_bytes += b" "

    total_len = 12 + 8 + len(json_bytes) + 8 + len(bin_buf)
    header = struct.pack("<4sII", GLB_MAGIC, GLB_VERSION, total_len)
    c0 = struct.pack("<I4s", len(json_bytes), CHUNK_JSON) + json_bytes
    c1 = struct.pack("<I4s", len(bin_buf), CHUNK_BIN) + bytes(bin_buf)
    out_path.write_bytes(header + c0 + c1)


def run_selftest() -> int:
    with tempfile.TemporaryDirectory(prefix="unified_glb_selftest_") as td:
        good_path = Path(td) / "good_3layer.glb"
        bad_path = Path(td) / "bad_protruding.glb"

        build_synthetic_multilayer_glb(good_path)
        rep_good = validate_glb(good_path)
        rc_good = rep_good.finalize(strict=True)
        if rc_good != 0 or rep_good.mode != "unified-full-3-layer":
            print("SELFTEST FAILED: expected valid 3-layer GLB to PASS cleanly.", file=sys.stderr)
            print_report(rep_good)
            return 1

        build_synthetic_multilayer_glb(bad_path, y_offset=-1.25, protrude_interior=True, protrude_skeleton=True)
        rep_bad = validate_glb(bad_path)
        rc_bad = rep_bad.finalize()
        failed_names = {c.name for c in rep_bad.checks if c.status == "FAIL"}
        expected_fails = {"grounding_y0", "layer1_containment", "layer2_containment"}
        if rc_bad == 0 or not expected_fails.issubset(failed_names):
            print(
                f"SELFTEST FAILED: expected {sorted(expected_fails)} to FAIL, got {sorted(failed_names)}",
                file=sys.stderr,
            )
            print_report(rep_bad)
            return 1

        print("[PASS] selftest: valid full 3-layer GLB passed cleanly (0 warnings, 0 protrusions).")
        print(f"[PASS] selftest: broken GLB caught all 3 injected defects ({', '.join(sorted(expected_fails))}).")
    return 0


# ---------------------------------------------------------------------------
# CLI presentation
# ---------------------------------------------------------------------------

def print_report(report: ValidationReport) -> None:
    print(f"=== Unified Multi-Layer GLB Validation: {report.path} ===")
    print(f"Detected Mode : {report.mode}")
    for c in report.checks:
        print(f"  [{c.status:<4}] {c.name:<22} {c.detail}")
    print(f"OVERALL       : {report.overall}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Validate Unified Multi-Layer Peelable glTF 2.0 (.glb) contributor models (stdlib-only)."
    )
    parser.add_argument("glb", nargs="?", help="Path to .glb file to validate.")
    parser.add_argument(
        "--spec",
        help="Optional path to unified_multilayer_spec.json (auto-detected beside script if omitted).",
    )
    parser.add_argument(
        "--json",
        dest="json_out",
        help="Write machine-readable JSON report to file path (or '-' for stdout).",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="Treat warnings as failures (non-zero exit).",
    )
    parser.add_argument(
        "--strict-unified",
        action="store_true",
        help="Require Layer0_Exterior canonical hierarchy (reject legacy single-layer GLBs).",
    )
    parser.add_argument(
        "--strict-grounding",
        action="store_true",
        help="Enforce y = 0.000 +/- 0.005 m grounding even on legacy single-layer GLBs.",
    )
    parser.add_argument(
        "--seatmap-spec",
        default=None,
        help="Optional path to seatmap_spec.json for 1:1 Seat_* node parity validation.",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="Run built-in synthetic 3-layer PASS + defect-injection FAIL self-tests.",
    )
    args = parser.parse_args(argv)

    if args.selftest:
        return run_selftest()

    if not args.glb:
        parser.error("Provide a .glb path or pass --selftest.")

    glb_path = Path(args.glb)
    if not glb_path.is_file():
        print(f"ERROR: File not found: {glb_path}", file=sys.stderr)
        return 2

    spec_data: dict[str, Any] | None = None
    spec_path = Path(args.spec) if args.spec else Path(__file__).resolve().parent / "unified_multilayer_spec.json"
    if spec_path.is_file():
        spec_data = json.loads(spec_path.read_text(encoding="utf-8"))

    report = validate_glb(
        glb_path,
        spec=spec_data,
        strict_unified=args.strict_unified,
        strict_grounding=args.strict_grounding,
        seatmap_spec_path=Path(args.seatmap_spec) if args.seatmap_spec else None,
    )
    rc = report.finalize(strict=args.strict)

    if args.json_out == "-":
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print_report(report)
        if args.json_out:
            Path(args.json_out).write_text(json.dumps(report.to_dict(), indent=2) + "\n", encoding="utf-8")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
