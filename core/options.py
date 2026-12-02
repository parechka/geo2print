"""Options schema: single source for the generator and the UI (EN default, RU alternative).

Types: num (slider + field), bool, select, multi, text. Texts are {"en": ..., "ru": ...}.
`tip` = hover/focus tooltip (every option has one); choices carry their own tips.
The generator is printer-agnostic: no printer, filament or slicer assumptions.
"""
from __future__ import annotations

S = []


def L(en, ru):
    return {"en": en, "ru": ru}


E = L("", "")


def g(gid, title, items, tip=None):
    S.append({"id": gid, "title": title, "tip": tip or E, "items": items})


def num(k, label, d, lo, hi, step, unit="", tip=None, **kw):
    return {"key": k, "type": "num", "label": label, "default": d, "min": lo, "max": hi,
            "step": step, "unit": unit, "tip": tip or E, **kw}


def boo(k, label, d, tip=None, **kw):
    return {"key": k, "type": "bool", "label": label, "default": d, "tip": tip or E, **kw}


def _ch(choices):
    return [{"v": c[0], "t": c[1], "tip": c[2] if len(c) > 2 else E} for c in choices]


def sel(k, label, d, choices, tip=None, **kw):
    return {"key": k, "type": "select", "label": label, "default": d, "choices": _ch(choices),
            "tip": tip or E, **kw}


def mul(k, label, d, choices, tip=None, **kw):
    return {"key": k, "type": "multi", "label": label, "default": d, "choices": _ch(choices),
            "tip": tip or E, **kw}


MODE = [("recess", L("Recess", "Утопить"), L("Cut below the ground surface", "Ниже поверхности земли")),
        ("flush", L("Flush", "Вровень"), L("Level with the ground (useful for colour inlays)",
                                           "Вровень с землёй (для цветной вставки)")),
        ("raise", L("Raise", "Выдавить"), L("Above the ground surface", "Выше поверхности земли"))]
RANKS = [
    (1, L("Motorways & trunks", "Магистрали"), L("OSM motorway/trunk; Yandex class 1–2", "OSM motorway/trunk; Яндекс класс 1–2")),
    (2, L("Primary", "Главные"), L("OSM primary; Yandex class 3–4", "OSM primary; Яндекс класс 3–4")),
    (3, L("Secondary", "Второстепенные"), L("OSM secondary; Yandex class 5", "OSM secondary; Яндекс класс 5")),
    (4, L("Tertiary", "Третьестепенные"), L("OSM tertiary; Yandex class 6", "OSM tertiary; Яндекс класс 6")),
    (5, L("Residential", "Жилые улицы"), L("Residential, unclassified, living streets", "Жилые, неклассифицированные, жилые зоны")),
    (6, L("Service", "Сервисные проезды"), L("Driveways, parking aisles, yard access. Off by default: at city scale they turn into noise",
                                            "Подъезды, парковки, дворовые проезды. По умолчанию выключены: в масштабе города это шум")),
    (7, L("Pedestrian streets", "Пешеходные улицы"), L("Car-free streets and squares mapped as lines",
                                                      "Улицы и площади без машин, нанесённые линиями")),
    (8, L("Footways & paths", "Тротуары и тропинки"), L("Sidewalks, footpaths, cycleways, steps", "Тротуары, тропинки, велодорожки, лестницы")),
]

g("frame", L("Frame", "Кадр"), [
    num("width_m", L("Ground width", "Ширина на местности"), 1200, 100, 8000, 10, "m",
        L("Width of the area on the ground. Scale = ground width ÷ tile width.",
          "Ширина участка на местности. Масштаб = ширина на местности ÷ ширина плитки.")),
    num("height_m", L("Ground height", "Высота на местности"), 1200, 100, 8000, 10, "m",
        L("North–south extent. Locked to the width while 'Lock square' is on.",
          "Протяжённость север–юг. Равна ширине, пока включён «Квадрат».")),
    boo("square", L("Lock square", "Квадрат"), True, L("Keep the frame square", "Держать кадр квадратным")),
    num("rotation_deg", L("Frame rotation", "Поворот кадра"), 0, -180, 180, 1, "°",
        L("Rotates the frame counter-clockwise; the tile's top edge is no longer north.",
          "Поворачивает кадр против часовой; верх плитки перестаёт быть севером.")),
    num("tile_mm", L("Tile width", "Ширина плитки"), 200, 30, 600, 1, "mm",
        L("Printed width of the map area, without the frame ledge.",
          "Печатная ширина карты, без плоских краёв под рамку.")),
])

