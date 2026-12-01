"""Декодер мешей Яндекс Карт формата YTM0 (/vmap3/meshes?id=...).

Формат не документирован. Это собственная реализация на Python, написанная по
чтению публичного JS веб-карты (сам JS не запускается). Схема — валентное
кодирование связности (Touma–Gotsman) + дельты квантованных координат с
предсказанием параллелограммом.

Заголовок (LE): u32 'YTM0' | u32 nCmdAdd | u16 nCmdEtc | u16 nAux | u8 precision
 precision: младшие 4 бита — биты XY, старшие — биты Z.
Дальше: aux (2*nAux: младшие байты, затем старшие), команды (nCmdAdd+nCmdEtc байт),
дельты (6 плоскостей по nCmdAdd байт: lo x,y,z, hi x,y,z; zigzag int16).
Команда: type = b & 3 (0 — новая вершина, 1 — «дырка», 2 — split, 3 — merge),
valence = (b>>2 ? (b>>2)-1 : aux+62) + {0:3,1:3,2:1,3:1}[type], shift = aux для 2/3.
Вершины на выходе нормированы в [0,1]: x,y — в bbox здания (координаты тайла),
z — от 0 до высоты здания.
"""
from __future__ import annotations

import struct

import numpy as np

SIG = 810374233  # b"YTM0"
BL = {0: 3, 1: 3, 2: 1, 3: 1}


def _zz(n):
    return (n >> 1) ^ -(n & 1)


def _hr(arr, i):           # следующий индекс
    return (i + 1) % len(arr)


def _mn(arr, i):           # предыдущий индекс: (i || len) - 1
    return (i if i else len(arr)) - 1


def _rotate(a, e):         # Gs: последние e элементов в начало
    n = len(a)
    if n == 0:
        return
    e %= n
    if e:
        a[:] = a[n - e:] + a[:n - e]


class Reader:
    def __init__(self, b: bytes):
        self.b = b
        sig, self.nadd, self.netc, self.naux, self.prec = struct.unpack_from("<IIHHB", b, 0)
        if sig != SIG:
            raise ValueError("not YTM0")
        self.aux = 13
        self.cmd = self.aux + 2 * self.naux
        self.diff = self.cmd + self.nadd + self.netc
        self.cmd_end = self.diff

    def has_commands(self):
        return self.cmd < self.cmd_end

    def _read_aux(self):
        lo = self.b[self.aux]
        hi = self.b[self.aux + self.naux]
        self.aux += 1
        return hi << 8 | lo

    def read_command(self):
        e = self.b[self.cmd]
        self.cmd += 1
        t = e & 3
        v = e >> 2
        v = (v - 1 if v != 0 else self._read_aux() + 62) + BL[t]
        sh = self._read_aux() if t in (2, 3) else 0
        return t, v, sh

    def read_diff(self):
        b, d, n = self.b, self.diff, self.nadd
        x = _zz(b[d + 3 * n] << 8 | b[d + 0 * n])
        y = _zz(b[d + 4 * n] << 8 | b[d + 1 * n])
        z = _zz(b[d + 5 * n] << 8 | b[d + 2 * n])
        self.diff += 1
        return x, y, z


class Quant:
    def __init__(self, prec):
        self.pxy = prec & 15
        self.pz = prec >> 4
        self.sxy = 16 - self.pxy
        self.sz = 16 - self.pz
        self.mxy = (1 << self.pxy) - 1
        self.mz = (1 << self.pz) - 1

    def clamp(self, v):
        x, y, z = v
        return (min(max(x, 0), self.mxy), min(max(y, 0), self.mxy), min(max(z, 0), self.mz))

    @staticmethod
    def _dec(a, p, s):
        a <<= s
        a |= a >> p
        return a / 65535.0

    def decode(self, v):
        return (self._dec(v[0], self.pxy, self.sxy), self._dec(v[1], self.pxy, self.sxy),
                self._dec(v[2], self.pz, self.sz))


class Node:
    __slots__ = ("vertex", "index", "nb")

    def __init__(self, valence, vertex, index):
        self.vertex = vertex
        self.index = index
        self.nb = [None] * valence

    def _idx(self, x):
        for i, y in enumerate(self.nb):
            if y is x:
                return i
        return -1

    def span(self, a, b):
        g, i = self._idx(a), self._idx(b)
        n = len(self.nb)
        return (n + (i - g)) % n if n else 0  # JS: (n + (i-g)) % n, i-g в пределах (-n, n)

    def set_neighbors(self, a, b, off=0, ref=None):
        n = len(self.nb)
        k = self._idx(ref) + off
        if k < 0:      # в JS это запись в свойство "-1", массив не меняется
            return
        k %= n
        self.nb[k] = a
        k = (k + 1) % n
        self.nb[k] = b

    def set_before(self, a, e):
        g = self._idx(a)
        k = (g if g else len(self.nb)) - 1
        if k >= 0:
            self.nb[k] = e

    def set_after(self, a, e):
        g = self._idx(a)
        self.nb[(g + 1) % len(self.nb)] = e

    def prev_of(self, a):
        g = self._idx(a)
        k = (g if g else len(self.nb)) - 1
        return self.nb[k] if k >= 0 else None

    def next_of(self, a):
        g = self._idx(a)
        return self.nb[(g + 1) % len(self.nb)]


