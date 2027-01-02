"""Make the small 3D models used by the guided shop (models/guide/*.glb) from the full CLO exports in 3d/.

Keeps only the cloth, renames every part to the color zone customers pick, and drops textures, zipper teeth and stitching.
Run from the repo root: python3 tools/storefront/guide_models.py
"""
import array
import json
import struct
from pathlib import Path

SUIT = ["sleeves", "sleeves", "back", "front", "front", "back", "collar", "collar", "legs-front", "legs-back", "legs-front", "legs-back", "zipper", "zipper"]
SUIT_W = ["sleeves", "front", "front", "back", "back", "sleeves", "collar", "collar", "legs-front", "legs-front", "legs-back", "legs-back", "zipper", "zipper"]
JACKET = ["sleeves", "sleeves", "back", "front", "front", "back", "waistband", "waistband", "zipper", "zipper", "collar", "collar"]
JACKET_W = ["sleeves", "front", "front", "back", "back", "sleeves", "zipper", "zipper", "waistband", "waistband", "collar", "collar"]
JOBS = {
    "suit-mens": ("3d/clo/male-jumpsuit/MaleJumpSuit.glb", SUIT),
    "suit-womens": ("3d/clo/female-jumpsuit/FemaleJumpSuit.glb", SUIT_W),
    "jacket-mens": ("3d/clo/male-jacket/MaleJacket.glb", JACKET),
    "jacket-womens": ("3d/clo/female-jacket/FemaleJacket.glb", JACKET_W),
    "pants-mens": ("3d/clo/male-pants/MalePant.glb", ["legs-front", "legs-back", "legs-back", "legs-front", "waistband", "waistband", "zipper", "zipper"]),
    "shirt-long": ("3d/clo/male-jersey-blunt-collar/MaleJersey-BluntCollar.glb", ["back", "sleeves", "sleeves", "front", "collar", "collar"]),
    "shirt-short": ("3d/screenprint/tee.glb", ["tee-body", "collar"]),
}
COMP = {5121: ("B", 1), 5123: ("H", 2), 5125: ("I", 4), 5126: ("f", 4)}
WIDTH = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}


def load(path):
    raw = Path(path).read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    return json.loads(raw[20:20 + n]), raw[28 + n:]


def read(doc, blob, idx):
    a = doc["accessors"][idx]
    v = doc["bufferViews"][a["bufferView"]]
    code, size = COMP[a["componentType"]]
    w = WIDTH[a["type"]]
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    stride = v.get("byteStride") or size * w
    return [struct.unpack_from(f"<{w}{code}", blob, start + i * stride) for i in range(a["count"])]


def world(doc, mesh_index):
    """Translation and uniform scale only: that is all these exports use. Anything else stops the run."""
    def holds(i):
        nd = doc["nodes"][i]
        return nd.get("mesh") == mesh_index or any(holds(c) for c in nd.get("children", []))

    def walk(i, t, s):
        nd = doc["nodes"][i]
        if not holds(i):
            return None
        assert "matrix" not in nd and nd.get("rotation", [0, 0, 0, 1])[3] > 0.9999, "rotated node"
        sc = nd.get("scale", [1, 1, 1])
        assert max(sc) - min(sc) < 1e-6
        t = [t[k] + s * nd.get("translation", [0, 0, 0])[k] for k in range(3)]
        s *= sc[0]
        if nd.get("mesh") == mesh_index:
            return t, s
        for c in nd.get("children", []):
            r = walk(c, t, s)
            if r:
                return r
        return None
    for root in doc["scenes"][doc.get("scene", 0)]["nodes"]:
        r = walk(root, [0, 0, 0], 1)
        if r:
            return r
    return [0, 0, 0], 1


def tee_zone(c):
    x, y, z = c
    if armhole(c) > 0 and y > 0.34:
        return "sleeves"
    return "front" if z >= 0 else "back"


def armhole(p):
    """Above zero on the sleeve side of a straight armhole line."""
    return abs(p[0]) - (0.205 + max(0.0, 0.66 - p[1]) * 0.06)


