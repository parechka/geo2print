"""Общее: проекция, кэш, HTTP, геометрические утилиты."""
from __future__ import annotations

import hashlib
import json
import math
import time
from pathlib import Path

import numpy as np
from pyproj import Transformer
from shapely.geometry import MultiPolygon, Polygon
from shapely.ops import unary_union

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / "cache"
OUT = ROOT / "out"
UA = "geo2print/1.0 (local tool; python-requests)"


class Proj:
    """Локальная поперечная Меркатора с центром в центре кадра (метры, Y на истинный север)."""

    def __init__(self, lat0: float, lon0: float):
        self.lat0, self.lon0 = lat0, lon0
        crs = (f"+proj=tmerc +lat_0={lat0} +lon_0={lon0} +k=1 +x_0=0 +y_0=0 "
               f"+ellps=WGS84 +units=m +no_defs")
        self.fwd = Transformer.from_crs("EPSG:4326", crs, always_xy=True)
        self.inv = Transformer.from_crs(crs, "EPSG:4326", always_xy=True)

    def xy(self, lon, lat):
        return self.fwd.transform(lon, lat)

    def lonlat(self, x, y):
        return self.inv.transform(x, y)


def bbox_of_frame(lat, lon, w_m, h_m, rot_deg=0.0, margin=0.0):
    """lon/lat bbox (W,S,E,N), покрывающий повернутый кадр с запасом."""
    r = math.hypot(w_m, h_m) / 2 + margin if rot_deg else max(w_m, h_m) / 2 + margin
    hw = (w_m / 2 + margin) if not rot_deg else r
    hh = (h_m / 2 + margin) if not rot_deg else r
    dlat = hh / 111320.0
    dlon = hw / (111320.0 * math.cos(math.radians(lat)))
    return lon - dlon, lat - dlat, lon + dlon, lat + dlat


def key_of(*parts) -> str:
    return hashlib.sha1(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


class Throttle:
    def __init__(self, pause):
        self.pause = pause
        self.last = 0.0

    def wait(self):
        dt = time.time() - self.last
        if dt < self.pause:
            time.sleep(self.pause - dt)
        self.last = time.time()


def polys(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    if isinstance(g, MultiPolygon):
        return list(g.geoms)
    out = []
    for gg in getattr(g, "geoms", []):
        out += polys(gg)
    return out


def U(gs):
    gs = [g for g in gs if g is not None and not g.is_empty]
    return unary_union(gs) if gs else Polygon()


def opening(g, r):
    if g.is_empty or r <= 0:
        return g
    return g.buffer(-r, join_style="mitre", mitre_limit=2).buffer(r, join_style="mitre", mitre_limit=2)


def closing(g, r):
    if g.is_empty or r <= 0:
        return g
    return g.buffer(r, join_style="mitre", mitre_limit=3).buffer(-r, join_style="mitre", mitre_limit=3)


def fill_holes(g, min_area):
    out = []
    for p in polys(g):
        keep = [h for h in p.interiors if Polygon(h).area >= min_area]
        out.append(Polygon(p.exterior, keep))
    return U(out)


def drop_small(g, min_area):
    return U([p for p in polys(g) if p.area >= min_area])


_num = __import__("re").compile(r"[-+]?\d+(?:[.,]\d+)?")


def fnum(v):
    if v is None:
        return None
    m = _num.search(str(v))
    if not m:
        return None
    x = float(m.group(0).replace(",", "."))
    if "ft" in str(v) or "'" in str(v):
        x *= 0.3048
    return x


def np32(a):
    return np.ascontiguousarray(np.asarray(a, np.float32))
