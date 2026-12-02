"""Build tiles and verify every exported STL the way a slicer reads it (identical-vertex weld).

    python tools_check_manifold.py          # runs the built-in city set under a memory cap
"""
import json
import struct
import sys
import tempfile
import time
from pathlib import Path

import numpy as np

from core import memguard

memguard.limit_current_process(min(10 * 2 ** 30, memguard.default_cap()))
from core import export, options  # noqa: E402
from core.build import Builder  # noqa: E402

CASES = {
    "prague_single": {"center_lat": 50.08750, "center_lon": 14.42130, "width_m": 1200},
    "vienna_layers": {"center_lat": 48.20850, "center_lon": 16.37310, "width_m": 1200, "color_mode": "multi",
                      "trees": True, "ledge_mm": 6},
    "minsk_yandex_layers": {"center_lat": 53.9062, "center_lon": 27.5532, "width_m": 1200, "buildings_src": "yandex",
                            "roads_src": "yandex", "vegetation_src": "both", "trees": True, "color_mode": "multi"},
    "minsk_yandex_blocky": {"center_lat": 53.9062, "center_lon": 27.5532, "width_m": 1200, "buildings_src": "yandex",
                            "roads_src": "yandex", "vegetation_src": "yandex", "landmark_mode": "blocky"},
    "prague_rail_bridges": {"center_lat": 50.0905, "center_lon": 14.4360, "width_m": 2000, "color_mode": "multi"},
}


def edge_stats(F):
    d = np.concatenate([F[:, [0, 1]], F[:, [1, 2]], F[:, [2, 0]]])
    _, cnt = np.unique(np.sort(d, axis=1), axis=0, return_counts=True)
    _, dcnt = np.unique(d, axis=0, return_counts=True)        # одно направление дважды = перевёрнутая грань
    return int((cnt != 2).sum()), int((dcnt != 1).sum())


def threemf_bad_edges(path):
    """Each mesh object of a 3MF, checked twice: by its own vertex indices and welded by position."""
    import re
    import zipfile
    xml = zipfile.ZipFile(path).read("3D/3dmodel.model").decode()
    out = {}
    for name, body in re.findall(r'<object id="\d+" type="model" name="([^"]*)"><mesh>(.*?)</mesh>', xml):
        V = np.array(re.findall(r'<vertex x="([^"]+)" y="([^"]+)" z="([^"]+)"', body), float)
        F = np.array(re.findall(r'<triangle v1="(\d+)" v2="(\d+)" v3="(\d+)"', body), np.int64)
        _, inv = np.unique(V, axis=0, return_inverse=True)
        out[name] = (len(F), edge_stats(F), edge_stats(inv.ravel()[F]))
    return out


def stl_bad_edges(path):
    b = Path(path).read_bytes()
    n = struct.unpack("<I", b[80:84])[0]
    rec = np.frombuffer(b[84:84 + n * 50], dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    V = np.ascontiguousarray(rec["v"].reshape(-1, 3))
    _, inv = np.unique(V.view(np.uint32).reshape(-1, 3), axis=0, return_inverse=True)
    F = inv.ravel().reshape(-1, 3)
    return (n, *edge_stats(F))


if __name__ == "__main__":
    names = sys.argv[1:] or list(CASES)
    cols = {l["key"]: l["color"] for l in options.LAYERS}
    lab = {l["key"]: l["name"]["en"] for l in options.LAYERS}
    for nm in names:
        t = time.time()
        b = Builder(CASES[nm], progress=lambda *a: None).run()
        out = Path(tempfile.mkdtemp(prefix=f"g2p_{nm}_"))
        files = export.export_all(b, out, cols, lab, log=lambda m: None)
        res = {f: stl_bad_edges(out / f) for f in files if f.endswith(".stl")}
        res.update({f: threemf_bad_edges(out / f) for f in files if f.endswith(".3mf")})
        print(nm, f"{time.time() - t:.0f}s", "report:", json.dumps(b.report["non_manifold_edges"]),
              "| STL (tris, bad edges, flipped); 3MF part: (tris, by index, welded):", res, f"| rss {memguard.rss_gb():.2f} GB", flush=True)