g("src", L("Data sources", "Источники"), [
    sel("buildings_src", L("Buildings", "Здания"), "osm",
        [("osm", L("OpenStreetMap", "OpenStreetMap"), L("Worldwide. Heights from height / building:levels; parts and roof shapes where mapped.",
                                                         "Весь мир. Высоты из height / building:levels; части и формы крыш, где нанесены.")),
         ("yandex", L("Yandex", "Яндекс"), L("Measured height for every building part; detailed 3D meshes of landmarks. Best in RU/BY/KZ/UZ/TR.",
                                              "Замеренная высота каждой части; детальные 3D-меши достопримечательностей. Лучше всего в РФ/РБ/КЗ/УЗ/TR."))]),
    sel("roads_src", L("Roads", "Дороги"), "osm",
        [("osm", L("OpenStreetMap", "OpenStreetMap"), L("Centrelines widened by class and lane count.",
                                                         "Осевые линии, расширенные по классу и числу полос.")),
         ("yandex", L("Yandex", "Яндекс"), L("Real carriageway polygons (HD map) where available, centrelines elsewhere.",
                                              "Настоящие полигоны проезжей части (HD-карта), где есть; иначе осевые."))]),
    sel("vegetation_src", L("Vegetation", "Растительность"), "osm",
        [("osm", L("OpenStreetMap", "OpenStreetMap"), L("Parks, forest, grass and scrub polygons from OSM.",
                                                         "Полигоны парков, леса, травы и кустарника из OSM.")),
         ("yandex", L("Yandex", "Яндекс"), L("Yandex lawns and green areas only.", "Только газоны и зелень Яндекса.")),
         ("both", L("Both", "Оба"), L("Union of OSM and Yandex polygons: the most complete; small adjacent lawns may merge.",
                                       "Объединение OSM и Яндекса: полнее всего, мелкие газоны могут слиться."))]),
    boo("yandex_models", L("Landmark 3D models", "3D-модели достопримечательностей"), True,
        L("Yandex glb models (e.g. town hall, cathedrals) replace the extruded block. Only with Yandex buildings.",
          "glb-модели Яндекса (ратуша, соборы) вместо выдавленной коробки. Только с зданиями Яндекса.")),
    boo("yandex_meshes", L("Detailed building meshes", "Детальные меши зданий"), True,
        L("Yandex YTM0 meshes with real roofs, towers and domes. Only with Yandex buildings.",
          "Меши Яндекса YTM0 с настоящими крышами, башнями, куполами. Только с зданиями Яндекса.")),
], L("Water is always OSM. Terrain is Copernicus GLO-30.", "Вода всегда из OSM. Рельеф — Copernicus GLO-30."))

