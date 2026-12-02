# geo2print

A local web tool that turns a frame on a map into a printable 3D city tile:
- buildings at true height, with roofs and detailed landmarks;
- recessed roads and railways, lowered water with bridges kept solid, and raised parks;
- trees;
- terrain from a digital elevation model.

It is a universal generator with no printer, filament or slicer assumptions. Two output modes:
- **One body:** a single closed STL for single-colour printing.
- **Layers:** a layered 3MF (one object with five parts) for multi-material printing.

The UI is English by default (Russian is available), with a dark theme by default (light is available).

> **Built with Claude.** This project was written with [Claude](https://www.anthropic.com/claude), Anthropic's AI model, working in Claude Code. Claude wrote the code, the geometry pipeline and this README.

## Install and run

You need **Python 3.11 or newer** and an internet connection (map data is downloaded on demand). The first install downloads about 300 MB of Python packages into a local `.venv` folder; nothing is installed system-wide.

| OS | Install (once) | Run |
|---|---|---|
| Windows | double-click `install_windows.bat` | double-click `launch.bat` |
| Linux | `./install_linux.sh` | `./launch_linux.sh` |
| macOS | double-click `install_macos.command` | double-click `launch_macos.command` |

The launcher starts a local server and opens http://127.0.0.1:8765 in your browser. Close the window or press Ctrl+C to stop it. The server listens on localhost only.

Notes:
- **Windows.** Get Python from [python.org](https://www.python.org/downloads/) and tick "Add python.exe to PATH" during setup.
- **Linux.** On Debian/Ubuntu you may need `sudo apt install python3-venv python3-pip` first. If [uv](https://docs.astral.sh/uv/) is installed, the script uses it when `venv` is unavailable.
- **macOS.** The system `python3` from the Xcode tools is too old. Install Python from python.org or with Homebrew (`brew install python@3.12`).
- **macOS, first start.** If Finder blocks the `.command` file, right-click it and choose Open. Or run `chmod +x *.command` in the folder first.

Manual start on any OS:

```bash
python -m venv .venv
.venv/bin/python -m pip install -r requirements.txt      # Windows: .venv\Scripts\python.exe
.venv/bin/python server.py --open
```

Set the environment variable `GEO2PRINT_PORT` to use a different port.

## Workflow

1. **Frame.**
   - Find a place, or paste `lat, lon`.
   - Drag the magenta frame: the centre circle moves it, the corner square resizes it (the square lock keeps it square), and the circle above the top edge rotates it.
   - The header shows the ground size, the scale (1:N), the tile size in mm, the outer size including the frame ledge, and the centre coordinates.
2. **Options.**
   - Every option and every choice has a tooltip that explains it and states its default.
   - Changed options are marked with a dot.
   - The Detail slider sets every detail option at once: 0 is coarse, 50 is balanced (the defaults), 100 is max detail. Changing one of those options by hand shows "Custom".
3. **Generate** (Ctrl+Enter). The log shows time and memory use for each stage.
4. **Preview.**
   - Expand the preview to rotate and zoom it. Generate, the log and the results (with the slicer check) move into a floating panel over the preview, so you can change options on the left and rebuild without collapsing it.
   - The vertical ☀ slider sets the sun height: a low sun gives long shadows, so recessed streets and raised lawns show clearly.
   - In one-body mode, Tint colours roads, water and vegetation in the preview only.
   - In layers mode, each part has its own preview colour and visibility toggle.
5. **Download** the STL and 3MF files from the results panel. They are also saved in `out/<job>/`.

## Data sources and attribution

| Layer | Sources |
|---|---|
| Buildings | OpenStreetMap (`height`, `building:levels`, `building:part`, `roof:shape`), or Yandex (see below) |
| Roads | OSM centrelines widened by class and lanes, or Yandex carriageway polygons |
| Railways | OSM surface tracks (railway, light rail, metro open-air sections, optionally tram); tunnels are skipped |
| Bridges | Every bridge from OSM (roads, rail, footbridges, `man_made=bridge` areas) and, with Yandex roads, Yandex bridge spans |
| Water | OSM rivers and canals, lakes and ponds, fountains. Each pond's level comes from its own shoreline. |
| Vegetation | OSM parks, forest, grass and scrub, or Yandex parks and lawns. Optional trees from OSM `natural=tree` points, or filled into parks and forest. |
| Terrain | Copernicus DEM GLO-30, downloaded automatically for any location. Buildings and trees are masked out of the surface model. |

- **OpenStreetMap.** Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available under the [Open Database License (ODbL)](https://opendatacommons.org/licenses/odbl/). A tile printed from OSM data is a Produced Work under the ODbL, so credit "© OpenStreetMap contributors" wherever you show or share it. geo2print engraves this credit on the bottom of every tile.
- **OSM services.** OSM data is fetched from public Overpass API mirrors, with a fallback to the main OSM API. Search uses Nominatim. Please respect their usage policies: these are volunteer-run services, so don't script mass downloads.
- **Copernicus DEM.** Produced using Copernicus WorldDEM-30 © DLR e.V. 2010-2014 and © Airbus Defence and Space GmbH 2014-2018, provided under COPERNICUS by the European Union and ESA; all rights reserved.
- **Basemaps.** © OpenStreetMap contributors; Esri World Light Gray Canvas and World Imagery (© Esri and its data providers). Basemaps are only shown in the browser and are not used for the geometry.
- **Libraries.** [Leaflet](https://leafletjs.com/) and [three.js](https://threejs.org/), loaded from public CDNs; the Geologica and Martian Mono fonts via Google Fonts.

### Yandex data: read this before using it

geo2print can optionally read buildings, roads, bridges, parks, lawns and 3D landmark models from Yandex Maps' public map tiles. It is off by default, and it exists for personal experiments in regions where Yandex has better data than OSM.

- Yandex offers **no open export** of this data, and the [Yandex Maps terms of use](https://yandex.ru/legal/maps_termsofuse/) do not allow automated extraction. **Using this provider is your own responsibility.** Do not use Yandex data for anything you publish, sell or distribute.
- The tile format is decoded by geo2print's own code (`core/yandex.py`, `core/ytm.py`). No Yandex code is included or executed.
- Requests are throttled (one at a time, with a pause) and cached on disk. The downloader stops at a captcha, a 403 or a 429 response; nothing is bypassed.
- Tiles that use Yandex data are engraved with "Yandex" in their attribution.

## Defaults chosen to work in any city

Road defaults were checked on three Central and Eastern European city centres, including Minsk and Prague:
- **Classes.** Classes 1–5 only. Service roads (driveways, parking aisles, yard access) are off: at 1:5 000–1:10 000 they turn into noise that hides the street grid.
- **Depth and width.** Roads are recessed 0.8 mm (about 4 layers, which reads in one colour), with a minimum width of 0.6 mm.
- **Major roads.** On major roads (classes up to 3), dual carriageways closer than 8 m are merged, and islands up to 600 m² are filled.

Railways and bridges:
- **Railways** join the road layer: same relief and, in layers mode, the same part. Each track is a 5 m bed (never thinner than the road minimum width), and parallel tracks closer than 12 m merge into one band, so a station reads as one corridor rather than a comb of slits. Station tracks and sidings are on by default; trams are off because most run inside streets.
- **Bridges** stay solid over water. Footbridges are widened to the road minimum width so they print.

Other layers:
- Vegetation is raised 0.6 mm.
- Water sits 1.2 mm below its shore.
- Buildings and terrain are at 1:1 height.

The geometry was verified by raycasting a test tile against the expected heights:
- road surfaces sit at −0.80 mm (100% of samples) and lawns at +0.60 mm;
- 0.1 mm inside a road edge is road floor, and 0.1 mm outside is ground;
- in layers mode, no part overlaps the base.

## Detail control

- **Detail slider.** One control for the minimum feature, the smallest buildings, water and lawns kept, road and outline simplification, island filling and the block size. Numbers are interpolated between the Coarse (0), Balanced (50) and Max (100) settings.
- **Detailed models** (Yandex landmark models and building meshes):
  - *Exact* builds a prism under every triangle, so walls and slopes stay crisp with no overhangs. Fins, spikes and antennas thinner than the minimum feature are then cut off: the model is sliced every 0.1 mm, and any part of a slice that disappears under a morphological opening of that width is removed from that height up. Hairline cracks between mesh triangles are closed first, so towers are not mistaken for slivers.
  - *Blocky* rebuilds the model as stacked tiers of the chosen block size: the step height is the block size and outlines are simplified by half of it. Towers and domes become stacked blocks.
- **Islands and medians.** "Fill islands & medians" is No, Major roads (classes up to N) or All roads. It also sets the carriageway merge distance and the hole-fill area.
- **Simplification.** Separate Douglas–Peucker tolerances for roads and for buildings.
- **Minimum feature** (default 0.6 mm, about 1.5 × a 0.4 mm nozzle):
  - thinner parts are removed, except tall narrow towers and spires, which are thickened instead;
  - gaps between buildings narrower than the limit are filled at the lower neighbour's height;
  - small courtyards, fountains and lawns are filled or dropped by area.
- **Relief per layer.** Recess, flush or raise, with a depth.
- **Scales and limits.** Separate vertical scales for buildings and terrain, a building height cap, and the base thickness.
- **Frame ledge.** A flat border of the chosen width and thickness around the map, for a picture-frame lip. It adds to the outer size and is part of the base body.
- **Raised rim.** A wall around the map that rises above the terrain by a set amount.

## Outputs (`out/<job>/`)

- `tile.stl`: one-body mode only, a single closed body.
- `tile.3mf` / `tile_layers.3mf`: one object. In layers mode, the parts are named and assigned to extruders 1–5 in layer order. Bambu Studio and OrcaSlicer read this assignment; other slicers can import the parts and assign them manually.
- `layer_*.stl`: layers mode, one STL per layer.
- `preview.glb`: the preview mesh.
- `report.json`: all options, counts, automatic fixes and timings.

## Slicer check (non-manifold edges)

STL is a triangle soup, so a slicer welds vertices that have identical coordinates. A mesh that is manifold inside the boolean library can therefore still show non-manifold edges in the slicer. The causes:
- neighbouring buildings touching along a wall leave a zero-thickness double wall;
- separate bodies touch at an edge or a point (building corners, landmark envelopes);
- the booleans leave degenerate zero-area triangles.

Every body and part goes through these steps before export:
1. Building footprints grow by 0.01 mm, so neighbours overlap instead of touching.
2. The mesh is simplified within 0.1 µm, which also removes about 30% of the triangles.
3. Vertices are welded the way a slicer does it (identical float32 coordinates). An edge counts as bad unless exactly two faces share it, which is stricter than a slicer's count.
4. If any are found, distinct vertices that share coordinates are moved 1 µm into their own body. This step uses no booleans, so it cannot create new defects.
5. Fallbacks: MeshFix on the defective bodies only (rejected if a body's volume changes by more than 1%), then small blobs over any edge still bad. The check runs again after each step.

The 3MF stores vertices with 9 significant digits, the exact float32 value, so it welds exactly like the STL. The result appears in the results panel and in `report.json` (`non_manifold_edges`).

`tools_check_manifold.py` builds five test tiles and re-reads every written file with independent code:
- the tiles are Prague old town in one-body mode; Vienna in layers mode with trees and a frame ledge; Minsk in layers mode with Yandex data; Minsk with Yandex models in Blocky mode; and Prague's main station and Vltava rail bridges in layers mode;
- for each STL it checks bad edges and flipped faces;
- for each 3MF part it checks both by the part's own vertex indices and welded by position.

All five tiles currently report 0.

## Memory safety

Every build runs in a separate child process (`core/runjob.py`) with low priority. The process also gets a hard memory cap of 40% of RAM, at most 24 GB; override it with `GEO2PRINT_MEM_GB`:
- **Windows:** a Job Object;
- **Linux:** `RLIMIT_AS`;
- **macOS:** no hard cap, because macOS does not enforce one.

A build that hits the cap stops with a message instead of freezing the machine.

## Files

- `server.py`: FastAPI server, job queue and child processes.
- `core/options.py`: options schema with EN/RU labels and tooltips; the UI is generated from it.
- `core/build.py`: the generator (manifold3d booleans, shapely, numpy).
- `core/osm.py`, `core/dem.py`, `core/yandex.py`, `core/landmarks.py`: the data providers.
- `core/ytm.py`: decoder for Yandex's detailed building meshes.
- `core/envelope.py`: exact 2.5D printable envelope (a prism under each triangle), so nothing overhangs; thin-part removal and the blocky tiers.
- `core/export.py`: STL, 3MF and GLB writers.
- `core/memguard.py`: the memory cap.
- `web/`: the UI (Leaflet, three.js).
- `tools_check_manifold.py`, `tools_profile.py`: the slicer-check test and a per-stage memory profiler.

## License

MIT, see [LICENSE](LICENSE). The license covers the code only. Map data keeps its own licences (see above).
