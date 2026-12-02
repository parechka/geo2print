"""Точная печатная 2.5D-оболочка меша без растра.

Под каждым невертикальным треугольником строится треугольная призма до плоскости
zb, призмы объединяются (manifold3d). Получается тело «под верхней огибающей»
модели: скаты остаются скатами, стены прямыми, нависаний нет (печать без поддержек).
Ориентация треугольников не важна: открытые/односторонние меши отображения подходят.

Чистота для слайсера: вершины привязываются к сетке `snap` (почти совпадающие точки
мешей отображения иначе рождают щепки нулевой площади), треугольники с площадью в плане
меньше `min_area` (непечатаемые) отбрасываются, результат упрощается с допуском `snap`.
"""
from __future__ import annotations

import numpy as np
from manifold3d import CrossSection, JoinType, Manifold, Mesh, OpType

_FACES_CCW = np.array([[0, 2, 1], [3, 4, 5],
                       [0, 1, 4], [0, 4, 3],
                       [1, 2, 5], [1, 5, 4],
                       [2, 0, 3], [2, 3, 5]], np.uint32)


def envelope_solid(V: np.ndarray, F: np.ndarray, zb: float, min_area=2e-3, min_dz=1e-3, snap=1e-3):
    """V (N,3) в мм, F (M,3). -> Manifold (объединение призм)."""
    V = np.round(np.asarray(V, np.float64) / snap) * snap
    P = V[np.asarray(F, np.int64)]              # (M,3,3)
    a = P[:, 1, :2] - P[:, 0, :2]
    b = P[:, 2, :2] - P[:, 0, :2]
    area2 = a[:, 0] * b[:, 1] - a[:, 1] * b[:, 0]
    keep = np.abs(area2) > 2 * min_area
    P = P[keep]
    area2 = area2[keep]
    # CCW в плане
    flip = area2 < 0
    P[flip] = P[flip][:, [0, 2, 1], :]
    top = np.maximum(P[:, :, 2], zb + min_dz)
    sols = []
    for k in range(len(P)):
        xy = P[k, :, :2]
        v = np.zeros((6, 3), np.float32)
        v[:3, :2] = xy
        v[3:, :2] = xy
        v[:3, 2] = zb
        v[3:, 2] = top[k]
        m = Manifold(Mesh(vert_properties=v, tri_verts=_FACES_CCW))
        if m.status().name == "NoError" and not m.is_empty():
            sols.append(m)
    if not sols:
        return Manifold()
    return Manifold.batch_boolean(sols, OpType.Add).simplify(snap)


# ---------------------------------------------------------------- тонкие элементы и ступени
# Оболочка — 2.5D-тело (высота над каждой точкой плана), поэтому её срез на высоте h —
# это ровно множество точек плана выше h. Тонкие элементы (рёбра, шпили, антенны,
# лопасти) — части среза, которые исчезают при морфологическом открытии радиусом r.
# Join Miter (предел 2) сохраняет прямые и тупые углы, срезает только острые шипы.

def _open(cs, r):
    return cs.offset(-r, JoinType.Miter, 2.0).offset(r, JoinType.Miter, 2.0)


CRACK = 0.05   # мм: волосяные щели между треугольниками меша дробят срез на щепки,
               # и без закрытия открытие сочло бы тонкой целую башню


def _section(m, h):
    cs = m.slice(h)
    if cs.is_empty():
        return cs
    return cs.offset(CRACK, JoinType.Miter, 2.0).offset(-CRACK, JoinType.Miter, 2.0)


def _levels(z0, z1, dz):
    n = max(1, int(np.ceil((z1 - z0) / dz - 1e-9)))
    return [z0 + (z1 - z0) * k / n for k in range(n + 1)]


def drop_thin(m: Manifold, r: float, z0: float, zb=None, dz=0.1, min_piece=None, eps=0.02):
    """Убрать из оболочки всё, что тоньше 2r в плане на любой высоте.

    Для каждого уровня h находим тонкие куски среза (срез минус его открытие) и
    вырезаем над ними столб от h вверх. Широкие части не трогаются вовсе,
    так что точная геометрия скатов и стен сохраняется. -> (Manifold, вырезано мм³)."""
    if m.is_empty() or r <= 0:
        return m, 0.0
    min_piece = (0.1 * r * r) if min_piece is None else min_piece
    bb = m.bounding_box()
    zt = bb[5]
    cuts = []
    seen = CrossSection()
    for k, h in enumerate(_levels(z0, zt, dz)[:-1]):
        cs = _section(m, h + 1e-4)
        if cs.is_empty():
            break
        thin = [p for p in (cs - _open(cs, r)).decompose() if p.area() >= min_piece]
        if not thin:
            continue
        R = CrossSection.batch_boolean(thin, OpType.Add)
        if (R - seen).area() < min_piece:
            continue
        seen = seen + R
        lo = (zb - 1.0) if (k == 0 and zb is not None) else h   # у земли — и подземную часть
        cuts.append(R.offset(eps, JoinType.Miter, 2.0).extrude(zt - lo + 1.0).translate((0, 0, lo)))
    if not cuts:
        return m, 0.0
    v0 = m.volume()
    out = m - Manifold.batch_boolean(cuts, OpType.Add)
    return out, v0 - out.volume()


def terrace(m: Manifold, step: float, r: float, z0: float, zb: float, simplify=None):
    """Ступенчатая (блочная) версия оболочки: на каждую ступень высотой step — срез на её
    середине, открытый радиусом r (без тонких элементов) и упрощённый в плане."""
    if m.is_empty():
        return m
    bb = m.bounding_box()
    zt = bb[5]
    simplify = step / 4 if simplify is None else simplify
    lv = _levels(z0, zt, step)
    slabs = []
    for k in range(len(lv) - 1):
        a, b = lv[k], lv[k + 1]
        cs = _section(m, (a + b) / 2)
        if cs.is_empty():
            break
        cs = _open(cs, r).simplify(simplify)
        if cs.is_empty() or cs.area() < r * r:
            break
        lo = zb if k == 0 else a - 1e-3
        slabs.append(cs.extrude(b - lo).translate((0, 0, lo)))
    if not slabs:
        return Manifold()
    return Manifold.batch_boolean(slabs, OpType.Add)