g("terrain", L("Terrain & base", "Рельеф и основа"), [
    boo("terrain", L("Terrain", "Рельеф"), True,
        L("Real relief from Copernicus GLO-30 with buildings and trees removed. Off = flat base.",
          "Настоящий рельеф Copernicus GLO-30 без зданий и деревьев. Выкл. = плоская основа.")),
    num("exag_terrain", L("Terrain vertical scale", "Масштаб рельефа по высоте"), 1.0, 0, 6, 0.1, "×",
        L("1 = true proportions. Flat cities usually need 2–3× to read.",
          "1 = истинные пропорции. Равнинным городам обычно нужно 2–3×.")),
    num("terrain_smooth", L("Terrain smoothing", "Сглаживание рельефа"), 0.9, 0, 3, 0.1, "σ",
        L("Gaussian smoothing of the 30 m elevation grid, in grid cells.",
          "Гауссово сглаживание 30-метровой сетки высот, в ячейках.")),
    num("base_mm", L("Base under lowest point", "Основа под нижней точкой"), 3.0, 1.2, 15, 0.1, "mm",
        L("Solid thickness under the lowest ground point.", "Толщина сплошной основы под самой низкой точкой.")),
    num("grid_mm", L("Terrain grid", "Шаг сетки рельефа"), 1.0, 0.4, 3, 0.1, "mm",
        L("Mesh resolution of the ground surface. Smaller = smoother, heavier file.",
          "Разрешение сетки земли. Меньше — глаже, но тяжелее файл.")),
    num("ledge_mm", L("Frame ledge width", "Плоский край под рамку"), 0, 0, 30, 0.5, "mm",
        L("Flat border added around the map, to sit under a picture frame's lip. 0 = none. Adds to the outer size.",
          "Плоская полоса вокруг карты, которая уходит под четверть рамки. 0 — нет. Увеличивает внешний размер.")),
    num("ledge_h_mm", L("Ledge thickness", "Толщина края"), 2.0, 0.6, 15, 0.1, "mm",
        L("Height of the flat ledge from the bottom.", "Высота плоского края от дна.")),
    num("rim_mm", L("Raised rim width", "Бортик: ширина"), 0, 0, 12, 0.5, "mm",
        L("A wall around the map, higher than the terrain. 0 = none.", "Стенка вокруг карты выше рельефа. 0 — нет.")),
    num("rim_above_mm", L("Rim above terrain", "Бортик выше рельефа на"), 1.0, 0, 10, 0.1, "mm",
        L("How far the rim rises above the highest ground point.", "Насколько бортик выше самой высокой точки земли.")),
    boo("label", L("Engrave bottom label", "Гравировка на дне"), True,
        L("Mirror-engraved coordinates, scale and data attribution on the bottom face.",
          "Зеркальная гравировка координат, масштаба и источников данных на дне.")),
    {"key": "label_text", "type": "text", "label": L("Label text", "Надпись"), "default": "",
     "tip": L("Optional title above the coordinates, e.g. the city name.", "Необязательный заголовок над координатами, например название города.")},
])

g("buildings", L("Buildings", "Здания"), [
    boo("buildings", L("Buildings", "Здания"), True, L("Include buildings", "Включать здания")),
    num("exag_buildings", L("Vertical scale", "Масштаб по высоте"), 1.0, 0.3, 6, 0.1, "×",
        L("1 = true proportions. People who know the city usually prefer 1.",
          "1 = истинные пропорции. Тем, кто знает город, обычно привычнее 1.")),
    num("max_height_mm", L("Height cap", "Ограничить высоту"), 0, 0, 150, 1, "mm",
        L("Clips towers taller than this above their ground. 0 = no cap.", "Обрезает башни выше этого над землёй. 0 — без ограничения.")),
    num("min_visible_mm", L("Min height above ground", "Мин. высота над землёй"), 0.6, 0.2, 3, 0.1, "mm",
        L("Low buildings are raised to at least this, so they don't vanish into the terrain.",
          "Низкие здания поднимаются хотя бы до этого, чтобы не утонуть в рельефе.")),
    num("default_height_m", L("Height when unknown", "Высота без данных"), 10, 3, 40, 0.5, "m",
        L("OSM buildings with no height or levels and no recognisable type.",
          "Здания OSM без высоты, этажности и понятного типа.")),
    num("level_height_m", L("Storey height", "Высота этажа"), 3.2, 2.5, 4.5, 0.1, "m",
        L("Converts OSM building:levels to metres.", "Перевод building:levels из OSM в метры.")),
    num("min_building_mm2", L("Drop footprints smaller than", "Выбросить меньше"), 0.6, 0, 10, 0.1, "mm²",
        L("Kiosks and sheds below this footprint are removed (tall towers are thickened instead).",
          "Киоски и сараи меньше этой площади удаляются (высокие башни вместо этого утолщаются).")),
    num("merge_gap_mm", L("Fill gaps narrower than", "Залить щели уже"), 0.4, 0, 2, 0.05, "mm",
        L("Slits between neighbours that a nozzle can't print are filled at the lower neighbour's height.",
          "Щели между соседями, которые сопло не напечатает, заливаются по высоте нижнего соседа.")),
    num("min_hole_mm2", L("Fill courtyards smaller than", "Залить дворики меньше"), 1.5, 0, 40, 0.5, "mm²",
        L("Tiny enclosed courtyards become solid roof.", "Крошечные замкнутые дворы становятся крышей.")),
    num("simplify_bld_m", L("Simplify outlines", "Упростить контуры"), 0, 0, 5, 0.1, "m",
        L("Douglas–Peucker tolerance on the ground; removes jaggy small steps.",
          "Допуск Дугласа–Пекера на местности; убирает мелкие ступеньки контуров.")),
    boo("roof_shapes", L("Spires & domes", "Шатры и купола"), True,
        L("Uses OSM roof:shape (pyramidal, cone, dome, onion) for small towers.",
          "Использует OSM roof:shape (шатёр, конус, купол, луковица) для небольших башен.")),
    sel("landmark_mode", L("Detailed models", "Детальные модели"), "exact",
        [("exact", L("Exact", "Точно"), L("Prism under every triangle: crisp walls and slopes, no overhangs. Fins, spikes and antennas thinner than the min feature are cut off.",
                                          "Призма под каждым треугольником: чёткие стены и скаты, без нависаний. Рёбра, шипы и антенны тоньше мин. элемента срезаются.")),
         ("blocky", L("Blocky", "Блоками"), L("Stepped tiers of the block size below: towers and domes become stacked blocks. Reads clearly at small scales and prints fast.",
                                              "Ступени размера блока (ниже): башни и купола становятся стопками блоков. Хорошо читается в мелком масштабе и быстро печатается.")),
         ("off", L("Off", "Не использовать"), L("Plain extruded blocks only.", "Только выдавленные коробки."))],
        L("How Yandex 3D models and meshes are turned into printable solids.",
          "Как 3D-модели и меши Яндекса превращаются в печатные тела.")),
    num("landmark_block_mm", L("Block size", "Размер блока"), 0.8, 0.2, 4, 0.1, "mm",
        L("Blocky mode: height of each step and the plan detail (outlines simplified to half of it). Smaller = more detail.",
          "Режим «Блоками»: высота ступени и детальность в плане (контуры упрощаются на половину размера). Меньше — детальнее.")),
])

