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
from manifold3d import Manifold, Mesh, OpType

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
