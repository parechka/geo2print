"""Генератор печатной плитки: данные -> 2D-слои -> 3D-тела -> экспорт.

Слои цветной печати: base (основа с рельефом), roads, buildings, water, vegetation.
Одноцветная печать: всё объединено в одно тело (дороги/вода/зелень — гравировкой или рельефом).
"""
from __future__ import annotations

import json
import math
import time

import numpy as np
import shapely
from manifold3d import CrossSection, FillRule, Manifold, Mesh, OpType
from shapely import affinity
from shapely.geometry import MultiPoint, Point, Polygon, box

from . import dem as demmod
from . import osm as osmmod
from .common import (OUT, Proj, U, bbox_of_frame, closing, drop_small, fill_holes, key_of, opening,
                     polys)
from .model import Building, MapData
from .options import defaults

BIG = 1000.0


class Cancelled(Exception):
    pass


# ------------------------------------------------------------------ manifold helpers
def cs_from(g):
    rings = []
    for p in polys(g):
        if p.area <= 0:
            continue
        p = shapely.geometry.polygon.orient(p)
        rings.append(np.asarray(p.exterior.coords)[:-1])
        for h in p.interiors:
            rings.append(np.asarray(h.coords)[:-1])
    return CrossSection(rings, FillRule.EvenOdd) if rings else None


def prism(g, z0, z1, scale_top=None):
    if g is None or g.is_empty or z1 - z0 <= 1e-4:
        return None
    cs = cs_from(g)
    if cs is None or cs.area() <= 0:
        return None
    if scale_top is None:
        return Manifold.extrude(cs, z1 - z0).translate((0, 0, z0))
    c = g.centroid
    cs = cs.translate((-c.x, -c.y))
    return Manifold.extrude(cs, z1 - z0, 0, 0.0, scale_top).translate((c.x, c.y, z0))


def heightfield(xs, ys, Z, zbot):
    nx, ny = len(xs), len(ys)
    X, Y = np.meshgrid(xs, ys)
    top = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
    bot = np.column_stack([X.ravel(), Y.ravel(), np.full(X.size, zbot)])
    I, J = np.meshgrid(np.arange(ny - 1), np.arange(nx - 1), indexing="ij")
    a = (I * nx + J).ravel()
    b, c = a + 1, a + nx
    d = c + 1
    off = nx * ny
    tris = [np.column_stack([a, b, d]), np.column_stack([a, d, c]),
            np.column_stack([a, d, b]) + off, np.column_stack([a, c, d]) + off]

    def side(idx):
        idx = np.asarray(idx)
        p, q = idx[:-1], idx[1:]
        return np.concatenate([np.column_stack([p, p + off, q]), np.column_stack([q, p + off, q + off])])
    for s_ in (np.arange(nx), ((ny - 1) * nx + np.arange(nx))[::-1], (np.arange(ny) * nx)[::-1],
               np.arange(ny) * nx + (nx - 1)):
        tris.append(side(s_))
    F = np.concatenate(tris).astype(np.uint32)
    V = np.concatenate([top, bot]).astype(np.float32)
    m = Manifold(Mesh(vert_properties=V, tri_verts=F))
    if m.status().name != "NoError" or m.volume() <= 0:
        m = Manifold(Mesh(vert_properties=V, tri_verts=F[:, ::-1].copy()))
    return m


def add_all(ms):
    ms = [m for m in ms if m is not None and not m.is_empty()]
    return Manifold.batch_boolean(ms, OpType.Add) if ms else Manifold()


def _canon(V, F, mesh=None):
    """Канонический id вершины по позиции (Manifold дублирует вершины на стыках исходных сеток)."""
    q = np.round(np.asarray(V, np.float64) / 1e-5).astype(np.int64)
    _, inv = np.unique(q, axis=0, return_inverse=True)
    canon = inv.ravel()
    if mesh is not None and len(mesh.merge_from_vert):
        canon[np.asarray(mesh.merge_from_vert)] = canon[np.asarray(mesh.merge_to_vert)]
    return canon