g("roads", L("Roads", "Дороги"), [
    boo("roads", L("Roads", "Дороги"), True, L("Include the road layer", "Включать слой дорог")),
    mul("road_ranks", L("Classes", "Классы"), [1, 2, 3, 4, 5], RANKS,
        L("Which road classes form the road layer. Footways can still cut through lawns (see Vegetation).",
          "Какие классы дорог попадают в слой. Тротуары всё равно могут прорезать газоны (см. Растительность).")),
    sel("road_mode", L("Road relief", "Рельеф дорог"), "recess", MODE,
        L("Recess reads best in one colour: streets become shadowed grooves.",
          "В одном цвете лучше всего читается «утопить»: улицы становятся бороздами с тенью.")),
    num("road_depth_mm", L("Depth / height", "Глубина / высота"), 0.8, 0, 2.5, 0.05, "mm",
        L("How far roads are recessed or raised. ~4 layers reads well in one colour.",
          "Насколько дороги утоплены или подняты. ~4 слоя хорошо читаются в одном цвете.")),
    num("road_width_scale", L("Width ×", "Ширина ×"), 1.0, 0.4, 2.5, 0.05, "×",
        L("Multiplies the real road width.", "Множитель реальной ширины дорог.")),
    num("road_min_width_mm", L("Min width", "Мин. ширина"), 0.6, 0.2, 2, 0.05, "mm",
        L("Narrow streets are widened to at least this on the tile.", "Узкие улицы расширяются хотя бы до этого на плитке.")),
    sel("islands", L("Fill islands & medians", "Заливать островки и разделители"), "major",
        [("keep", L("No", "Нет"), L("Keep traffic islands and medians as separate ground.",
                                     "Островки безопасности и разделители остаются землёй.")),
         ("major", L("Major roads", "Крупные дороги"), L("Merge dual carriageways and fill islands on classes up to the value below.",
                                                         "Сливать встречные полотна и заливать островки на классах до значения ниже.")),
         ("all", L("All roads", "Все дороги"), L("Same on every road class.", "То же на всех классах."))],
        L("At city scale, islands on big avenues are noise; they become solid road.",
          "В масштабе города островки на проспектах — шум; они становятся сплошной дорогой.")),
    num("islands_rank_max", L("Major = classes up to", "Крупные — классы до"), 3, 1, 6, 1, "",
        L("1 motorways · 2 primary · 3 secondary · 4 tertiary · 5 residential · 6 service",
          "1 магистрали · 2 главные · 3 второстепенные · 4 третьестепенные · 5 жилые · 6 сервисные")),
    num("merge_carriageways_m", L("Merge carriageways closer than", "Слить полотна ближе"), 8, 0, 30, 0.5, "m",
        L("Dual carriageways closer than this become one road.", "Встречные полотна ближе этого становятся одной дорогой.")),
    num("road_fill_holes_m2", L("Fill holes smaller than", "Залить дыры меньше"), 600, 0, 5000, 50, "m²",
        L("Islands inside major roads up to this ground area are filled.",
          "Островки внутри крупных дорог до этой площади на местности заливаются.")),
    num("road_simplify_m", L("Simplify outlines", "Упростить контуры"), 0.5, 0, 5, 0.1, "m",
        L("Douglas–Peucker tolerance on the ground.", "Допуск Дугласа–Пекера на местности.")),
    boo("bridges", L("Bridges over water", "Мосты над водой"), True,
        L("Every bridge (road, rail, footbridge, from OSM and Yandex) stays solid across the water instead of being cut. Footbridges are widened to the min width.",
          "Все мосты (автомобильные, железнодорожные, пешеходные, из OSM и Яндекса) остаются сушей над водой. Пешеходные расширяются до мин. ширины.")),
    boo("rails", L("Railways", "Железные дороги"), True,
        L("Surface railway tracks join the road layer (same relief and colour). Tunnels and underground sections are skipped. Data: OSM.",
          "Наземные пути входят в слой дорог (тот же рельеф и цвет). Тоннели и подземные участки пропускаются. Данные: OSM.")),
    mul("rail_kinds", L("Rail types", "Виды путей"), ["rail", "light_rail", "subway"],
        [("rail", L("Railway", "Железная дорога"), L("Mainline, suburban and narrow-gauge tracks.",
                                                    "Магистральные, пригородные и узкоколейные пути.")),
         ("light_rail", L("Light rail", "Лёгкое метро / скоростной трамвай"), L("Light rail on its own right of way.",
                                                                              "Лёгкий рельс на обособленном полотне.")),
         ("subway", L("Metro, surface parts", "Метро, наземные участки"), L("Only open-air sections and depots: tunnels are always skipped.",
                                                                           "Только открытые участки и депо: тоннели всегда пропускаются.")),
         ("tram", L("Tram", "Трамвай"), L("Off by default: most tram tracks run inside streets that are already in the road layer.",
                                          "По умолчанию выкл.: большинство трамвайных путей идёт по улицам, которые уже в слое дорог."))],
        L("Which kinds of track are drawn.", "Какие виды путей рисовать.")),
    boo("rail_yards", L("Station tracks & sidings", "Станционные пути и подъездные"), True,
        L("Sidings, yard tracks and spurs. On: stations and yards read as wide bands, as on a real map. Off: running lines only.",
          "Подъездные, парковые пути и тупики. Вкл.: станции и парки путей читаются широкими полосами, как на настоящей карте. Выкл.: только главные пути.")),
    num("rail_width_m", L("Track bed width", "Ширина полотна"), 5, 2, 15, 0.5, "m",
        L("Width of one track on the ground (sleepers and ballast). Never thinner than the road min width on the tile.",
          "Ширина одного пути на местности (шпалы и балласт). На плитке не тоньше мин. ширины дорог.")),
    num("rail_merge_m", L("Merge tracks closer than", "Сливать пути ближе"), 12, 0, 40, 1, "m",
        L("Parallel tracks closer than this become one solid band, so a station is one corridor, not a comb of slits.",
          "Параллельные пути ближе этого сливаются в одну полосу: станция — один коридор, а не гребёнка щелей.")),
])