class Hole(Node):
    def __init__(self, valence):
        super().__init__(valence, (-1, -1, -1), -1)


def _is_hole(n):
    return isinstance(n, Hole)


class Out:
    def __init__(self):
        self.V = []
        self.I = []

    def vertex(self, p):
        self.V.append(p)
        return len(self.V) - 1

    def tri(self, a, b, c):
        if not (_is_hole(a) or _is_hole(b) or _is_hole(c)):
            self.I.append((a.index, b.index, c.index))


def _first(rd, q, out):
    acc = (0, 0, 0)
    tri = [None, None, None]
    for k in range(3):
        t, val, _ = rd.read_command()
        if t == 1:
            tri[k] = Hole(val)
        elif t == 0:
            d = rd.read_diff()
            acc = (acc[0] + d[0], acc[1] + d[1], acc[2] + d[2])
            tri[k] = Node(val, acc, out.vertex(q.decode(acc)))
    for k in range(3):
        tri[k].set_neighbors(tri[(k + 1) % 3], tri[_mn(tri, k)])
    out.tri(tri[0], tri[1], tri[2])
    return tri


def _cmp(a, b):
    for x, y in zip(a, b):
        if x - y:
            return x - y
    return len(a) - len(b)


def _rx(A, out):
    g = [0] * len(A)
    i, I = 0, len(A)
    while I > 0:
        g[i] = A[i].span(A[_mn(A, i)], A[_hr(A, i)])
        if g[i] > 1:
            i = _hr(A, i)
            I -= 1
        elif g[i] == 1:
            o, r, Q = A[i], A[_mn(A, i)], A[_hr(A, i)]
            Q.set_after(o, r)
            r.set_before(o, Q)
            out.tri(o, r, Q)
            for k in range(i, len(g) - 1):
                g[k] = g[k + 1]
            del A[i]
            i = _mn(A, i)
            I += 1
        else:
            _rotate(A, len(A) - _hr(A, i))
            del A[len(A) - 2:]
            i, I = 0, len(A)
        if len(A) < 3:
            return
    i = 0
    best = [g[0], g[_mn(A, 0)], g[_hr(A, 0)]]
    for e in range(1, len(A)):
        o = [g[e], g[_mn(A, e)], g[_hr(A, e)]]
        if _cmp(o, best) < 0:
            best, i = o, e
    _rotate(A, len(A) - i)


def _na(out, r, Q, node, off, ref):
    node.set_neighbors(r, Q, off, ref)
    r.set_after(Q, node)
    Q.set_before(r, node)
    out.tri(node, r, Q)


def _vl(cmd, lists, rd, q, out):
    t, val, sh = cmd
    o = lists[0]
    r, Q = o[0], o[-1]
    if t == 0:
        e = r.prev_of(Q)
        if _is_hole(r) or _is_hole(Q) or _is_hole(e) or e is None:
            s = Q.vertex if _is_hole(r) else r.vertex
        else:
            s = q.clamp((Q.vertex[0] + r.vertex[0] - e.vertex[0],
                         Q.vertex[1] + r.vertex[1] - e.vertex[1],
                         Q.vertex[2] + r.vertex[2] - e.vertex[2]))
        d = rd.read_diff()
        n = (s[0] + d[0], s[1] + d[1], s[2] + d[2])
        a = Node(val, n, out.vertex(q.decode(n)))
        _na(out, r, Q, a, 0, None)
        o.append(a)
    elif t == 1:
        h = Hole(val)
        _na(out, r, Q, h, 0, None)
        o.append(h)
    elif t == 2:
        _na(out, r, Q, o[sh], val, o[sh - 1])
        lists.append(o[:sh + 1])
        del o[:sh]
    else:
        g = 1
        while g != len(lists) and len(lists[g]) <= sh:
            sh -= len(lists[g])
            g += 1
        lst = lists[g]
        _rotate(lst, len(lst) - sh)
        _na(out, r, Q, lst[0], val, lst[-1])
        lst.append(lst[0])
        o[0:0] = lst
        del lists[g]


def decode(b: bytes):
    """-> список (V (N,3) в [0,1], F (M,3)) по компонентам."""
    rd = Reader(b)
    q = Quant(rd.prec)
    comps = []
    while rd.has_commands():
        out = Out()
        lists = [_first(rd, q, out)]
        while lists:
            _rx(lists[0], out)
            while len(lists[0]) > 2:
                _vl(rd.read_command(), lists, rd, q, out)
                _rx(lists[0], out)
            lists.pop(0)
        comps.append((np.asarray(out.V, float).reshape(-1, 3), np.asarray(out.I, np.int64).reshape(-1, 3)))
    return comps


if __name__ == "__main__":
    import sys
    for p in sys.argv[1:]:
        cs = decode(open(p, "rb").read())
        for V, F in cs:
            print(p, "verts", len(V), "tris", len(F), "min", V.min(0).round(3), "max", V.max(0).round(3))
