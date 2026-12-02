"""Яндекс Карты: векторные тайлы vmap3, 3D-модели (glb) и детальные меши (YTM0).

ВНИМАНИЕ: открытой выгрузки у Яндекса нет, условия сервиса запрещают автоматическое
извлечение данных. Только для личных экспериментов. Запросы по одному с паузой,
кэш на диске, при капче/403/429 — немедленная остановка (капчу не обходим).

Формат тайла (gzip+protobuf, своя схема разобрана своим декодером):
 1 — log2(extent); 2 — вершины (zigzag-дельты); 3 — число вершин в части; 4 — наборы имён;
 5 — значения; 6 — слои {1: имя, 2: объекты}. Объект: 3 — полигон, 5 — id, 6 — свойства,
 7 — мета (7.26 — glb-модели слоя model_a; 18 — детальный меш здания {1: id, 2: bbox zigzag}).
Сетка тайлов — EPSG:3395.
"""
from __future__ import annotations

import math
import struct

import numpy as np
from shapely import make_valid
from shapely.geometry import LineString, MultiPoint, Polygon

from .common import CACHE, Throttle, U
from .model import Building, Landmark, MapData, Road

HOST = "https://core-renderer-tiles.maps.yandex.net"
HEAD = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
        "Referer": "https://yandex.ru/maps/", "Accept-Encoding": "gzip"}
R = 6378137.0
E = 0.0818191908426
HALF = math.pi * R
Z = 15
YDIR = CACHE / "yandex"
_throttle = Throttle(1.2)
SEAM_CLOSE_M = 0.06

# class -> ранг (см. model.RANK_NAMES), ширина м
RANK_Y = {"1": 1, "2": 1, "3": 2, "4": 2, "5": 3, "6": 4, "7": 5, "8": 6,
          "7_pedestrian": 7, "10_pedestrian": 8, "10_park": 8, "stairs": 8, "crosswalk": 8}
WIDTH_Y = {1: 24.0, 2: 18.0, 3: 14.0, 4: 11.0, 5: 8.0, 6: 5.0, 7: 6.0, 8: 3.0}


class Blocked(RuntimeError):
    pass


# ---------------------------------------------------------------- EPSG:3395
def ll2m(lon, lat):
    p = np.radians(lat)
    es = E * np.sin(p)
    return R * np.radians(lon), R * np.log(np.tan(np.pi / 4 + p / 2) * ((1 - es) / (1 + es)) ** (E / 2))


def m2ll(x, y):
    t = np.exp(-np.asarray(y, float) / R)
    p = np.pi / 2 - 2 * np.arctan(t)
    for _ in range(12):
        es = E * np.sin(p)
        p = np.pi / 2 - 2 * np.arctan(t * ((1 - es) / (1 + es)) ** (E / 2))
    return np.degrees(np.asarray(x, float) / R), np.degrees(p)


def tile_size(z):
    return 2 * HALF / 2 ** z