def components_np(V, F, canon=None):
    """Связные компоненты треугольников по общим (каноническим) вершинам, без копий сетки."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    if len(F) == 0:
        return 0, np.zeros(0, int)
    Fc = canon[F] if canon is not None else F
    nv = int(Fc.max()) + 1
    e = np.concatenate([Fc[:, [0, 1]], Fc[:, [1, 2]], Fc[:, [2, 0]]])
    G = coo_matrix((np.ones(len(e), np.int8), (e[:, 0], e[:, 1])), shape=(nv, nv))
    n, vlab = connected_components(G, directed=False)
    return n, vlab[Fc[:, 0]]


def clean_stats(m, vmin=0.05):
    """Убрать оболочки объёмом < vmin мм³. НЕ использует Manifold.decompose(): на телах с тысячами
    компонент (слой зданий) он раздувал память до десятков ГБ (завис ПК 2026-12-01).
    Возвращает (manifold, n_comp, n_removed)."""
    if m is None or m.is_empty():
        return m, 0, 0
    mesh = m.to_mesh()
    V = np.asarray(mesh.vert_properties)[:, :3].astype(np.float64)
    F = np.asarray(mesh.tri_verts).astype(np.int64)
    canon = _canon(V, F, mesh)
    n, lab = components_np(V, F, canon)
    if n <= 1 or vmin <= 0:
        return m, n, 0
    a, b, c = V[F[:, 0]], V[F[:, 1]], V[F[:, 2]]
    vol = np.bincount(lab, weights=np.einsum("ij,ij->i", a, np.cross(b, c)), minlength=n) / 6.0
    # удалять можно только ЗАМКНУТЫЕ оболочки (каждое ребро ровно 2 раза), иначе — дыра
    Fc_ = canon[F]
    ee = np.sort(np.concatenate([Fc_[:, [0, 1]], Fc_[:, [1, 2]], Fc_[:, [2, 0]]]), axis=1)
    el = np.concatenate([lab, lab, lab])
    key = np.column_stack([el, ee])
    uk, inv, cnt = np.unique(key, axis=0, return_inverse=True, return_counts=True)
    bad_edge_lab = uk[cnt != 2][:, 0]
    closed = np.ones(n, bool)
    closed[np.unique(bad_edge_lab)] = False
    keep_c = (np.abs(vol) >= vmin) | ~closed
    if keep_c.all():
        return m, n, 0
    F2 = F[keep_c[lab]]
    used = np.unique(F2)
    remap = -np.ones(len(V), np.int64)
    remap[used] = np.arange(len(used))
    # склейка дублей по позиции среди оставшихся вершин
    cu = canon[used]
    order = np.argsort(cu, kind="stable")
    first = np.ones(len(order), bool)
    first[1:] = cu[order][1:] != cu[order][:-1]
    grp_first = np.maximum.accumulate(np.where(first, np.arange(len(order)), 0))
    to_idx = order[grp_first]
    dup = ~first
    mf = order[dup].astype(np.uint32)
    mt = to_idx[dup].astype(np.uint32)
    m2 = Manifold(Mesh(vert_properties=V[used].astype(np.float32), tri_verts=remap[F2].astype(np.uint32),
                       merge_from_vert=mf, merge_to_vert=mt))
    if m2.status().name != "NoError":
        return m, n, 0
    return m2, n - int((~keep_c).sum()), int((~keep_c).sum())


def clean(m, vmin=0.05):
    return clean_stats(m, vmin)[0]


def slicer_weld_bad_edges(m):
    """Non-manifold edges as a slicer sees them: STL is a triangle soup, slicers weld vertices with
    identical float32 coordinates. Returns (n_bad, segments (k,2,3))."""
    V, F = to_np(m)
    V32 = np.ascontiguousarray(np.asarray(V, np.float32))
    _, inv = np.unique(V32.view(np.uint32).reshape(-1, 3), axis=0, return_inverse=True)
    inv = inv.ravel()
    Fw = inv[np.asarray(F, np.int64)]
    e = np.sort(np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]]), axis=1)
    ue, cnt = np.unique(e, axis=0, return_counts=True)
    bad = ue[cnt != 2]
    if not len(bad):
        return 0, np.zeros((0, 2, 3))
    pos = np.zeros((inv.max() + 1, 3))
    pos[inv] = np.asarray(V, np.float64)
    return len(bad), np.stack([pos[bad[:, 0]], pos[bad[:, 1]]], axis=1)


def patch_bad_edges(m, segs, r=0.03, seed=0):
    """Fuse touching shells: a small convex blob around every bad edge, unioned into the body.
    Blobs are hulls of randomly oriented points with random radius (r..1.4r): axis-aligned boxes
    of neighbouring edges share exact face planes and recreate the very defect being fixed."""
    rng = np.random.default_rng(seed)
    blobs = []
    for a, b in segs:
        u = rng.normal(size=(14, 3))
        u /= np.linalg.norm(u, axis=1, keepdims=True)
        rr = r * rng.uniform(1.0, 1.4)
        pts = np.concatenate([a + u[:7] * rr, b + u[7:] * rr]).astype(np.float32)
        h = Manifold.hull_points(pts)
        if h.status().name == "NoError" and not h.is_empty():
            blobs.append(h)
    return Manifold.batch_boolean([m] + blobs, OpType.Add) if blobs else m


def _meshfix(m):
    """MeshFix (Attene), applied ONLY to the connected bodies that contain slicer-visible defects
    (zero-area/needle triangles, touching sheets). Running it on a whole multi-body layer drops bodies,
    so every repaired body is volume-checked on its own; untouched bodies are kept bit-exact."""
    import pymeshfix
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    V, F = to_np(m)
    V = np.asarray(V, np.float64)
    _, inv = np.unique(V.astype(np.float32).view(np.uint32).reshape(-1, 3), axis=0, return_inverse=True)
    inv = inv.ravel()
    Vw = np.zeros((inv.max() + 1, 3))
    Vw[inv] = V
    Fw = inv[np.asarray(F, np.int64)]
    nv = len(Vw)
    e = np.concatenate([Fw[:, [0, 1]], Fw[:, [1, 2]], Fw[:, [2, 0]]])
    _, vlab = connected_components(coo_matrix((np.ones(len(e), np.int8), (e[:, 0], e[:, 1])), shape=(nv, nv)),
                                   directed=False)
    flab = vlab[Fw[:, 0]]
    es = np.sort(e, axis=1)
    ue, cnt = np.unique(es, axis=0, return_counts=True)
    bad_comps = np.unique(vlab[ue[cnt != 2][:, 0]])
    if not len(bad_comps):
        return m
    keepF = [Fw[~np.isin(flab, bad_comps)]]
    outV = [Vw]
    base = nv
    for c in bad_comps:
        sub = Fw[flab == c]
        used = np.unique(sub)
        remap = -np.ones(nv, np.int64)
        remap[used] = np.arange(len(used))
        sv, sf = Vw[used], remap[sub]
        a_, b_, c_ = sv[sf[:, 0]], sv[sf[:, 1]], sv[sf[:, 2]]
        vol0 = abs(np.einsum("ij,ij->i", a_, np.cross(b_, c_)).sum() / 6)
        try:
            mf = pymeshfix.MeshFix(sv, sf)
            mf.repair(joincomp=False, remove_smallest_components=False)
            pv, pf = np.asarray(mf.points, np.float64), np.asarray(mf.faces, np.int64)
            a2, b2, c2 = pv[pf[:, 0]], pv[pf[:, 1]], pv[pf[:, 2]]
            vol1 = abs(np.einsum("ij,ij->i", a2, np.cross(b2, c2)).sum() / 6)
            ok = len(pf) > 0 and abs(vol1 - vol0) <= 0.01 * max(vol0, 1e-6) + 1e-4
        except Exception:  # noqa: BLE001
            ok = False
        if ok:
            outV.append(pv)
            keepF.append(pf + base)
            base += len(pv)
        else:
            keepF.append(sub)          # оставляем как было — дальше его чинят микропризмы
    Vall = np.concatenate(outV).astype(np.float32)
    Fall = np.concatenate(keepF).astype(np.uint32)
    m2 = Manifold(Mesh(vert_properties=Vall, tri_verts=Fall))
    if m2.status().name != "NoError" or m2.is_empty() or abs(m2.volume() - m.volume()) > 0.01 * max(m.volume(), 1):
        return m
    return m2


def separate_coincident(m, d=1e-3):
    """Topologically distinct vertices that share exact coordinates (touching sheets, zero-area slivers)
    are what a slicer welds into non-manifold edges. Move each such vertex 1 µm into its own solid,
    along its area-weighted vertex normal, so they no longer coincide. No booleans -> no new defects."""
    mesh = m.to_mesh()
    V = np.asarray(mesh.vert_properties)[:, :3].astype(np.float64)
    F = np.asarray(mesh.tri_verts).astype(np.int64)
    nv = len(V)
    canon = np.arange(nv)
    if len(mesh.merge_from_vert):           # одна и та же вершина в топологии Manifold — не разводим
        canon[np.asarray(mesh.merge_from_vert)] = np.asarray(mesh.merge_to_vert)
    Fc = canon[F]
    tri = V[Fc]
    fn = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])          # нормаль * 2·площадь
    vn = np.zeros((nv, 3))
    for k in range(3):
        np.add.at(vn, Fc[:, k], fn)
    _, pos_id, cnt = np.unique(V[canon].astype(np.float32).view(np.uint32).reshape(-1, 3), axis=0,
                               return_inverse=True, return_counts=True)
    pos_id = pos_id.ravel()
    # группы позиций, где больше одной канонической вершины
    reps = np.unique(canon)
    grp_sizes = np.bincount(pos_id[reps], minlength=len(cnt))
    shared = np.isin(pos_id, np.nonzero(grp_sizes > 1)[0]) & (canon == np.arange(nv))
    idx = np.nonzero(shared)[0]
    if not len(idx):
        return m, 0
    n = vn[idx]
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    rng = np.random.default_rng(0)
    fallback = rng.normal(size=n.shape)
    n = np.where(ln > 1e-12, n / np.maximum(ln, 1e-12), fallback / np.linalg.norm(fallback, axis=1, keepdims=True))
    V2 = V.copy()
    V2[idx] -= n * d                         # внутрь своего тела
    V2 = V2[canon]                           # дубликаты по merge-векторам следуют за своей канонической
    m2 = Manifold(Mesh(vert_properties=V2.astype(np.float32), tri_verts=F.astype(np.uint32),
                       merge_from_vert=np.asarray(mesh.merge_from_vert, np.uint32),
                       merge_to_vert=np.asarray(mesh.merge_to_vert, np.uint32)))
    if m2.status().name != "NoError" or abs(m2.volume() - m.volume()) > 1e-3 * max(m.volume(), 1):
        return m, 0
    return m2, len(idx)


def make_slicer_clean(m, log=lambda *_: None, tries=2):
    """Guarantee 0 non-manifold edges as a slicer sees them (vertices welded by identical coordinates).
    1) simplify within 0.1 µm (collapses degenerate slivers, -30% triangles), 2) check,
    3) separate coincident distinct vertices by 1 µm, 4) MeshFix on defective bodies only,
    5) fallback: fuse remaining bad edges with small blobs, 6) re-check after each step."""
    m = m.simplify(1e-4)
    n0, segs = slicer_weld_bad_edges(m)
    n = n0
    if n:
        m, _ = separate_coincident(m)
        n, segs = slicer_weld_bad_edges(m)
    if n:
        m = _meshfix(m)
        n, segs = slicer_weld_bad_edges(m)
    k = 0
    while n and k < tries:
        m = patch_bad_edges(m, segs, r=0.03 * (k + 1), seed=k)
        m, _ = separate_coincident(m)
        n, segs = slicer_weld_bad_edges(m)
        k += 1
    log(f"Slicer check: {n0} non-manifold edges after vertex weld" + (f", {n} after repair" if n0 else ""))
    return m, n0, n


def to_np(m):
    mesh = m.to_mesh()
    return np.asarray(mesh.vert_properties)[:, :3], np.asarray(mesh.tri_verts)


# ------------------------------------------------------------------ builder
class Builder:
    def __init__(self, opts, progress=None, cancel=None):
        o = defaults()
        o.update({k: v for k, v in (opts or {}).items() if v is not None})
        if o.get("square"):
            o["height_m"] = o["width_m"]
        self.o = o
        self.prog = progress or (lambda stage, msg, pct=None: print(f"[{stage}] {msg}"))
        self.cancel = cancel or (lambda: False)
        self.W_m, self.H_m = float(o["width_m"]), float(o["height_m"])
        self.s = float(o["tile_mm"]) / self.W_m
        self.Tw = float(o["tile_mm"])
        self.Th = self.H_m * self.s
        self.proj = Proj(o["center_lat"], o["center_lon"])
        self.rot = float(o["rotation_deg"])
        self.report = {"options": o, "fixes": {}, "timing": {}}
        self.t0 = time.time()

    # ---------------- utils
    def log(self, stage, msg, pct=None):
        if self.cancel():
            raise Cancelled()
        self.prog(stage, msg, pct)

    def to_mm(self, g):
        if self.rot:
            g = affinity.rotate(g, -self.rot, origin=(0, 0))
        return affinity.affine_transform(g, [self.s, 0, 0, self.s, self.Tw / 2, self.Th / 2])

    def xy_to_mm(self, x, y):
        x = np.asarray(x, float)
        y = np.asarray(y, float)
        if self.rot:
            a = math.radians(-self.rot)
            x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        return x * self.s + self.Tw / 2, y * self.s + self.Th / 2

    def mm_to_m(self, X, Y):
        x = (np.asarray(X) - self.Tw / 2) / self.s
        y = (np.asarray(Y) - self.Th / 2) / self.s
        if self.rot:
            a = math.radians(self.rot)
            x, y = x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a)
        return x, y

    def frame_m(self, margin=0.0):
        g = box(-self.W_m / 2 - margin, -self.H_m / 2 - margin, self.W_m / 2 + margin, self.H_m / 2 + margin)
        return affinity.rotate(g, self.rot, origin=(0, 0)) if self.rot else g

    # ---------------- data
    def load(self):
        o = self.o
        bbox = bbox_of_frame(o["center_lat"], o["center_lon"], self.W_m, self.H_m, self.rot, margin=120)
        self.bbox = bbox
        data = MapData()
        need_osm_layers = ["water"]
        if o["buildings"] and o["buildings_src"] == "osm":
            need_osm_layers.append("buildings")
        if o["roads"] and o["roads_src"] == "osm" or o["cut_paths"] or o["bridges"] or o["rails"]:
            need_osm_layers.append("roads")
        if o["vegetation"] and o["vegetation_src"] in ("osm", "both") or o["terrain"]:
            need_osm_layers.append("vegetation")
        if o["terrain"] and "buildings" not in need_osm_layers:
            need_osm_layers.append("buildings")   # маска DSM
        self.log("data", "OpenStreetMap: loading", 3)
        js = osmmod.fetch(bbox, log=lambda m: self.log("data", m))
        osm_data = MapData()
        osmmod.parse(js, self.proj, osm_data, o, layers=tuple(need_osm_layers))
        self.osm_data = osm_data
        data.water = osm_data.water
        data.water_lines = osm_data.water_lines
        data.trees = osm_data.trees
        data.rails = osm_data.rails
        data.bridges = list(osm_data.bridges)
        if o["buildings_src"] == "osm":
            data.buildings = osm_data.buildings
        if o["roads_src"] == "osm":
            data.roads = osm_data.roads
        if o["vegetation_src"] in ("osm", "both"):
            data.vegetation = list(osm_data.vegetation)
        ylayers = []
        if o["buildings"] and o["buildings_src"] == "yandex":
            ylayers.append("buildings")
        if o["roads"] and o["roads_src"] == "yandex":
            ylayers.append("roads")
        if o["vegetation"] and o["vegetation_src"] in ("yandex", "both"):
            ylayers.append("vegetation")
        if ylayers:
            from . import yandex as Y
            self.log("data", "Yandex: loading tiles", 8)
            tiles = Y.fetch(bbox, log=lambda m: self.log("data", m))
            ydata = MapData()
            Y.parse_tiles(tiles, self.proj, ydata, o, log=lambda m: self.log("data", m), layers=tuple(ylayers))
            if "buildings" in ylayers:
                data.buildings = ydata.buildings
                if o["landmark_mode"] != "off" and (o["yandex_models"] or o["yandex_meshes"]):
                    ydata.buildings = data.buildings
                    Y.fetch_landmarks(ydata, self.proj, self.frame_m(), log=lambda m: self.log("data", m),
                                      use_models=o["yandex_models"], use_meshes=o["yandex_meshes"])
                    data.buildings = ydata.buildings
                    data.landmarks = ydata.landmarks
            if "roads" in ylayers:
                # тротуары/тропинки для прорезки газонов — из OSM, если у Яндекса мало
                data.roads = ydata.roads + [r for r in osm_data.roads if r.rank == 8]
                data.road_islands = ydata.road_islands
                data.bridges += ydata.bridges
            if "vegetation" in ylayers:
                data.vegetation += ydata.vegetation
            if not ydata.buildings and "buildings" in ylayers:
                data.notes.append("Yandex returned no buildings for this frame, probably no coverage. "
                                  "Switch the buildings source to OpenStreetMap.")
        clip = self.frame_m(margin=60)
        data.buildings = [b for b in data.buildings if b.geom.intersects(clip)]
        self.data = data
        self.report["counts"] = {"buildings": len(data.buildings), "landmarks": len(data.landmarks),
                                 "roads": len(data.roads), "water": len(data.water),
                                 "vegetation": len(data.vegetation), "trees_osm": len(data.trees),
                                 "rails": len(data.rails), "bridges": len(data.bridges)}
        self.log("data", f"Data: {len(data.buildings)} buildings, {len(data.landmarks)} models, "
                         f"{len(data.roads)} roads, {len(data.water)} water, {len(data.vegetation)} vegetation", 20)

    def build_dtm(self):
        o = self.o
        if not o["terrain"]:
            self.dtm = None
            return
        W, S, E, N = self.bbox
        tiles = demmod.fetch_tiles(W, S, E, N, log=lambda m: self.log("terrain", m))
        dem = demmod.DEM(tiles)
        od = self.osm_data
        bu = U([b.geom for b in od.buildings if not b.is_part] + [b.geom for b in self.data.buildings])
        trees = U([g for g, k in od.vegetation if k in ("park", "forest", "scrub")])
        water = U([g for g, k in od.water])
        self.dtm = demmod.DTM(dem, self.proj, self.W_m / 2 + 200, self.H_m / 2 + 200, bu, trees, water,
                              log=lambda m: self.log("terrain", m), smooth=float(o["terrain_smooth"]))
        self.report["terrain"] = {"water_level_m": self.dtm.water_level, "valid_frac": self.dtm.valid_frac}

    # ---------------- heights
    def ground_z(self, X, Y):
        o = self.o
        z0 = float(o["base_mm"])
        if self.dtm is None:
            return np.full(np.shape(X), z0)
        x, y = self.mm_to_m(X, Y)
        h = self.dtm(x, y) - self.zmin_m
        return z0 + np.maximum(h, 0) * self.s * float(o["exag_terrain"])

    # ---------------- 2D
    def layers_2d(self):
        o = self.o
        r = float(o["rim_mm"])
        area = box(r, r, self.Tw - r, self.Th - r)
        self.area = area
        mf = float(o["min_feature_mm"])
        d = self.data
        fx = self.report["fixes"]

        # --- вода
        water = Polygon()
        if o["water"]:
            kinds = set(o["water_kinds"])
            wg = [self.to_mm(g) for g, k in d.water if k in kinds]
            if o["water_lines"] and "river" in kinds:
                wg += [self.to_mm(ln).buffer(w * self.s / 2) for ln, w in d.water_lines]
            water = U(wg).intersection(area)
            water = opening(water, mf / 2)
            n0 = len(polys(water))
            water = drop_small(water, float(o["min_water_mm2"]))
            fx["water_dropped"] = n0 - len(polys(water))
        # --- дороги
        roads = Polygon()
        paths = Polygon()
        min_w = float(o["road_min_width_mm"]) / self.s
        ranks = set(int(x) for x in o["road_ranks"])
        brs = []                                   # пролёты мостов (м), любой источник и класс
        rm = Polygon()
        if o["roads"] or o["cut_paths"] or o["bridges"]:
            major, minor, pth = [], [], []
            for rd in d.roads:
                if rd.tunnel:
                    continue
                if rd.geom.geom_type == "LineString":
                    w = max(rd.width * float(o["road_width_scale"]), min_w)
                    g = rd.geom.buffer(w / 2, cap_style="flat", join_style="round")
                else:
                    g = rd.geom
                if rd.rank == 8:
                    pth.append(g)
                if rd.bridge:
                    brs.append(g)
                if rd.rank not in ranks:
                    continue
                (major if rd.rank <= int(o["islands_rank_max"]) else minor).append(g)
            paths = self.to_mm(U(pth)) if pth else Polygon()
            if o["roads"]:
                mj = U(major)
                mn = U(minor)
                isl = d.road_islands if d.road_islands is not None else Polygon()
                mode = o["islands"]
                if mode in ("major", "all"):
                    # встречные полотна сливаются, островки/разделители заливаются
                    rc = float(o["merge_carriageways_m"])
                    mj = closing(U([mj, isl.intersection(mj.buffer(rc + 1))]) if not isl.is_empty else mj, rc / 2)
                    mj = fill_holes(mj, float(o["road_fill_holes_m2"]))
                    if mode == "all":
                        mn = closing(U([mn, isl.intersection(mn.buffer(2))]) if not isl.is_empty else mn, 2.0)
                        mn = fill_holes(mn, float(o["road_fill_holes_m2"]))
                rm = U([mj, mn])
                if float(o["road_simplify_m"]) > 0:
                    rm = rm.simplify(float(o["road_simplify_m"]))
        # --- железные дороги: полотно на каждый путь, параллельные пути станций сливаются в одну полосу
        rails_m = Polygon()
        if o["rails"] and d.rails:
            kinds = set(o["rail_kinds"])
            if "rail" in kinds:
                kinds.add("narrow_gauge")
            rw = max(float(o["rail_width_m"]), min_w)
            rg = []
            for r in d.rails:
                if r.kind not in kinds or (r.service and not o["rail_yards"]):
                    continue
                g = r.geom.buffer(rw / 2, cap_style="flat", join_style="round")
                rg.append(g)
                if r.bridge:
                    brs.append(g)
            if rg:
                rails_m = U(rg)
                mg = float(o["rail_merge_m"])
                if mg > 0:
                    rails_m = closing(rails_m, mg / 2)
                fx["rail_tracks"] = len(rg)
        if not rm.is_empty or not rails_m.is_empty:
            roads = self.to_mm(U([rm, rails_m])).intersection(area)
            roads = opening(roads, min(mf, float(o["road_min_width_mm"])) / 2)
            roads = drop_small(roads, 1.0)
        # --- мосты: всё, что помечено мостом у любого источника, остаётся сушей над водой
        if o["bridges"]:
            if o["roads_src"] != "osm":            # мосты OSM — в дополнение к мостам Яндекса
                for rd in getattr(self, "osm_data", MapData()).roads:
                    if rd.bridge and not rd.tunnel and rd.geom.geom_type == "LineString":
                        brs.append(rd.geom.buffer(max(rd.width, min_w) / 2, cap_style="flat"))
            brs += list(d.bridges)
        bridges = self.to_mm(U([g.buffer(1.5) for g in brs])).intersection(area) if brs else Polygon()
        if o["bridges"] and not bridges.is_empty and not water.is_empty:
            w0 = water.area
            water = water.difference(bridges)
            water = drop_small(opening(water, mf / 2), float(o["min_water_mm2"]))
            fx["bridges_over_water_mm2"] = round(w0 - water.area, 1)
        roads = roads.difference(water.buffer(0.05)) if not roads.is_empty else roads
        # --- растительность
        veg = Polygon()
        if o["vegetation"]:
            kinds = set(o["veg_kinds"])
            vg = [self.to_mm(g) for g, k in d.vegetation if k in kinds]
            veg = U(vg).intersection(area)
            veg = veg.difference(water.buffer(0.1)).difference(roads.buffer(0.1))
            if o["cut_paths"] and not paths.is_empty:
                veg = veg.difference(paths.buffer(max(0.15, 0.0)))
            veg = opening(veg, mf / 2)
            veg = drop_small(veg, float(o["min_veg_mm2"]))
        self.water2d, self.roads2d, self.veg2d = water, roads, veg
        self.bridges2d = bridges
        self.forest2d = U([self.to_mm(g) for g, k in d.vegetation if k in ("forest", "park")]).intersection(area) \
            if o["trees"] else Polygon()
        self.log("layers", f"2D: roads {roads.area:.0f} mm², water {water.area:.0f} mm², "
                           f"vegetation {veg.area:.0f} mm²", 35)

    def buildings_2d(self):
        o = self.o
        area = self.area
        r = float(o["min_feature_mm"]) / 2
        fx = self.report["fixes"]
        cnt = {"dropped_small": 0, "thickened": 0, "holes_filled": 0, "gap_fillers": 0,
               "outline_replaced_by_parts": 0}
        items = []
        simp = float(o["simplify_bld_m"])
        for b in self.data.buildings:
            g = b.geom.simplify(simp) if simp > 0 else b.geom
            g = self.to_mm(g)
            if not g.is_valid:
                g = shapely.make_valid(g)
            g = g.intersection(area)
            if not g.is_empty:
                items.append([b, g])
        parts = [it for it in items if it[0].is_part]
        outl = [it for it in items if not it[0].is_part]
        if parts:
            tree = shapely.STRtree([p[1] for p in parts])
            new = []
            for b, g in outl:
                inside = [parts[i] for i in tree.query(g) if parts[i][1].intersection(g).area > 0.5 * parts[i][1].area]
                if not inside:
                    new.append([b, g])
                    continue
                cnt["outline_replaced_by_parts"] += 1
                rest = g.difference(U([p[1] for p in inside]))
                if rest.area > 0.3:
                    hmin = min(p[0].height for p in inside)
                    new.append([Building(rest, min(b.height, hmin)), rest])
            items = new + parts
        out = []
        for b, g in items:
            g2 = fill_holes(g, float(o["min_hole_mm2"]))
            if g2.area > g.area + 1e-6:
                cnt["holes_filled"] += 1
            go = opening(g2, r)
            if go.area < float(o["min_building_mm2"]):
                if g2.area >= 0.05 and b.height * self.s * float(o["exag_buildings"]) > 3.0:
                    go = U([g2.buffer(r * 0.5), g2.centroid.buffer(r * 1.15, quad_segs=4)])
                    cnt["thickened"] += 1
                else:
                    cnt["dropped_small"] += 1
                    continue
            go = go.intersection(area)
            if not go.is_empty:
                out.append((b, go))
        rg = float(o["merge_gap_mm"]) / 2
        fillers = []
        if rg > 0 and out:
            foot = U([g for _, g in out])
            gaps = [p for p in polys(closing(foot, rg).difference(foot).intersection(area)) if p.area > 0.02]
            tree = shapely.STRtree([g for _, g in out])
            for gp in gaps:
                hs = [out[i][0] for i in tree.query(gp.buffer(0.05)) if out[i][1].distance(gp) < 0.05]
                if hs:
                    low = min(hs, key=lambda bb: bb.height)
                    fillers.append((Building(gp, low.height), gp))
        cnt["gap_fillers"] = len(fillers)
        cnt["kept"] = len(out)
        fx["buildings"] = cnt
        self.blds2d = out + fillers

    # ---------------- 3D
    def footprint_ground(self, g, n=150):
        minx, miny, maxx, maxy = g.bounds
        k = max(3, int(math.sqrt(n)))
        X, Y = np.meshgrid(np.linspace(minx, maxx, k), np.linspace(miny, maxy, k))
        ins = shapely.contains_xy(g, X, Y)
        pts = np.column_stack([X[ins], Y[ins]])
        bp = np.concatenate([np.asarray(p.exterior.coords) for p in polys(g)])
        pts = np.concatenate([pts, bp]) if len(pts) else bp
        z = self.ground_z(pts[:, 0], pts[:, 1])
        return float(z.min()), float(np.median(z)), float(z.max())

    def ground_solid(self):
        o = self.o
        nx = int(math.ceil(self.Tw / float(o["grid_mm"])))
        ny = int(math.ceil(self.Th / float(o["grid_mm"])))
        xs = np.linspace(0, self.Tw, nx + 1)
        ys = np.linspace(0, self.Th, ny + 1)
        if self.dtm is not None:
            X, Y = np.meshgrid(xs, ys)
            x, y = self.mm_to_m(X, Y)
            self.zmin_m = float(np.percentile(self.dtm(x, y), 0.5))
        else:
            self.zmin_m = 0.0
        X, Y = np.meshgrid(xs, ys)
        Z = self.ground_z(X, Y)
        self.Zmax = float(Z.max())
        # «глубокое» тело рельефа: от -D до G. Его сдвиг на off даёт полупространство «ниже G+off»
        # на всей высоте плитки (сдвиг обычного HF [0, G] оставлял пустоту снизу — из-за этого
        # вырезы дорог/зелени уходили над моделью и ничего не резали).
        self.deep = self.Zmax + 30.0
        self.HFdeep = heightfield(xs, ys, Z, -self.deep)
        self.cut_top = self.Zmax + 10.0           # верх вырезов: выше любой земли
        return heightfield(xs, ys, Z, 0.0)

    def slab(self, HF, g, a, b):
        """Тело между поверхностями G+a и G+b над полигоном g (вдоль рельефа). a,b ≤ cut_top."""
        p = prism(g, -1, BIG)
        if p is None or b <= a:
            return None
        D = self.HFdeep
        return (p ^ D.translate((0, 0, b))) - D.translate((0, 0, a))

    def building_solids(self):
        o = self.o
        ex = float(o["exag_buildings"])
        cap = float(o["max_height_mm"])
        sols = []
        eps = 0.01   # мм: соседние здания/части перекрываются, а не касаются общей стеной
        for b, g in self.blds2d:
            # точное касание стенами даёт двойную стенку нулевой толщины -> non-manifold после сварки в слайсере
            g = g.buffer(eps, join_style="mitre", mitre_limit=2).intersection(self.area)
            if g.is_empty:
                continue
            zmin, zmed, zmax = self.footprint_ground(g)
            h = b.height * self.s * ex
            if cap > 0:
                h = min(h, cap)
            z_top = max(zmin + h, zmax + float(o["min_visible_mm"]))
            z0 = float(o["base_mm"]) * 0.5
            rh = 0.0
            shape = (b.roof_shape or "flat").lower()
            if o["roof_shapes"] and shape in ("pyramidal", "cone", "dome", "onion", "spire") and g.area > 0.3:
                rh = b.roof_height * self.s * ex or math.sqrt(g.area) * (1.0 if shape != "dome" else 0.5)
                rh = min(rh, max(z_top - zmax - float(o["min_visible_mm"]), 0))
            body_top = z_top - rh
            m = prism(g, z0, body_top)
            if m is not None:
                sols.append(m)
            if rh > 0.2:
                for gg in polys(g):
                    if shape in ("dome", "onion"):
                        sols.append(prism(gg, body_top - 1e-3, body_top + rh * 0.55, (0.8, 0.8)))
                        sols.append(prism(affinity.scale(gg, 0.8, 0.8, origin="centroid"),
                                          body_top + rh * 0.55 - 1e-3, body_top + rh, (0.25, 0.25)))
                    else:
                        sols.append(prism(gg, body_top - 1e-3, z_top, (0.08, 0.08)))
        # детальные модели
        if o["landmark_mode"] != "off" and self.data.landmarks:
            from . import envelope
            mf = float(o["min_feature_mm"])
            blk = float(o["landmark_block_mm"])
            cut_v, n_cut = 0.0, 0
            for lm in self.data.landmarks:
                hull_mm = self.to_mm(lm.hull)
                if not hull_mm.intersects(self.area):
                    continue
                fp = hull_mm.intersection(self.area)
                zmin, _, _ = self.footprint_ground(fp if isinstance(fp, Polygon) else fp.convex_hull)
                V = np.array(lm.P, float)
                V[:, 2] -= V[:, 2].min()
                X, Y = self.xy_to_mm(V[:, 0], V[:, 1])
                Zv = zmin + V[:, 2] * self.s * ex
                if cap > 0:
                    Zv = np.minimum(Zv, zmin + cap)
                VV = np.column_stack([X, Y, Zv])
                m = envelope.envelope_solid(VV, np.asarray(lm.F), 0.2)
                if o["landmark_mode"] == "blocky":
                    m = envelope.terrace(m, blk, mf / 2, zmin, 0.2, simplify=blk / 2)
                else:
                    m, cv = envelope.drop_thin(m, mf / 2, zmin, zb=0.2)
                    if cv > 1e-3:
                        cut_v += cv
                        n_cut += 1
                sols.append(m ^ prism(self.area, -1, BIG))
            if n_cut:
                self.report["fixes"]["landmark_thin_parts"] = {"models": n_cut, "mm3": round(cut_v, 2)}
        return sols

    def tree_solids(self):
        o = self.o
        if not o["trees"]:
            return []
        pts = []
        src = set(o["tree_source"])
        if "osm" in src:
            for x, y in self.data.trees:
                X, Y = self.xy_to_mm(x, y)
                pts.append((float(X), float(Y)))
        if "fill" in src and not self.forest2d.is_empty:
            sp = float(o["tree_spacing_m"]) * self.s
            region = self.forest2d.difference(self.roads2d.buffer(0.2)).difference(self.water2d.buffer(0.2))
            foot = U([g for _, g in self.blds2d])
            region = region.difference(foot.buffer(0.2))
            minx, miny, maxx, maxy = region.bounds if not region.is_empty else (0, 0, 0, 0)
            rng = np.random.default_rng(7)
            if maxx > minx:
                xs = np.arange(minx, maxx, sp)
                ys = np.arange(miny, maxy, sp * 0.866)
                X, Y = np.meshgrid(xs, ys)
                X = X + (np.arange(len(ys))[:, None] % 2) * sp / 2 + rng.uniform(-0.3, 0.3, X.shape) * sp
                Y = Y + rng.uniform(-0.3, 0.3, Y.shape) * sp
                ins = shapely.contains_xy(region, X, Y)
                pts += list(zip(X[ins].tolist(), Y[ins].tolist()))
        if not pts:
            return []
        pts = np.asarray(pts)
        inside = shapely.contains_xy(self.area, pts[:, 0], pts[:, 1])
        foot = U([g for _, g in self.blds2d])
        if not foot.is_empty:
            inside &= ~shapely.contains_xy(foot.buffer(0.1), pts[:, 0], pts[:, 1])
        pts = pts[inside]
        crown = max(float(o["tree_crown_m"]) * self.s, float(o["tree_min_mm"]))
        th = max(float(o["tree_height_m"]) * self.s * float(o["exag_buildings"]), crown * 0.8)
        gz = self.ground_z(pts[:, 0], pts[:, 1])
        voff = float(o["veg_height_mm"]) if o["veg_mode"] == "raise" else 0.0
        shape = o["tree_shape"]
        sols = []
        for (x, y), z in zip(pts, gz):
            z = z + voff - 0.2
            if shape == "cone":
                m = Manifold.cylinder(th, crown / 2, 0.0, 10).translate((x, y, z))
            elif shape == "pyramid":
                m = Manifold.cylinder(th, crown / 2, 0.0, 4).translate((x, y, z))
            else:
                r_ = crown / 2
                m = Manifold.sphere(r_, 10).scale((1, 1, max(th - r_ * 0.4, r_) / (2 * r_) * 1.0 + 0.5))
                m = m.translate((x, y, z + r_ * 0.9))
                m = m + Manifold.cylinder(r_ * 0.9 + 0.2, max(r_ * 0.35, 0.25)).translate((x, y, z))
            sols.append(m)
        self.report["trees"] = len(sols)
        self.log("3d", f"Trees: {len(sols)}")
        return sols

    def label_solid(self):
        o = self.o
        if not o["label"]:
            return None
        from matplotlib.font_manager import FontProperties
        from matplotlib.textpath import TextPath
        lat, lon = o["center_lat"], o["center_lon"]
        uses_yandex = "yandex" in (o["buildings_src"], o["roads_src"]) or o["vegetation_src"] in ("yandex", "both")
        txt = o.get("label_text") or ""
        size = min(self.Tw, self.Th)
        lines = ([(txt, size * 0.045)] if txt else []) + [
            (f"{lat:.4f}°  {lon:.4f}°   {self.W_m / 1000:.2f}×{self.H_m / 1000:.2f} km   1:{1 / self.s * 1000:.0f}",
             size * 0.02),
            ("© OpenStreetMap contributors" + (" · © Yandex Maps" if uses_yandex else "") + " · Copernicus DEM",
             size * 0.016)]
        fp = FontProperties(family="DejaVu Sans", weight="bold")
        geoms, y = [], self.Th / 2 + size * 0.06
        for text, sz in lines:
            tp = TextPath((0, 0), text, size=sz, prop=fp)
            g = Polygon()
            for p in tp.to_polygons():
                if len(p) >= 3:
                    g = g.symmetric_difference(shapely.make_valid(Polygon(p)))
            if g.is_empty:
                continue
            minx, miny, maxx, maxy = g.bounds
            wmax = self.Tw * 0.85
            if maxx - minx > wmax:
                g = affinity.scale(g, wmax / (maxx - minx), wmax / (maxx - minx), origin=(minx, miny))
                minx, miny, maxx, maxy = g.bounds
            g = affinity.translate(g, self.Tw / 2 - (minx + maxx) / 2, y - miny)
            geoms.append(g)
            y -= sz * 1.7 + 1.5
        lab = affinity.scale(U(geoms), -1, 1, origin=(self.Tw / 2, self.Th / 2))
        return prism(lab, -1, 0.5)

    # ---------------- main
    def run(self):
        o = self.o
        tt = time.time
        t = tt()
        self.load()
        self.report["timing"]["data"] = round(tt() - t, 1)
        t = tt()
        self.build_dtm()
        self.layers_2d()
        self.buildings_2d()
        self.log("3d", "Terrain and base", 45)
        HF = self.ground_solid()
        self.report["timing"]["2d"] = round(tt() - t, 1)
        t = tt()
        tcol = float(o["color_layer_mm"])
        multi = o["color_mode"] == "multi"

        def off(mode, amount):
            return {"recess": -amount, "raise": amount, "flush": 0.0}[mode]

        o_r = off(o["road_mode"], float(o["road_depth_mm"]))
        o_v = off(o["veg_mode"], float(o["veg_height_mm"]))
        if multi:
            o_r_top, o_v_top = o_r, o_v
        else:
            o_r_top, o_v_top = o_r, o_v
        # вода: уровень каждого водоёма по берегу
        water_cut, water_body, levels = [], [], []
        for wp in polys(self.water2d):
            ring = wp.exterior
            n = max(16, int(ring.length / 0.5))
            pts = np.array([ring.interpolate(i / n, normalized=True).coords[0] for i in range(n)])
            gz = self.ground_z(pts[:, 0], pts[:, 1])
            lvl = max(float(np.percentile(gz, 10)) - float(o["water_depth_mm"]), tcol + 0.6)
            levels.append(round(lvl, 2))
            water_cut.append(prism(wp, lvl - (tcol if multi else 0.0), BIG))
            if multi:
                water_body.append(prism(wp, lvl - tcol, lvl))
        self.report["water_levels_mm"] = levels[:50]
        self.log("3d", "Roads, water, vegetation", 55)
        road_cut = road_body = veg_cut = veg_body = None
        if not self.roads2d.is_empty:
            if multi:
                road_body = self.slab(HF, self.roads2d, o_r - tcol, o_r)
                road_cut = self.slab(HF, self.roads2d, o_r - tcol, self.cut_top)
            elif o_r < 0:
                road_cut = self.slab(HF, self.roads2d, o_r, self.cut_top)
            elif o_r > 0:
                road_body = self.slab(HF, self.roads2d, -0.01, o_r)
        if not self.veg2d.is_empty:
            if multi:
                veg_body = self.slab(HF, self.veg2d, o_v - tcol, o_v)
                veg_cut = self.slab(HF, self.veg2d, o_v - tcol, self.cut_top)
            elif o_v < 0:
                veg_cut = self.slab(HF, self.veg2d, o_v, self.cut_top)
            elif o_v > 0:
                veg_body = self.slab(HF, self.veg2d, -0.01, o_v)
        ground = HF
        cuts = add_all([road_cut, veg_cut] + water_cut)
        if not cuts.is_empty():
            ground = ground - cuts
        rims = []
        if float(o["rim_mm"]) > 0:
            outer = box(0, 0, self.Tw, self.Th)
            rims.append(prism(outer.difference(self.area), 0, self.Zmax + float(o["rim_above_mm"])))
        Lw = float(o.get("ledge_mm", 0) or 0)
        if Lw > 0:
            # плоский край под рамку: снаружи карты, от дна на ledge_h; полоса 0.5 мм заходит
            # внутрь основы (ниже поверхности земли), чтобы тела срослись объёмом, а не гранью
            lh = max(0.4, float(o.get("ledge_h_mm", 2.0)))
            inner = box(0, 0, self.Tw, self.Th)
            rims.append(prism(box(-Lw, -Lw, self.Tw + Lw, self.Th + Lw).difference(inner), 0, lh))
            rims.append(prism(inner.difference(box(0.5, 0.5, self.Tw - 0.5, self.Th - 0.5)), 0,
                              min(lh, float(o["base_mm"]) * 0.9)))
            self.report["ledge"] = {"width_mm": Lw, "height_mm": lh,
                                    "outer_mm": [round(self.Tw + 2 * Lw, 1), round(self.Th + 2 * Lw, 1)]}
        rim = add_all(rims) if rims else None
        self.log("3d", "Buildings", 65)
        bs = self.building_solids()
        blds = add_all(bs)
        trees = add_all(self.tree_solids())
        if not trees.is_empty():
            trees = trees ^ prism(self.area, -1, BIG)   # кроны у края не вылезают за плитку
        lab = self.label_solid()
        self.log("3d", "Boolean union", 80)
        dbg = bool(o.get("_debug"))

        def ev(name, m):
            if dbg and m is not None:
                from .memguard import rss_gb
                t_ = time.time()
                self.log("dbg", f"eval {name} …")
                n_ = m.num_tri()
                self.log("dbg", f"{name}: {n_} tris, {time.time() - t_:.1f} s, rss {rss_gb():.2f} GB")
            return m
        for nm_, m_ in (("ground", ground), ("road_body", road_body), ("veg_body", veg_body),
                        ("water", add_all(water_body)), ("blds", blds), ("trees", trees)):
            ev(nm_, m_)
        if multi:
            base = ev("base", add_all([ground, rim]))
            if lab is not None:
                base = ev("base-lab", base - lab)
            others = ev("others", add_all([road_body, veg_body] + water_body))
            tb = ev("trees-base", trees - base) if not trees.is_empty() else None
            veg_all = ev("veg_all", add_all([veg_body, tb]))
            bo = ev("base+others", add_all([base, others]))
            bl = ev("blds-(base+others)", blds - bo) if not blds.is_empty() else blds
            veg_all = ev("veg_all-bl", veg_all - bl) if not veg_all.is_empty() else veg_all
            parts = {"base": base, "roads": road_body, "buildings": bl, "water": add_all(water_body),
                     "vegetation": veg_all}
            # НЕ объединять части булевой операцией: они касаются совпадающими гранями на большой
            # площади, и union на таком входе раздувает память до десятков ГБ (завис ПК 2026-12-01).
            # Части не пересекаются — достаточно склейки без булевых.
            whole = None
        else:
            whole = add_all([ground, road_body, veg_body, rim, blds, trees])
            if lab is not None:
                whole = whole - lab
            parts = {"base": whole}
        before = self.report["fixes"]
        before["junk_shells_removed"] = 0
        cleaned = {}
        comps_info = {}
        for k, m in parts.items():
            if m is None or m.is_empty():
                continue
            ev(f"part {k}", m)
            mc, ncomp, nrem = clean_stats(m)
            ev(f"clean {k}", mc)
            before["junk_shells_removed"] += nrem
            comps_info[k] = ncomp
            cleaned[k] = mc
        # проверка «как в слайсере»: сварка вершин по координатам, рёбра ровно на 2 грани
        nm = {}
        for k, m in list(cleaned.items()):
            fixed, n0, n1 = make_slicer_clean(m)
            cleaned[k] = fixed
            nm[k] = {"before": n0, "after": n1}
        self.report["non_manifold_edges"] = nm
        tot0 = sum(v["before"] for v in nm.values())
        tot1 = sum(v["after"] for v in nm.values())
        self.log("3d", f"Slicer check (weld identical vertices): {tot0} non-manifold edges"
                       + (f" -> {tot1} after repair" if tot0 else ""), 88)
        self.parts = cleaned
        if multi:
            ev("compose", None)
            self.whole = Manifold.compose([m for m in cleaned.values() if m is not None and not m.is_empty()])
        else:
            self.whole = cleaned.get("base", whole)
        self.report["timing"]["3d"] = round(tt() - t, 1)
        bb = self.whole.bounding_box()
        self.report["mesh"] = {"triangles": int(self.whole.num_tri()),
                               "components": comps_info,
                               "size_mm": [round(float(bb[3] - bb[0]), 1), round(float(bb[4] - bb[1]), 1), round(float(bb[5]), 1)],
                               "volume_cm3": round(self.whole.volume() / 1000, 1),
                               "scale": f"1:{1 / self.s * 1000:.0f}"}
        self.report["notes"] = self.data.notes
        self.log("3d", f"Mesh ready: {self.whole.num_tri()} triangles", 90)
        return self
