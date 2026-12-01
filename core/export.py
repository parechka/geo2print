"""Export: STL (single body / per layer), 3MF (one object with named parts, Bambu extruder
assignment), GLB (preview, one node per layer)."""
from __future__ import annotations

import io
import json
import struct
import zipfile
from pathlib import Path

import numpy as np

from .build import to_np

LAYER_ORDER = ["base", "roads", "buildings", "water", "vegetation"]


def write_stl(path: Path, V, F):
    V = np.asarray(V, np.float32)
    F = np.asarray(F, np.int64)
    tri = V[F]
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    ln = np.linalg.norm(n, axis=1, keepdims=True)
    n = np.where(ln > 0, n / np.maximum(ln, 1e-12), 0).astype(np.float32)
    rec = np.zeros(len(F), dtype=[("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")])
    rec["n"] = n
    rec["v"] = tri
    with open(path, "wb") as f:
        f.write(b"geo2print".ljust(80, b" "))
        f.write(struct.pack("<I", len(F)))
        f.write(rec.tobytes())


def _mesh_xml(V, F):
    out = io.StringIO()
    out.write("<mesh><vertices>")
    # 9 значащих цифр = точное float32-значение (слайсер читает float32): вершины совпадают
    # и различаются ровно как в STL, проверка «склейки по координатам» остаётся верной
    for x, y, z in np.asarray(V, np.float32).astype(float):
        out.write(f'<vertex x="{x:.9g}" y="{y:.9g}" z="{z:.9g}"/>')
    out.write("</vertices><triangles>")
    for a, b, c in np.asarray(F, np.int64):
        out.write(f'<triangle v1="{a}" v2="{b}" v3="{c}"/>')
    out.write("</triangles></mesh>")
    return out.getvalue()


def write_3mf(path: Path, parts: dict, colors: dict, names: dict, center=(128.0, 128.0)):
    """One object with N parts (3MF components). Bambu/Orca read Metadata/model_settings.config
    for part names and extruder (AMS slot) assignment; PrusaSlicer reads Slic3r_PE_model.config."""
    keys = [k for k in LAYER_ORDER if k in parts]
    meshes = {k: to_np(parts[k]) for k in keys}
    allV = np.concatenate([v for v, f in meshes.values()])
    lo, hi = allV.min(0), allV.max(0)
    shift = np.array([center[0] - (lo[0] + hi[0]) / 2, center[1] - (lo[1] + hi[1]) / 2, -lo[2]])
    objs = []
    for i, k in enumerate(keys, start=1):
        V, F = meshes[k]
        objs.append(f'<object id="{i}" type="model" name="{names.get(k, k)}">{_mesh_xml(V, F)}</object>')
    parent = len(keys) + 1
    comps = "".join(f'<component objectid="{i}"/>' for i in range(1, len(keys) + 1))
    model = ('<?xml version="1.0" encoding="UTF-8"?>\n'
             '<model unit="millimeter" xml:lang="en-US" '
             'xmlns="http://schemas.microsoft.com/3dmanufacturing/core/2015/02">'
             '<metadata name="Application">geo2print</metadata><resources>'
             + "".join(objs)
             + f'<object id="{parent}" type="model" name="geo2print"><components>{comps}</components></object>'
             + f'</resources><build><item objectid="{parent}" transform="1 0 0 0 1 0 0 0 1 '
               f'{shift[0]:.4f} {shift[1]:.4f} {shift[2]:.4f}"/></build></model>')
    ms = ['<?xml version="1.0" encoding="UTF-8"?>\n<config>',
          f'  <object id="{parent}">', '    <metadata key="name" value="geo2print"/>',
          '    <metadata key="extruder" value="1"/>']
    for i, k in enumerate(keys, start=1):
        slot = LAYER_ORDER.index(k) + 1
        ms += [f'    <part id="{i}" subtype="normal_part">',
               f'      <metadata key="name" value="{names.get(k, k)}"/>',
               f'      <metadata key="extruder" value="{slot}"/>', '    </part>']
    ms += ['  </object>', '</config>']
    ctypes = ('<?xml version="1.0" encoding="UTF-8"?>\n'
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
              '<Default Extension="model" ContentType="application/vnd.ms-package.3dmanufacturing-3dmodel+xml"/>'
              '<Default Extension="config" ContentType="text/xml"/></Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Target="/3D/3dmodel.model" Id="rel0" '
            'Type="http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"/></Relationships>')
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ctypes)
        z.writestr("_rels/.rels", rels)
        z.writestr("3D/3dmodel.model", model)
        z.writestr("Metadata/model_settings.config", "\n".join(ms))
        z.writestr("Metadata/geo2print_colors.json", json.dumps({k: colors.get(k) for k in keys}))