def tile_of(lon, lat, z):
    x, y = ll2m(lon, lat)
    s = tile_size(z)
    return int((x + HALF) // s), int((HALF - y) // s)


def close_seams(g, r=SEAM_CLOSE_M):
    if g is None or g.is_empty:
        return g
    return g.buffer(r, join_style="mitre", mitre_limit=5).buffer(-r, join_style="mitre", mitre_limit=5)


# ---------------------------------------------------------------- protobuf
def varint(b, i):
    r = s = 0
    while True:
        c = b[i]
        i += 1
        r |= (c & 0x7F) << s
        s += 7
        if c < 0x80:
            return r, i


def parse(b):
    i, out, n = 0, [], len(b)
    while i < n:
        k, i = varint(b, i)
        f, w = k >> 3, k & 7
        if w == 0:
            v, i = varint(b, i)
        elif w == 1:
            v, i = b[i:i + 8], i + 8
        elif w == 5:
            v, i = b[i:i + 4], i + 4
        elif w == 2:
            ln, i = varint(b, i)
            v, i = b[i:i + ln], i + ln
        else:
            raise ValueError(f"wiretype {w}")
        out.append((f, w, v))
    if i != n:
        raise ValueError("truncated")
    return out


def varints(b):
    i, o = 0, []
    while i < len(b):
        v, i = varint(b, i)
        o.append(v)
    return o


def zz(n):
    return (n >> 1) ^ -(n & 1)


def _value(msg):
    p = parse(msg)
    if not p:
        return None
    a, w, v = p[0]
    if a == 1:
        return v.decode("utf-8", "replace")
    if a == 8:
        inner = parse(v) if v else []
        return inner[0][2].decode("utf-8", "replace") if inner else ""
    if a == 5:
        return struct.unpack("<f", v)[0]
    if a == 2:
        return zz(v)
    if a == 6:
        return bool(v)
    if isinstance(v, (bytes, bytearray)):
        return "hex:" + v.hex()
    return v


def decode(buf):
    top = parse(buf)
    ext_log = next((v for f, w, v in top if f == 1), 12)
    G = varints(next((v for f, w, v in top if f == 2), b""))
    C = varints(next((v for f, w, v in top if f == 3), b""))
    keys = [[x[2].decode("utf-8", "replace") for x in parse(v)] for f, w, v in top if f == 4]
    vals = [_value(v) for f, w, v in top if f == 5]
    parts, k = [], 0
    for n in C:
        x = y = 0
        ring = []
        for _ in range(n):
            x += zz(G[k])
            y += zz(G[k + 1])
            k += 2
            ring.append((x, y))
        parts.append(ring)
    pi, feats = 0, []
    for f, w, v in top:
        if f != 6:
            continue
        L = parse(v)
        layer = L[0][2].decode("utf-8", "replace")
        for f2, w2, v2 in L[1:]:
            if f2 != 2:
                continue
            fe = {"layer": layer}
            for a, wa, va in parse(v2):
                if a == 1:
                    fe["type"], fe["parts"] = "point", parts[pi]
                    pi += 1
                elif a == 2:
                    d = {x[0]: x[2] for x in parse(va)}
                    fe["type"], fe["parts"] = "line", parts[pi:pi + d[1]]
                    pi += d[1]
                elif a == 3:
                    d = {x[0]: x[2] for x in parse(va)}
                    rcs = d.get(1, b"")
                    rcs = varints(rcs) if isinstance(rcs, (bytes, bytearray)) else [rcs]
                    polys_, j = [], pi
                    for rc in rcs:
                        polys_.append(parts[j:j + rc])
                        j += rc
                    fe["type"], fe["parts"] = "polygon", polys_
                    pi = j + d.get(2, 0)
                elif a == 5:
                    fe["id"] = va
                elif a == 6:
                    d = {x[0]: x[2] for x in parse(va)}
                    idx = varints(d[2]) if isinstance(d.get(2), (bytes, bytearray)) else [d.get(2)]
                    fe["props"] = {kk: vals[i] for kk, i in zip(keys[d[1]], idx)}
                elif a == 7:
                    fe["meta"] = va
            feats.append(fe)
    return 1 << ext_log, feats


# ---------------------------------------------------------------- fetch
_session = None


def _get(url, path, expect, log):
    global _session
    if path.exists():
        return path.read_bytes()
    miss = path.with_suffix(path.suffix + ".404")
    if miss.exists():
        return None
    import requests
    if _session is None:
        _session = requests.Session()
        _session.headers.update(HEAD)
    _throttle.wait()
    r = _session.get(url, timeout=60)
    ct = r.headers.get("Content-Type", "")
    if r.status_code == 404:
        path.parent.mkdir(parents=True, exist_ok=True)
        miss.write_text("404")
        return None
    if r.status_code in (403, 429) or "html" in ct or expect not in ct:
        raise Blocked(f"Yandex answered {r.status_code} ({ct}) — looks like a captcha or a block. "
                      f"Download stopped; nothing is bypassed. Try later or switch the provider.")
    r.raise_for_status()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(r.content)
    return r.content


def fetch(bbox, log=print, models=True, meshes=True):
    """Тайлы z15 + модели/меши для bbox. Возвращает список путей тайлов."""
    W, S, E_, N = bbox
    x1, y1 = tile_of(W, N, Z)
    x2, y2 = tile_of(E_, S, Z)
    tiles = []
    n_new = 0
    for y in range(y1, y2 + 1):
        for x in range(x1, x2 + 1):
            p = YDIR / "tiles" / f"z{Z}_{x}_{y}.pbf"
            had = p.exists()
            b = _get(f"{HOST}/vmap3/tiles?lang=ru_RU&x={x}&y={y}&z={Z}&zmin={Z}&zmax=21", p, "protobuf", log)
            n_new += 0 if had else 1
            if b is not None:
                tiles.append((x, y, p))
    log(f"Yandex: {len(tiles)} tiles ({n_new} new)")
    return tiles


def _tile_conv(x, y, ext):
    s = tile_size(Z)
    cx = -HALF + (x + 0.5) * s
    cy = HALF - (y + 0.5) * s
    k = s / ext

    def conv(ring):
        a = np.asarray(ring, float)
        return m2ll(cx + a[:, 0] * k, cy - a[:, 1] * k)
    return conv


def _poly(fe_parts, conv, proj):
    out = []
    for poly in fe_parts:
        rings = []
        for r in poly:
            if len(r) < 3:
                continue
            lon, lat = conv(r)
            X, Y = proj.xy(lon, lat)
            rings.append(list(zip(np.asarray(X).tolist(), np.asarray(Y).tolist())))
        if rings and len(rings[0]) >= 3:
            out.append(make_valid(Polygon(rings[0], [h for h in rings[1:] if len(h) >= 3])))
    return out


def model_refs(meta):
    out = []
    for c, wc, vc in parse(meta):
        if c == 26:
            for d, wd, vd in parse(vc):
                m = dict((x[0], x[2]) for x in parse(vd))
                mat = struct.unpack("<12f", m[2]) if 2 in m else None
                out.append((m[1].decode(), mat))
    return out


def parse_tiles(tiles, proj, data: MapData, opts, log=print, layers=("buildings", "roads", "vegetation"),
                frame=None):
    """Разбор тайлов в общий формат. frame — shapely (м) для отбора мешей/моделей."""
    groups = {}
    hd_road, hd_div, lawn, car_lines, hd_bridge = [], [], [], [], []
    model_feats, mesh_feats = [], []
    for x, y, p in tiles:
        ext, feats = decode(p.read_bytes())
        conv = _tile_conv(x, y, ext)
        for fe in feats:
            L = fe["layer"]
            pr = fe.get("props") or {}
            t = fe.get("type")
            if L == "building" and t == "polygon" and "buildings" in layers:
                if str(pr.get("under_road", "0")) not in ("0", "False", "None", ""):
                    continue
                key = (fe.get("id"), pr.get("feature_id"), pr.get("height"))
                gs = _poly(fe["parts"], conv, proj)
                groups.setdefault(key, {"g": [], "pr": pr})["g"] += gs
                if fe.get("meta"):
                    m18 = [v for a, w, v in parse(fe["meta"]) if a == 18]
                    if m18:
                        inner = dict((a, v) for a, w, v in parse(parse(m18[0])[0][2]))
                        bb = dict((a, zz(v)) for a, w, v in parse(inner[2]))
                        mesh_feats.append({"mesh_id": inner[1].decode(), "x": x, "y": y, "ext": ext,
                                           "bbox": (bb.get(1, 0), bb.get(2, 0), bb.get(3, 0), bb.get(4, 0)),
                                           "height": float(pr.get("height") or 0), "geom": gs,
                                           "kind": pr.get("ft_type_name", "")})
            elif L == "model_a" and t == "polygon" and fe.get("meta") and "buildings" in layers:
                for name, mat in model_refs(fe["meta"]):
                    if "_light_" in name:
                        model_feats.append({"name": name, "mat": mat, "x": x, "y": y,
                                            "geom": _poly(fe["parts"], conv, proj)})
            elif L == "hd_road_surface" and t == "polygon" and "roads" in layers:
                if str(pr.get("z_level", 0)) not in ("0",) and pr.get("struct") != "bridge":
                    continue
                tp = pr.get("type")
                if pr.get("struct") == "bridge":
                    hd_bridge += _poly(fe["parts"], conv, proj)
                if tp in ("road", "service_area"):
                    hd_road += _poly(fe["parts"], conv, proj)
                elif tp in ("divider", "island"):
                    hd_div += _poly(fe["parts"], conv, proj)
            elif L in ("vegetation", "vegetation_planned", "hd_road_vegetation") and t == "polygon"                     and "vegetation" in layers:
                ft = str(pr.get("ft_type_name", ""))
                kind = "park" if L == "vegetation_planned" or "park" in ft else "lawn" if "lawn" in ft else "grass"
                for g in _poly(fe["parts"], conv, proj):
                    lawn.append((g, kind))
            elif L == "road" and t == "line" and "roads" in layers:
                if pr.get("struct") == "tunnel" or int(pr.get("zlev", 0) or 0) < 0:
                    continue
                cls = str(pr.get("class"))
                rank = RANK_Y.get(cls)
                if rank is None:
                    continue
                hd = str(pr.get("hd_covered")) == "1"
                for part in fe["parts"]:
                    if len(part) < 2:
                        continue
                    lon, lat = conv(part)
                    X, Y = proj.xy(lon, lat)
                    ln = LineString(list(zip(np.asarray(X).tolist(), np.asarray(Y).tolist())))
                    car_lines.append((ln, rank, hd, pr.get("struct") == "bridge"))
    # здания
    for (fid, feat_id, h), d in groups.items():
        g = close_seams(U(d["g"]).buffer(0))
        if g.is_empty or g.area < 1.0:
            continue
        data.buildings.append(Building(g, float(h or 3), 0.0, "flat", 0.0, False, True, "yandex"))
    # дороги: HD-полигоны (с рангом по ближайшей оси) + линии без HD
    if "roads" in layers:
        hd_u = close_seams(U(hd_road))
        div_u = close_seams(U(hd_div))
        data.road_islands = div_u
        if not hd_u.is_empty:
            # ранг HD-полигона = лучший ранг осей, проходящих по нему
            hd_lines = [(ln, rk) for ln, rk, hd, br in car_lines if hd]
            for p in (hd_u.geoms if hasattr(hd_u, "geoms") else [hd_u]):
                rk = min((rk for ln, rk in hd_lines if ln.intersects(p)), default=3)
                data.roads.append(Road(p, rk, 0.0, src="yandex-hd"))
        for ln, rk, hd, br in car_lines:
            if br:      # пролёт моста — любой класс, включая пешеходные и покрытые HD-полигонами
                data.bridges.append(ln.buffer(WIDTH_Y[rk] / 2, cap_style="flat"))
            if hd and rk <= 6:
                continue
            data.roads.append(Road(ln, rk, WIDTH_Y[rk], bridge=br, src="yandex"))
        data.bridges += hd_bridge
    if "vegetation" in layers:
        # один и тот же газон режется на куски по границам тайлов: сначала объединяем
        # по виду, потом закрываем щели в стыках
        for k in sorted(set(k for _, k in lawn)):
            g = close_seams(U([g for g, kk in lawn if kk == k]).buffer(0))
            for part in (g.geoms if hasattr(g, "geoms") else [g]):
                if not part.is_empty and part.area >= 1.0:
                    data.vegetation.append((part, k))
    data._y_models = model_feats
    data._y_meshes = mesh_feats
    log(f"Yandex: {len(data.buildings)} buildings, {len(mesh_feats)} detailed meshes, {len(model_feats)} models")
    return data


def fetch_landmarks(data: MapData, proj, frame_m, log=print, use_models=True, use_meshes=True):
    """Скачать и привязать glb-модели и YTM0-меши, попадающие в кадр."""
    from . import landmarks as lmk
    out = []
    if use_models:
        seen = set()
        for m in getattr(data, "_y_models", []):
            if m["name"] in seen:
                continue
            g = U(m["geom"])
            if g.is_empty or not g.intersects(frame_m):
                continue
            seen.add(m["name"])
            f = YDIR / "models" / f"{m['name']}.glb"
            if _get(f"{HOST}/vmap3/models?id={m['name']}&format=glb", f, "gltf", log) is None:
                continue
            V, F, js = lmk.load_glb(f)
            P = lmk.place_glb(V, m["mat"], Z, m["x"], m["y"], proj)
            nm = (js.get("nodes", [{}])[0].get("name") or m["name"])
            out.append(Landmark(nm, P, F, g, MultiPoint(P[:, :2]).convex_hull, "yandex-glb"))
    if use_meshes:
        from . import ytm
        seen = set()
        for mb in getattr(data, "_y_meshes", []):
            if mb["mesh_id"] in seen:
                continue
            g = U(mb["geom"])
            if g.is_empty or not g.intersects(frame_m):
                continue
            if any(g.intersection(o.hull).area > 0.5 * g.area for o in out):
                continue
            seen.add(mb["mesh_id"])
            f = YDIR / "meshes" / f"{mb['mesh_id']}.ytm"
            b = _get(f"{HOST}/vmap3/meshes?id={mb['mesh_id']}", f, "3dmesh", log)
            if b is None:
                continue
            comps = ytm.decode(b)
            Vs, Fs, base = [], [], 0
            for V, F in comps:
                Vs.append(V)
                Fs.append(F + base)
                base += len(V)
            if not Vs:
                continue
            V = np.concatenate(Vs)
            F = np.concatenate(Fs)
            s = tile_size(Z)
            cx = -HALF + (mb["x"] + 0.5) * s
            cy = HALF - (mb["y"] + 0.5) * s
            k = s / mb["ext"]
            x0, y0, x1, y1 = mb["bbox"]
            lon, lat = m2ll(cx + (x0 + V[:, 0] * (x1 - x0)) * k, cy - (y1 - V[:, 1] * (y1 - y0)) * k)
            X, Y = proj.xy(lon, lat)
            P = np.column_stack([np.asarray(X), np.asarray(Y), V[:, 2] * mb["height"]])
            out.append(Landmark(f"mesh:{mb['kind']}", P, F, g, MultiPoint(P[:, :2]).convex_hull, "yandex-mesh"))
    data.landmarks += out
    # здания Яндекса под моделями убираем
    if out:
        keep = []
        for b in data.buildings:
            if b.src == "yandex" and any(b.geom.intersection(lm.footprint if lm.footprint is not None else lm.hull).area
                                         > 0.5 * b.geom.area for lm in out):
                continue
            keep.append(b)
        data.buildings = keep
    log(f"Yandex: {len(out)} 3D models in frame")
    return out