g("water", L("Water", "Вода"), [
    boo("water", L("Water", "Вода"), True, L("Include water bodies", "Включать водоёмы")),
    mul("water_kinds", L("Include", "Что включать"), ["river", "lake", "fountain"],
        [("river", L("Rivers & canals", "Реки и каналы")), ("lake", L("Lakes & ponds", "Озёра и пруды")),
         ("fountain", L("Fountains", "Фонтаны"))], L("Water body types to include.", "Какие водоёмы включать.")),
    num("water_depth_mm", L("Below shore by", "Ниже берега на"), 1.2, 0, 4, 0.1, "mm",
        L("Each water body sits this far below its own shoreline.", "Каждый водоём ниже своего берега на столько.")),
    num("min_water_mm2", L("Drop smaller than", "Выбросить меньше"), 2.0, 0, 50, 0.5, "mm²",
        L("Small fountains and ponds below this area are removed.", "Мелкие фонтаны и пруды меньше этой площади удаляются.")),
    boo("water_lines", L("Rivers from centrelines", "Реки по осевым линиям"), False,
        L("Draws rivers that have no polygon in OSM, using their width tag.",
          "Рисует реки без полигона в OSM по их тегу ширины.")),
])

g("veg", L("Vegetation", "Растительность"), [
    boo("vegetation", L("Vegetation", "Растительность"), True, L("Include parks, forest and lawns", "Включать парки, лес и газоны")),
    mul("veg_kinds", L("Include", "Что включать"), ["park", "forest", "grass", "lawn"],
        [("park", L("Parks & gardens", "Парки и сады")), ("forest", L("Forest", "Лес")),
         ("grass", L("Grass", "Трава")), ("lawn", L("Lawns (Yandex)", "Газоны (Яндекс)")), ("scrub", L("Scrub", "Кустарник"))],
        L("Green area types to include.", "Какие типы зелени включать.")),
    sel("veg_mode", L("Vegetation relief", "Рельеф зелени"), "raise", MODE,
        L("Raised lawns read as a separate surface even in one colour.", "Поднятые газоны читаются как отдельная поверхность даже в одном цвете.")),
    num("veg_height_mm", L("Height / depth", "Высота / глубина"), 0.6, 0, 2, 0.05, "mm",
        L("How far vegetation is raised or recessed.", "Насколько зелень поднята или утоплена.")),
    num("min_veg_mm2", L("Drop smaller than", "Выбросить меньше"), 2.0, 0, 50, 0.5, "mm²",
        L("Small green patches below this area are removed.", "Мелкие пятна зелени меньше этой площади удаляются.")),
    boo("cut_paths", L("Cut footpaths through lawns", "Прорезать дорожки"), True,
        L("Footways and paths are cut through green areas even when not in the road layer.",
          "Тротуары и тропинки прорезают зелень, даже если их нет в слое дорог.")),
    boo("trees", L("Trees", "Деревья"), False, L("Add individual trees", "Добавить отдельные деревья")),
    mul("tree_source", L("Tree source", "Откуда деревья"), ["osm", "fill"],
        [("osm", L("Mapped trees", "Нанесённые деревья"), L("OSM natural=tree points and tree rows.",
                                                             "Точки natural=tree и ряды деревьев из OSM.")),
         ("fill", L("Fill parks & forest", "Заполнить парки и лес"), L("Plant a jittered grid in parks and forest.",
                                                                       "Посадить сетку со сдвигом в парках и лесу."))],
        L("Where trees come from.", "Откуда берутся деревья.")),
    num("tree_spacing_m", L("Planting spacing", "Шаг посадки"), 9, 3, 40, 0.5, "m",
        L("Distance between filled trees on the ground.", "Расстояние между посаженными деревьями на местности.")),
    num("tree_crown_m", L("Crown diameter", "Диаметр кроны"), 7, 2, 20, 0.5, "m", L("On the ground.", "На местности.")),
    num("tree_height_m", L("Tree height", "Высота дерева"), 9, 2, 30, 0.5, "m",
        L("On the ground; multiplied by the building vertical scale.", "На местности; умножается на масштаб зданий по высоте.")),
    sel("tree_shape", L("Shape", "Форма"), "sphere",
        [("sphere", L("Sphere", "Шар")), ("cone", L("Cone", "Конус")), ("pyramid", L("Pyramid", "Пирамида"))],
        L("Tree crown shape.", "Форма кроны.")),
    num("tree_min_mm", L("Min diameter", "Мин. диаметр"), 0.8, 0.4, 3, 0.1, "mm",
        L("Crowns are never smaller than this on the tile.", "Кроны на плитке не меньше этого.")),
])

