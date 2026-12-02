"""OpenStreetMap через Overpass API: загрузка с кэшем и разбор в общий формат.

© OpenStreetMap contributors, ODbL 1.0.
"""
from __future__ import annotations

import json
import math

import numpy as np
import requests
from shapely import make_valid
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import linemerge

from .common import CACHE, UA, U, fnum, key_of
from .model import Building, MapData, Rail, Road, ROAD_RANK_OSM, road_width_osm

OVERPASS = ["https://overpass-api.de/api/interpreter",
            "https://overpass.private.coffee/api/interpreter",
            "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
            "https://overpass.kumi.systems/api/interpreter"]

QUERY = """
[out:json][timeout:240];
(
  way["building"]({b}); relation["building"]({b});
  way["building:part"]({b}); relation["building:part"]({b});
  way["natural"="water"]({b}); relation["natural"="water"]({b});
  way["waterway"]({b}); relation["waterway"]({b});
  way["landuse"~"reservoir|basin"]({b});
  way["amenity"="fountain"]({b}); node["amenity"="fountain"]({b});
  way["highway"]({b});
  way["area:highway"]({b});
  way["railway"~"^(rail|tram|light_rail|subway|narrow_gauge)$"]({b});
  way["man_made"="bridge"]({b}); relation["man_made"="bridge"]({b});
  way["leisure"~"park|garden|pitch|playground"]({b}); relation["leisure"~"park|garden"]({b});
  way["landuse"~"grass|forest|recreation_ground|meadow|cemetery|village_green|flowerbed"]({b});
  relation["landuse"~"grass|forest"]({b});
  way["natural"~"wood|scrub|grassland|heath|tree_row"]({b}); relation["natural"~"wood|scrub"]({b});
  node["natural"="tree"]({b});
);
out geom;
"""


def fetch(bbox, log=print):
    """bbox = (W, S, E, N). Кэш по округлённому bbox."""
    W, S, E, N = bbox
    k = key_of("osm", QUERY, round(W, 4), round(S, 4), round(E, 4), round(N, 4))   # новый запрос = новый кэш
    f = CACHE / "osm" / f"{k}.json"
    if f.exists():
        log("OSM: cached")
        return json.loads(f.read_text(encoding="utf-8"))
    q = QUERY.format(b=f"{S:.5f},{W:.5f},{N:.5f},{E:.5f}")
    last = None
    for url in OVERPASS:
        try:
            log(f"OSM: Overpass {url.split('/')[2]}…")
            r = requests.post(url, data={"data": q}, headers={"User-Agent": UA}, timeout=90)
            r.raise_for_status()
            js = r.json()
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
            log(f"OSM: {len(js['elements'])} elements")
            return js
        except Exception as e:  # noqa: BLE001
            last = e
            log(f"OSM: {url.split('/')[2]} failed ({type(e).__name__}), trying next mirror")
    log("OSM: all Overpass mirrors failed — falling back to the main OSM API (map call, tiled)")
    try:
        js = fetch_api(bbox, log)
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"OpenStreetMap is unavailable (Overpass: {last}; API: {e})") from e
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps(js, ensure_ascii=False), encoding="utf-8")
    log(f"OSM: {len(js['elements'])} elements (API)")
    return js


API = "https://api.openstreetmap.org/api/0.6/map"


def fetch_api(bbox, log=print, depth=0):
    """Fallback: OSM API map call (≤50 000 nodes per call → recursive quartering).
    Converted to Overpass `out geom` JSON so the parser is shared."""
    import xml.etree.ElementTree as ET
    W, S, E, N = bbox
    r = requests.get(API, params={"bbox": f"{W:.6f},{S:.6f},{E:.6f},{N:.6f}"},
                     headers={"User-Agent": UA}, timeout=180)
    if r.status_code == 400 and depth < 4:          # too many nodes -> split
        mx, my = (W + E) / 2, (S + N) / 2
        parts = [fetch_api(b, log, depth + 1) for b in
                 ((W, S, mx, my), (mx, S, E, my), (W, my, mx, N), (mx, my, E, N))]
        seen, els = set(), []
        for p in parts:
            for e in p["elements"]:
                k = (e["type"], e["id"])
                if k not in seen:
                    seen.add(k)
                    els.append(e)
        return {"elements": els}
    r.raise_for_status()
    root = ET.fromstring(r.content)
    nodes = {}
    els = []
    for n in root.iter("node"):
        nid = int(n.get("id"))
        nodes[nid] = (float(n.get("lat")), float(n.get("lon")))
        tags = {t.get("k"): t.get("v") for t in n.findall("tag")}
        if tags:
            els.append({"type": "node", "id": nid, "lat": nodes[nid][0], "lon": nodes[nid][1], "tags": tags})
    ways = {}
    for w in root.iter("way"):
        wid = int(w.get("id"))
        geom = [{"lat": nodes[int(nd.get("ref"))][0], "lon": nodes[int(nd.get("ref"))][1]}
                for nd in w.findall("nd") if int(nd.get("ref")) in nodes]
        ways[wid] = geom
        tags = {t.get("k"): t.get("v") for t in w.findall("tag")}
        if tags and len(geom) >= 2:
            els.append({"type": "way", "id": wid, "tags": tags, "geometry": geom})
    for rel in root.iter("relation"):
        tags = {t.get("k"): t.get("v") for t in rel.findall("tag")}
        mem = []
        for m in rel.findall("member"):
            if m.get("type") == "way" and int(m.get("ref")) in ways:
                mem.append({"type": "way", "ref": int(m.get("ref")), "role": m.get("role"),
                            "geometry": ways[int(m.get("ref"))]})
        if tags and mem:
            els.append({"type": "relation", "id": int(rel.get("id")), "tags": tags, "members": mem})
    log(f"OSM API: {len(els)} tagged elements" + (f" (part {depth})" if depth else ""))
    return {"elements": els}


