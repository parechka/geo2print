"""Общий формат данных карты — независимо от провайдера. Всё в локальных метрах."""
from __future__ import annotations

from dataclasses import dataclass, field

from .common import fnum

# Ранг дороги: 1 магистраль … 6 сервисная, 7 пешеходная улица, 8 тротуары/тропинки/лестницы.
RANK_NAMES = {1: "Магистрали", 2: "Главные", 3: "Второстепенные", 4: "Третьестепенные",
              5: "Жилые улицы", 6: "Сервисные проезды", 7: "Пешеходные улицы", 8: "Тротуары и тропинки"}

ROAD_RANK_OSM = {
    "motorway": 1, "trunk": 1, "motorway_link": 1, "trunk_link": 1,
    "primary": 2, "primary_link": 2,
    "secondary": 3, "secondary_link": 3,
    "tertiary": 4, "tertiary_link": 4,
    "residential": 5, "unclassified": 5, "living_street": 5, "road": 5,
    "service": 6,
    "pedestrian": 7,
    "footway": 8, "path": 8, "cycleway": 8, "steps": 8, "track": 8, "bridleway": 8, "corridor": 8,
}
_W_OSM = {1: 24.0, 2: 18.0, 3: 14.0, 4: 11.0, 5: 7.5, 6: 4.5, 7: 8.0, 8: 2.5}


def road_width_osm(t):
    hw = t.get("highway")
    rank = ROAD_RANK_OSM.get(hw, 6)
    w = fnum(t.get("width"))
    if w is None:
        w = _W_OSM[rank]
        lanes = fnum(t.get("lanes"))
        if lanes and rank <= 4:
            w = max(w, lanes * 3.5 + 2)
        if hw and hw.endswith("_link"):
            w = min(w, 9.0)
    return w


@dataclass
class Building:
    geom: object            # shapely (м)
    height: float           # м над землёй
    min_height: float = 0.0
    roof_shape: str = "flat"
    roof_height: float = 0.0
    is_part: bool = False
    has_height: bool = False
    src: str = "osm"


@dataclass
class Road:
    geom: object            # LineString (ось) или Polygon (проезжая часть, HD)
    rank: int
    width: float = 0.0      # м, для линий
    bridge: bool = False
    tunnel: bool = False
    src: str = "osm"


@dataclass
class Rail:
    geom: object            # LineString (м)
    kind: str               # rail | light_rail | tram | subway | narrow_gauge
    service: bool = False   # пути станций и депо: siding / yard / spur / crossover
    bridge: bool = False


@dataclass
class Landmark:
    name: str
    P: object               # (N,3) локальные метры, z от основания
    F: object               # (M,3)
    footprint: object       # shapely (м) или None
    hull: object
    src: str = "yandex"


@dataclass
class MapData:
    buildings: list = field(default_factory=list)
    landmarks: list = field(default_factory=list)
    roads: list = field(default_factory=list)
    road_islands: object = None          # разделители/островки (полигоны), Яндекс HD
    rails: list = field(default_factory=list)        # Rail
    bridges: list = field(default_factory=list)      # shapely (м): пролёты мостов любого источника
    water: list = field(default_factory=list)        # (Polygon, kind: river|lake|fountain)
    water_lines: list = field(default_factory=list)  # (LineString, width м)
    vegetation: list = field(default_factory=list)   # (Polygon, kind: park|forest|grass|scrub|lawn)
    trees: list = field(default_factory=list)        # (x, y)
    notes: list = field(default_factory=list)