g("print", L("Output", "Вывод"), [
    sel("color_mode", L("Mode", "Режим"), "single",
        [("single", L("One body", "Одно тело"), L("Everything merged into one closed body: one-colour printing.",
                                                  "Всё слито в одно замкнутое тело: печать одним цветом.")),
         ("multi", L("Layers", "Слои"), L("Separate non-overlapping parts (base, roads, buildings, water, vegetation) for multi-material printing.",
                                           "Отдельные непересекающиеся части (основа, дороги, здания, вода, зелень) для многоцветной печати."))]),
    num("color_layer_mm", L("Colour inlay thickness", "Толщина цветной вставки"), 0.6, 0.2, 2, 0.04, "mm",
        L("Layers mode: each coloured layer is an inlay this thick.", "Режим слоёв: каждый цветной слой — вставка такой толщины.")),
    num("min_feature_mm", L("Min feature", "Мин. элемент"), 0.6, 0.2, 2, 0.05, "mm",
        L("Thinner walls and slivers are removed or thickened. Rule of thumb: ~1.5 × nozzle diameter.",
          "Более тонкие стенки и щепки удаляются или утолщаются. Ориентир: ~1.5 × диаметр сопла.")),
])

PRESETS = {
    "max": {"min_feature_mm": 0.45, "min_building_mm2": 0.3, "road_simplify_m": 0, "islands": "keep",
            "merge_carriageways_m": 0, "road_fill_holes_m2": 0, "simplify_bld_m": 0, "min_veg_mm2": 1,
            "min_water_mm2": 1, "merge_gap_mm": 0.3, "road_min_width_mm": 0.45, "landmark_block_mm": 0.4},
    "balanced": {"min_feature_mm": 0.6, "min_building_mm2": 0.6, "road_simplify_m": 0.5, "islands": "major",
                 "merge_carriageways_m": 8, "road_fill_holes_m2": 600, "simplify_bld_m": 0, "min_veg_mm2": 2,
                 "min_water_mm2": 2, "merge_gap_mm": 0.4, "road_min_width_mm": 0.6, "landmark_block_mm": 0.8},
    "coarse": {"min_feature_mm": 0.9, "min_building_mm2": 2.0, "road_simplify_m": 2, "islands": "all",
               "merge_carriageways_m": 15, "road_fill_holes_m2": 3000, "simplify_bld_m": 1.5, "min_veg_mm2": 6,
               "min_water_mm2": 6, "merge_gap_mm": 0.8, "road_min_width_mm": 0.9, "landmark_block_mm": 1.6},
}
# Ползунок детализации 0…100: 0 = coarse, 50 = balanced (= умолчания), 100 = max; числа
# интерполируются линейно между соседними якорями, выборы берутся у ближайшего якоря.
DETAIL_TIP = L("One slider for every detail option: minimum feature, smallest buildings, water and lawns kept, road and outline "
               "simplification, island filling and the block size. 0 = coarse, 50 = balanced (default), 100 = max detail. "
               "Changing any of those options by hand shows 'Custom'.",
               "Один ползунок для всех параметров детализации: мин. элемент, самые мелкие здания, вода и газоны, упрощение дорог "
               "и контуров, заливка островков и размер блока. 0 — обобщённо, 50 — сбалансированно (по умолчанию), 100 — макс. детали. "
               "Если поменять любой из этих параметров вручную, будет «Своя».")