def cut(tris, side):
    """Split triangles along side(p) = 0 so the color edge is a clean line. tris: [(pos, normal) * 3]."""
    out = []
    for t in tris:
        v = [side(p) for p, _ in t]
        if min(v) >= 0 or max(v) <= 0:
            out.append(t)
            continue
        k = next(i for i in range(3) if (v[i] > 0) != (v[i - 1] > 0) and (v[i] > 0) != (v[(i + 1) % 3] > 0))
        a, b, c = t[k], t[(k + 1) % 3], t[(k + 2) % 3]
        va, vb, vc = v[k], v[(k + 1) % 3], v[(k + 2) % 3]
        mix = lambda p, q, f: tuple([m + (n - m) * f for m, n in zip(p[j], q[j])] for j in range(2))
        ab, ac = mix(a, b, va / (va - vb)), mix(a, c, va / (va - vc))
        out += [[a, ab, ac], [ab, b, c], [ab, c, ac]]
    return out


def convert(name, src, zones):
    doc, blob = load(src)
    meshes = [(i, m) for i, m in enumerate(doc["meshes"]) if m.get("name") == "Cloth_mesh"] or list(enumerate(doc["meshes"]))
    parts, k = {}, 0
    for mi, mesh in meshes:
        t, s = world(doc, mi)
        for p in mesh["primitives"]:
            pos = [[c * s + t[j] for j, c in enumerate(v)] for v in read(doc, blob, p["attributes"]["POSITION"])]
            nor = read(doc, blob, p["attributes"]["NORMAL"])
            idx = [i[0] for i in read(doc, blob, p["indices"])] if "indices" in p else list(range(len(pos)))
            zone = zones[k]
            k += 1
            if zone == "tee-body":
                tris = [[(pos[i], nor[i]) for i in idx[a:a + 3]] for a in range(0, len(idx), 3)]
                tris = cut(cut(tris, armhole), lambda p: p[2])
                seen, pos, nor, idx = {}, [], [], []
                for tri in tris:
                    for p_, n_ in tri:
                        key = tuple(round(c, 6) for c in (*p_, *n_))
                        if key not in seen:
                            seen[key] = len(pos)
                            pos.append(list(p_))
                            nor.append(tuple(n_))
                        idx.append(seen[key])
            for a in range(0, len(idx), 3):
                tri = idx[a:a + 3]
                z = zone if zone != "tee-body" else tee_zone([sum(pos[i][j] for i in tri) / 3 for j in range(3)])
                part = parts.setdefault(z, {"map": {}, "p": array.array("f"), "n": array.array("f"), "i": array.array("I")})
                for i in tri:
                    key = (k, i)
                    if key not in part["map"]:
                        part["map"][key] = len(part["map"])
                        part["p"].extend(pos[i])
                        part["n"].extend(nor[i])
                    part["i"].append(part["map"][key])
    assert k == len(zones), (name, k, len(zones))
    out, views, acc, prims, mats = bytearray(), [], [], [], []

    def put(arr, target, **a):
        views.append({"buffer": 0, "byteOffset": len(out), "byteLength": len(arr) * 4, "target": target})
        out.extend(arr.tobytes())
        acc.append({"bufferView": len(views) - 1, **a})
        return len(acc) - 1

    for zone, part in parts.items():
        n = len(part["map"])
        P = part["p"]
        mats.append({"name": zone, "doubleSided": True, "pbrMetallicRoughness": {"metallicFactor": 0, "roughnessFactor": 0.85}})
        prims.append({"material": len(mats) - 1, "attributes": {
            "POSITION": put(P, 34962, componentType=5126, count=n, type="VEC3", min=[min(P[j::3]) for j in range(3)], max=[max(P[j::3]) for j in range(3)]),
            "NORMAL": put(part["n"], 34962, componentType=5126, count=n, type="VEC3")},
            "indices": put(part["i"], 34963, componentType=5125, count=len(part["i"]), type="SCALAR")})
    js = json.dumps({"asset": {"version": "2.0", "generator": "Hoodoo AK guide_models.py"}, "scene": 0, "scenes": [{"nodes": [0]}],
                     "nodes": [{"mesh": 0, "name": name}], "meshes": [{"name": name, "primitives": prims}], "materials": mats,
                     "accessors": acc, "bufferViews": views, "buffers": [{"byteLength": len(out)}]}, separators=(",", ":")).encode()
    js += b" " * (-len(js) % 4)
    total = 28 + len(js) + len(out)
    Path(f"models/guide/{name}.glb").write_bytes(struct.pack("<4sII", b"glTF", 2, total) + struct.pack("<I4s", len(js), b"JSON") + js + struct.pack("<I4s", len(out), b"BIN\0") + out)
    print(name, total // 1024, "KB", sorted(parts))


if __name__ == "__main__":
    for job, (path, z) in JOBS.items():
        convert(job, path, z)