def classify_single(builder, V, F):
    """Preview only: split a one-body mesh into surface classes (roads/water/vegetation/buildings/base)
    so the viewer can tint them. The printed file stays one body."""
    import shapely
    from .common import U
    tri = V[F]
    c = tri.mean(axis=1)
    n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    top = nz > 0.6
    lab = np.zeros(len(F), np.int8)          # 0 base
    foot = U([g for _, g in getattr(builder, "blds2d", [])])
    for code, g, need_top in ((4, builder.veg2d, True), (1, builder.roads2d, True), (3, builder.water2d, True)):
        if g is None or g.is_empty:
            continue
        gg = g.buffer(0.02)
        shapely.prepare(gg)
        m = shapely.contains_xy(gg, c[:, 0], c[:, 1])
        lab[m & (top if need_top else True)] = code
    if not foot.is_empty:
        fb = foot.buffer(0.03)
        shapely.prepare(fb)
        gz = builder.ground_z(c[:, 0], c[:, 1])
        m = shapely.contains_xy(fb, c[:, 0], c[:, 1]) & (c[:, 2] > gz + 0.15)
        lab[m] = 2
    # всё, что заметно выше земли и не в зелени (детальные модели), — тоже здания
    keys = ["base", "roads", "buildings", "water", "vegetation"]
    return {keys[i]: F[lab == i] for i in range(5) if (lab == i).any()}


def write_glb(path: Path, parts: dict, colors: dict, builder=None):
    import trimesh
    scene = trimesh.Scene()
    split = None
    if builder is not None and list(parts) == ["base"]:
        V0, F0 = to_np(parts["base"])
        split = classify_single(builder, np.asarray(V0, np.float64), np.asarray(F0, np.int64))
    for k in LAYER_ORDER:
        if split is not None:
            if k not in split:
                continue
            V, F = V0, split[k]
        elif k not in parts:
            continue
        else:
            V, F = to_np(parts[k])
        m = trimesh.Trimesh(V, F, process=False)
        if split is not None:
            m.remove_unreferenced_vertices()
        c = colors.get(k, "#cccccc").lstrip("#")
        rgba = [int(c[i:i + 2], 16) for i in (0, 2, 4)] + [255]
        m.visual = trimesh.visual.ColorVisuals(m, face_colors=None)
        m.visual.material = trimesh.visual.material.PBRMaterial(baseColorFactor=rgba, roughnessFactor=0.8)
        scene.add_geometry(m, node_name=k, geom_name=k)
    scene.export(path)


def export_all(builder, outdir: Path, colors: dict, names: dict, log=print):
    outdir.mkdir(parents=True, exist_ok=True)
    files = []
    if builder.o["color_mode"] != "multi":
        V, F = to_np(builder.whole)
        write_stl(outdir / "tile.stl", V, F)
        files.append("tile.stl")
    if builder.o["color_mode"] == "multi":
        for k, m in builder.parts.items():
            v, f = to_np(m)
            write_stl(outdir / f"layer_{k}.stl", v, f)
            files.append(f"layer_{k}.stl")
        write_3mf(outdir / "tile_layers.3mf", builder.parts, colors, names)
        files.append("tile_layers.3mf")
        preview_parts = builder.parts
    else:
        write_3mf(outdir / "tile.3mf", {"base": builder.whole}, colors, {"base": "geo2print"})
        files.append("tile.3mf")
        preview_parts = {"base": builder.whole}
    write_glb(outdir / "preview.glb", preview_parts, colors,
              builder=builder if builder.o["color_mode"] != "multi" else None)
    (outdir / "report.json").write_text(json.dumps(builder.report, ensure_ascii=False, indent=1, default=str),
                                        encoding="utf-8")
    files.append("report.json")
    log(f"Exported: {', '.join(files)}")
    return files