PRESET_TIPS = {
    "max": L("Keeps islands, small buildings and fine outlines. Heavier file, needs a fine nozzle.",
             "Сохраняет островки, мелкие здания и тонкие контуры. Тяжелее файл, нужно тонкое сопло."),
    "balanced": L("Default: fills islands on major roads, drops sub-nozzle details.",
                  "По умолчанию: заливает островки на крупных дорогах, убирает детали мельче сопла."),
    "coarse": L("Generalised map look for large frames or big nozzles.", "Обобщённый вид для больших кадров или крупных сопел."),
}

LAYERS = [  # layers mode: order = part / extruder order in the 3MF
    {"key": "base", "name": L("Base", "Основа"), "color": "#BFC3C7"},
    {"key": "roads", "name": L("Roads", "Дороги"), "color": "#3A3F46"},
    {"key": "buildings", "name": L("Buildings", "Здания"), "color": "#F4F2EC"},
    {"key": "water", "name": L("Water", "Вода"), "color": "#2F6DB3"},
    {"key": "vegetation", "name": L("Vegetation", "Растительность"), "color": "#5C8A45"},
]


def defaults():
    d = {"center_lat": 53.9062, "center_lon": 27.5532}
    for grp in S:
        for it in grp["items"]:
            d[it["key"]] = it["default"]
    return d


def schema():
    return {"groups": S, "presets": PRESETS, "preset_tips": PRESET_TIPS, "detail_tip": DETAIL_TIP, "layers": LAYERS,
            "defaults": defaults()}