# ----------------------------------------------------------------- parsing
def _assemble(ways):
    lines = [LineString(w) for w in ways if len(w) >= 2]
    if not lines:
        return []
    m = linemerge(lines)
    geoms = [m] if m.geom_type == "LineString" else list(m.geoms)
    rings = []
    for g in geoms:
        c = list(g.coords)
        if len(c) >= 4 and c[0] == c[-1]:
            rings.append(c)
        elif len(c) >= 3 and math.dist(c[0], c[-1]) < 5.0:
            rings.append(c + [c[0]])
    return rings


class OSMParser:
    def __init__(self, js, proj):
        self.el = js["elements"]
        self.proj = proj

    def _pts(self, geom):
        lon = np.array([p["lon"] for p in geom])
        lat = np.array([p["lat"] for p in geom])
        x, y = self.proj.xy(lon, lat)
        return list(zip(np.asarray(x).tolist(), np.asarray(y).tolist()))

    def areas(self, pred):
        for e in self.el:
            t = e.get("tags", {})
            if not pred(t):
                continue
            if e["type"] == "way" and "geometry" in e:
                pts = self._pts(e["geometry"])
                if len(pts) >= 4 and pts[0] == pts[-1]:
                    yield make_valid(Polygon(pts)), t
            elif e["type"] == "relation" and t.get("type") in ("multipolygon", "building"):
                outers, inners = [], []
                for m in e.get("members", []):
                    if m.get("type") == "way" and "geometry" in m:
                        (inners if m.get("role") == "inner" else outers).append(self._pts(m["geometry"]))
                ro, ri = _assemble(outers), _assemble(inners)
                if ro:
                    g = U([make_valid(Polygon(r)) for r in ro])
                    if ri:
                        g = g.difference(U([make_valid(Polygon(r)) for r in ri]))
                    yield g, t

    def lines(self, pred):
        for e in self.el:
            t = e.get("tags", {})
            if e["type"] == "way" and "geometry" in e and pred(t):
                pts = self._pts(e["geometry"])
                if len(pts) >= 2:
                    yield LineString(pts), t

    def nodes(self, pred):
        for e in self.el:
            t = e.get("tags", {})
            if e["type"] == "node" and pred(t):
                x, y = self.proj.xy(e["lon"], e["lat"])
                yield (float(x), float(y)), t


LEVEL_H = 3.2
DEFAULT_H = {"garage": 3.0, "garages": 3.0, "shed": 3.0, "kiosk": 3.0, "roof": 4.0, "hut": 3.0,
             "service": 3.0, "toilets": 3.0, "house": 8.0, "detached": 8.0, "church": 18.0,
             "cathedral": 25.0, "chapel": 8.0, "apartments": 16.0, "residential": 13.0,
             "commercial": 13.0, "office": 16.0, "retail": 8.0, "public": 13.0, "hotel": 20.0,
             "industrial": 10.0, "construction": 6.0}


def _height(t, opts):
    lvl_h = opts.get("level_height_m", LEVEL_H)
    h = fnum(t.get("height"))
    has = h is not None
    lv = fnum(t.get("building:levels"))
    rh = fnum(t.get("roof:height"))
    rlv = fnum(t.get("roof:levels"))
    if rh is None and rlv is not None:
        rh = rlv * lvl_h * 0.8
    if h is None and lv is not None:
        h = lv * lvl_h + (rh or 0.0)
        has = True
    if h is None:
        kind = t.get("building") or t.get("building:part") or "yes"
        h = DEFAULT_H.get(kind, opts.get("default_height_m", 10.0))
    mh = fnum(t.get("min_height"))
    if mh is None:
        ml = fnum(t.get("building:min_level"))
        mh = ml * lvl_h if ml is not None else 0.0
    return h, mh, rh or 0.0, has


