"""Рельеф: Copernicus DEM GLO-30 (AWS Open Data), мозаика тайлов, очистка DSM от зданий.

Copernicus DEM GLO-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018,
provided under COPERNICUS by the European Union and ESA.
"""
from __future__ import annotations

import math

import numpy as np
import requests
import shapely
from scipy.interpolate import griddata
from scipy.ndimage import gaussian_filter, grey_opening, map_coordinates

from .common import CACHE, UA

BASE = "https://copernicus-dem-30m.s3.amazonaws.com"


def tile_name(lat_i, lon_i):
    ns = "N" if lat_i >= 0 else "S"
    ew = "E" if lon_i >= 0 else "W"
    return f"Copernicus_DSM_COG_10_{ns}{abs(lat_i):02d}_00_{ew}{abs(lon_i):03d}_00_DEM"


class Tile:
    def __init__(self, path):
        import tifffile
        with tifffile.TiffFile(path) as tf:
            page = tf.pages[0]
            self.z = page.asarray().astype(np.float64)
            scale = page.tags["ModelPixelScaleTag"].value
            tie = page.tags["ModelTiepointTag"].value
            gk = tf.geotiff_metadata or {}
        self.dx, self.dy = scale[0], scale[1]
        self.lon0 = tie[3] - tie[0] * self.dx
        self.lat0 = tie[4] + tie[1] * self.dy
        self.off = 0.5 if int(gk.get("GTRasterTypeGeoKey", 1)) == 1 else 0.0

    def sample(self, lon, lat):
        col = (lon - self.lon0) / self.dx - self.off
        row = (self.lat0 - lat) / self.dy - self.off
        return map_coordinates(self.z, [row, col], order=1, mode="nearest")


def fetch_tiles(W, S, E, N, log=print):
    tiles = {}
    for la in range(math.floor(S), math.floor(N) + 1):
        for lo in range(math.floor(W), math.floor(E) + 1):
            name = tile_name(la, lo)
            f = CACHE / "dem" / f"{name}.tif"
            miss = CACHE / "dem" / f"{name}.missing"
            if miss.exists():
                tiles[(la, lo)] = None
                continue
            if not f.exists():
                log(f"Terrain: downloading {name} (~30 MB)…")
                r = requests.get(f"{BASE}/{name}/{name}.tif", headers={"User-Agent": UA}, stream=True, timeout=300)
                if r.status_code == 404 or r.status_code == 403:
                    f.parent.mkdir(parents=True, exist_ok=True)
                    miss.write_text("ocean / no tile")
                    tiles[(la, lo)] = None
                    continue
                r.raise_for_status()
                f.parent.mkdir(parents=True, exist_ok=True)
                tmp = f.with_suffix(".part")
                with open(tmp, "wb") as fh:
                    for ch in r.iter_content(1 << 20):
                        fh.write(ch)
                tmp.replace(f)
            tiles[(la, lo)] = Tile(f)
    return tiles


class DEM:
    """Мозаика: выборка из нужного тайла, океан (нет тайла) = 0 м."""

    def __init__(self, tiles):
        self.tiles = tiles
        any_t = next((t for t in tiles.values() if t is not None), None)
        self.dx = any_t.dx if any_t else 1 / 3600
        self.dy = any_t.dy if any_t else 1 / 3600

    def sample(self, lon, lat):
        lon = np.asarray(lon, float)
        lat = np.asarray(lat, float)
        out = np.zeros(lon.shape)
        la_i = np.floor(lat).astype(int)
        lo_i = np.floor(lon).astype(int)
        for (la, lo), t in self.tiles.items():
            m = (la_i == la) & (lo_i == lo)
            if not m.any() or t is None:
                continue
            out[m] = t.sample(lon[m], lat[m])
        return out


class DTM:
    """Рельеф без зданий и крон: регулярная сетка в локальных метрах."""

    def __init__(self, dem: DEM, proj, half_w, half_h, buildings, trees, water, step=None, log=print,
                 smooth=0.9):
        step = step or max(dem.dy * 111320.0, 15.0)
        R = math.hypot(half_w, half_h) + 3 * step
        xs = np.arange(-R, R + step, step)
        ys = np.arange(-R, R + step, step)
        X, Y = np.meshgrid(xs, ys)
        lon, lat = proj.lonlat(X, Y)
        z = dem.sample(np.asarray(lon), np.asarray(lat))
        n = 4
        offs = (np.arange(n) + 0.5) / n - 0.5
        bc = np.zeros_like(z)
        tc = np.zeros_like(z)
        wc = np.zeros_like(z)
        for g in (buildings, trees, water):
            if not g.is_empty:
                shapely.prepare(g)
        for oy in offs:
            for ox in offs:
                xx, yy = X + ox * step, Y + oy * step
                if not buildings.is_empty:
                    bc += shapely.contains_xy(buildings, xx, yy)
                if not trees.is_empty:
                    tc += shapely.contains_xy(trees, xx, yy)
                if not water.is_empty:
                    wc += shapely.contains_xy(water, xx, yy)
        bc /= n * n
        tc /= n * n
        wc /= n * n
        valid = (bc < 0.15) & (tc < 0.5)
        if valid.sum() < 8:
            valid = np.ones_like(valid, bool)
        pts = np.column_stack([X[valid], Y[valid]])
        allp = np.column_stack([X.ravel(), Y.ravel()])
        zi = griddata(pts, z[valid], allp, method="linear")
        zn = griddata(pts, z[valid], allp, method="nearest")
        zi = np.where(np.isnan(zi), zn, zi).reshape(z.shape)
        wm = wc > 0.6
        self.water_level = float(np.percentile(z[wm], 25)) if wm.sum() >= 3 else float(np.percentile(zi, 2))
        zi = np.where(wc > 0.5, self.water_level, zi)
        zi = np.maximum(zi, self.water_level)
        zi = grey_opening(zi, size=(3, 3))
        self.z = gaussian_filter(zi, sigma=smooth) if smooth > 0 else zi
        self.x0, self.y0, self.step = xs[0], ys[0], step
        self.valid_frac = float(valid.mean())
        log(f"Terrain: {step:.0f} m grid, open samples {self.valid_frac:.0%}, "
            f"{self.z.min():.1f}…{self.z.max():.1f} m, water {self.water_level:.1f} m")

    def __call__(self, x, y):
        x = np.asarray(x, float)
        y = np.asarray(y, float)
        c = (x - self.x0) / self.step
        r = (y - self.y0) / self.step
        return map_coordinates(self.z, [r.ravel(), c.ravel()], order=3, mode="nearest").reshape(np.shape(x))
