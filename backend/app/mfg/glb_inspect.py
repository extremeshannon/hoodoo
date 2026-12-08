"""Lightweight GLB JSON inspection (no external glTF dependency)."""

from __future__ import annotations

import json
import struct
from typing import Any


class GlbInspectError(ValueError):
    pass


def _json_chunk(data: bytes) -> dict[str, Any]:
    if len(data) < 12 or data[:4] != b"glTF":
        raise GlbInspectError("Not a GLB file")
    version = struct.unpack("<I", data[4:8])[0]
    if version != 2:
        raise GlbInspectError("Only glTF 2.0 GLB is supported")
    offset = 12
    parsed: dict[str, Any] | None = None
    while offset + 8 <= len(data):
        length, chunk_type = struct.unpack("<I4s", data[offset : offset + 8])
        offset += 8
        chunk = data[offset : offset + length]
        offset += length
        if chunk_type == b"JSON":
            parsed = json.loads(chunk.decode("utf-8"))
            break
    if not isinstance(parsed, dict):
        raise GlbInspectError("GLB has no JSON chunk")
    return parsed


def inspect_glb(data: bytes) -> dict[str, Any]:
    doc = _json_chunk(data)
    materials = [
        {"index": i, "name": (item.get("name") or f"material_{i}")}
        for i, item in enumerate(doc.get("materials") or [])
    ]
    meshes = []
    for i, mesh in enumerate(doc.get("meshes") or []):
        prims = mesh.get("primitives") or []
        mat_indices = [p.get("material") for p in prims if isinstance(p, dict)]
        meshes.append({
            "index": i,
            "name": mesh.get("name") or f"mesh_{i}",
            "material_indices": mat_indices,
            "material_names": [
                materials[m]["name"] for m in mat_indices if isinstance(m, int) and 0 <= m < len(materials)
            ],
        })
    nodes = [
        {"index": i, "name": item.get("name") or f"node_{i}", "mesh": item.get("mesh")}
        for i, item in enumerate(doc.get("nodes") or [])
    ]
    return {
        "materials": materials,
        "meshes": meshes,
        "nodes": nodes,
        "generator": (doc.get("asset") or {}).get("generator"),
    }