def water_kind(t):
    if t.get("amenity") == "fountain" or t.get("water") in ("fountain", "reflecting_pool"):
        return "fountain"
    if t.get("water") in ("river", "canal", "stream", "oxbow") or t.get("waterway") in ("riverbank", "canal"):
        return "river"
    return "lake"


def veg_kind(t):
    if t.get("landuse") == "forest" or t.get("natural") == "wood":
        return "forest"
    if t.get("leisure") in ("park", "garden"):
        return "park"
    if t.get("natural") in ("scrub", "heath"):
        return "scrub"
    return "grass"


def parse(js, proj, data: MapData, opts, layers=("buildings", "roads", "water", "vegetation")):
    P = OSMParser(js, proj)
    if "buildings" in layers:
        for g, t in P.areas(lambda t: "building" in t or "building:part" in t):
            if g.is_empty or g.area < 1.0:
                continue
            is_part = "building:part" in t and "building" not in t
            if (t.get("building") == "no" and not is_part) or (is_part and t.get("building:part") == "no"):
                continue
            if t.get("location") == "underground" or str(t.get("layer", "0")).startswith("-"):
                continue
            h, mh, rh, has = _height(t, opts)
            data.buildings.append(Building(g, h, mh, t.get("roof:shape", "flat"), rh, is_part, has, "osm"))
    if "water" in layers:
        for g, t in P.areas(lambda t: t.get("natural") == "water" or t.get("waterway") == "riverbank"
                            or t.get("landuse") in ("reservoir", "basin") or t.get("amenity") == "fountain"):
            if t.get("tunnel") or t.get("covered") == "yes" or t.get("location") == "underground":
                continue
            data.water.append((g, water_kind(t)))
        for (x, y), t in P.nodes(lambda t: t.get("amenity") == "fountain"):
            data.water.append((Point(x, y).buffer(3.0, quad_segs=6), "fountain"))
    if "roads" in layers:
        for ln, t in P.lines(lambda t: "highway" in t):
            if t.get("area") == "yes":
                continue
            hw = t.get("highway")
            rank = ROAD_RANK_OSM.get(hw)
            if rank is None:
                continue
            tunnel = t.get("tunnel") in ("yes", "building_passage") or str(t.get("layer", "0")).startswith("-")
            w = road_width_osm(t)
            bridge = bool(t.get("bridge")) and t.get("bridge") != "no"
            data.roads.append(Road(ln, rank, w, bridge=bridge, tunnel=tunnel, src="osm"))
        for ln, t in P.lines(lambda t: t.get("railway") in ("rail", "tram", "light_rail", "subway", "narrow_gauge")):
            if t.get("tunnel") not in (None, "no") or t.get("location") == "underground"                     or str(t.get("layer", "0")).startswith("-"):
                continue
            data.rails.append(Rail(ln, t["railway"],
                                   service=t.get("service") in ("siding", "yard", "spur", "crossover"),
                                   bridge=t.get("bridge") not in (None, "no")))
        for g, t in P.areas(lambda t: t.get("man_made") == "bridge"):
            data.bridges.append(g)
    if "vegetation" in layers:
        for g, t in P.areas(lambda t: t.get("leisure") in ("park", "garden")
                            or t.get("landuse") in ("grass", "forest", "recreation_ground", "meadow",
                                                    "cemetery", "village_green", "flowerbed")
                            or t.get("natural") in ("wood", "scrub", "grassland", "heath")):
            data.vegetation.append((g, veg_kind(t)))
        for (x, y), t in P.nodes(lambda t: t.get("natural") == "tree"):
            data.trees.append((x, y))
        for ln, t in P.lines(lambda t: t.get("natural") == "tree_row"):
            n = max(2, int(ln.length / 8))
            for i in range(n + 1):
                p = ln.interpolate(i / n, normalized=True)
                data.trees.append((p.x, p.y))
    # вода-линии (реки без полигонов) — запасной вариант
    if "water" in layers:
        for ln, t in P.lines(lambda t: t.get("waterway") in ("river", "canal")):
            if t.get("tunnel") or str(t.get("layer", "0")).startswith("-"):
                continue
            w = fnum(t.get("width")) or (25.0 if t.get("waterway") == "river" else 8.0)
            data.water_lines.append((ln, w))
    return data
