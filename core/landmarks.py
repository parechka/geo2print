"""glb-модели (Draco) Яндекса: чтение и привязка матрицей из тайла (слой model_a)."""
from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np


def _node_matrix(n):
    if "matrix" in n:
        return np.array(n["matrix"], float).reshape(4, 4).T
    M = np.eye(4)
    if "scale" in n:
        M = np.diag(list(n["scale"]) + [1.0]) @ M
    if "rotation" in n:
        x, y, z, w = n["rotation"]
        Rm = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                       [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                       [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])
        R4 = np.eye(4)
        R4[:3, :3] = Rm
        M = R4 @ M
    if "translation" in n:
        T = np.eye(4)
        T[:3, 3] = n["translation"]
        M = T @ M
    return M


def load_glb(path: Path):
    import DracoPy
    b = Path(path).read_bytes()
    magic, ver, ln = struct.unpack("<4sII", b[:12])
    if magic != b"glTF":
        raise ValueError("not glb")
    i, js, binc = 12, None, b""
    while i < len(b):
        cl, ct = struct.unpack("<II", b[i:i + 8])
        data = b[i + 8:i + 8 + cl]
        if ct == 0x4E4F534A:
            js = json.loads(data)
        elif ct == 0x004E4942:
            binc = data
        i += 8 + cl
    bvs = js["bufferViews"]

    def bview(k):
        bv = bvs[k]
        o = bv.get("byteOffset", 0)
        return binc[o:o + bv["byteLength"]]

    def accessor(k):
        a = js["accessors"][k]
        comp = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}[a["componentType"]]
        nc = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[a["type"]]
        arr = np.frombuffer(bview(a["bufferView"]), dtype="<" + comp, count=a["count"] * nc,
                            offset=a.get("byteOffset", 0))
        return arr.reshape(a["count"], nc) if nc > 1 else arr

    def mesh_geom(mi):
        Vs, Fs, base = [], [], 0
        for pr in js["meshes"][mi]["primitives"]:
            ext = pr.get("extensions", {}).get("KHR_draco_mesh_compression")
            if ext:
                d = DracoPy.decode(bview(ext["bufferView"]))
                V = np.asarray(d.points, float).reshape(-1, 3)
                F = np.asarray(d.faces, np.int64).reshape(-1, 3)
            else:
                V = accessor(pr["attributes"]["POSITION"]).astype(float)
                F = accessor(pr["indices"]).astype(np.int64).reshape(-1, 3) if "indices" in pr \
                    else np.arange(len(V)).reshape(-1, 3)
            Vs.append(V)
            Fs.append(F + base)
            base += len(V)
        return np.concatenate(Vs), np.concatenate(Fs)

    allV, allF = [], []
    cnt = [0]

    def walk(ni, M):
        n = js["nodes"][ni]
        M2 = M @ _node_matrix(n)
        if "mesh" in n:
            V, F = mesh_geom(n["mesh"])
            Vh = np.column_stack([V, np.ones(len(V))]) @ M2.T
            allV.append(Vh[:, :3])
            allF.append(F + cnt[0])
            cnt[0] += len(V)
        for c in n.get("children", []):
            walk(c, M2)

    for r in js["scenes"][js.get("scene", 0)]["nodes"]:
        walk(r, np.eye(4))
    return np.concatenate(allV), np.concatenate(allF), js


def place_glb(V, mat12, z, tx, ty, proj, ys=None):
    """glTF (y вверх) -> локальные метры (x восток, y север, h вверх).
    Матрица из тайла: 3x3 по столбцам + перенос; результат в долях тайла (u восток, v вверх,
    w юг) от северо-западного угла тайла (z, tx, ty)."""
    from . import yandex as Y
    m = np.asarray(mat12, float)
    M = m[:9].reshape(3, 3).T
    P = V @ M.T + m[9:12]
    s = Y.tile_size(z)
    west = -Y.HALF + tx * s
    north = Y.HALF - ty * s
    lon, lat = Y.m2ll(west + P[:, 0] * s, north - P[:, 2] * s)
    x, y = proj.xy(lon, lat)
    phi = np.radians(np.mean(lat))
    k = math.sqrt(1 - (Y.E * math.sin(phi)) ** 2) / math.cos(phi)
    return np.column_stack([np.asarray(x), np.asarray(y), P[:, 1] * s / k])
