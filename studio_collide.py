"""How deep two parts run into each other, measured on their triangles.

LDraw parts are surfaces, not solids: they have open edges, doubled faces and faces hidden inside, so there is no
simple inside and outside. Two parts collide where their surfaces cut through each other, or where a point is
surrounded on all sides by the material of both. Parts that fit together only touch, or cut each other by a hair.
"""
import numpy as np

CHUNK = 1_000_000  # triangle pairs compared at once


def _rays() -> np.ndarray:
    """Rotations that turn a ray direction into the z axis: along the axes (up and down first, that is where most
    openings are), and diagonal ones, tilted a little so that they do not run along faces."""
    axes = [(0, 1, 0), (0, -1, 0), (1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)]
    tilted = np.array([[x, y, z] for y in (1, -1, 0) for x in (0, -1, 1) for z in (0, -1, 1)
                       if abs(x) + abs(y) + abs(z) > 1]) @ np.array(
        [[1, 0.031, -0.047], [-0.031, 1, 0.031], [0.047, -0.031, 1]])
    out = []
    for d in np.concatenate([axes, tilted]):
        d = d / np.linalg.norm(d)
        u = np.cross(d, np.eye(3)[np.argmin(np.abs(d))])
        u /= np.linalg.norm(u)
        out.append(np.column_stack([u, np.cross(d, u), d]))
    return np.array(out)


RAYS = _rays()


def _boxes(tris):
    return tris.min(axis=1), tris.max(axis=1)


def _candidates(a, b, ids_a, ids_b, lo, hi, depth=0):
    """Index pairs of triangles whose boxes overlap within lo..hi; halves the space until the lists are short."""
    (alo, ahi), (blo, bhi) = a, b
    ids_a = ids_a[((alo[ids_a] <= hi) & (ahi[ids_a] >= lo)).all(axis=1)]
    ids_b = ids_b[((blo[ids_b] <= hi) & (bhi[ids_b] >= lo)).all(axis=1)]
    if not len(ids_a) or not len(ids_b):
        return
    if len(ids_a) * len(ids_b) > CHUNK and depth < 12:
        k = int(np.argmax(hi - lo))
        middle = (lo[k] + hi[k]) / 2
        left, right = hi.copy(), lo.copy()
        left[k] = right[k] = middle
        yield from _candidates(a, b, ids_a, ids_b, lo, left, depth + 1)
        yield from _candidates(a, b, ids_a, ids_b, right, hi, depth + 1)
        return
    step = max(1, CHUNK // len(ids_b))
    for s in range(0, len(ids_a), step):
        part = ids_a[s:s + step]
        hit = np.ones((len(part), len(ids_b)), dtype=bool)
        for k in range(3):
            hit &= (alo[part, None, k] <= bhi[None, ids_b, k]) & (ahi[part, None, k] >= blo[None, ids_b, k])
        i, j = np.nonzero(hit)
        yield part[i], ids_b[j]


def _normals(tris):
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    size = np.linalg.norm(n, axis=1)
    return n / np.maximum(size, 1e-12)[:, None], size > 1e-6


def _interval(tris, dist, line):
    """Where triangles cut by a plane (corner distances 'dist') meet it, as an interval along 'line'."""
    t = np.einsum("nij,nj->ni", tris, line)
    lo, hi = np.full(len(tris), np.inf), np.full(len(tris), -np.inf)
    for p, q in ((0, 1), (1, 2), (2, 0)):
        dp, dq = dist[:, p], dist[:, q]
        cut = (dp <= 0) != (dq <= 0)
        at = t[:, p] + (t[:, q] - t[:, p]) * dp / np.where(cut, dp - dq, 1)
        lo, hi = np.where(cut, np.minimum(lo, at), lo), np.where(cut, np.maximum(hi, at), hi)
    return lo, hi


class Solid:
    """A part's triangles, with what is needed to compare it with others; worked out once per part."""

    def __init__(self, tris: np.ndarray):
        self.tris = np.asarray(tris, dtype=float)
        self.lo, self.hi = self.tris.min(axis=(0, 1)), self.tris.max(axis=(0, 1))
        self._grids: dict[int, _Grid] = {}
        self._probes: np.ndarray | None = None

    def clearance(self, points: np.ndarray) -> np.ndarray:
        """Distance from points to the surface around them; 0 for points outside, from where some ray meets nothing."""
        out = np.zeros(len(points))
        alive = np.nonzero(((points > self.lo) & (points < self.hi)).all(axis=1))[0]
        nearest = np.full(len(alive), np.inf)
        for k in range(len(RAYS)):
            if not len(alive):
                return out
            if k not in self._grids:
                self._grids[k] = _Grid(self.tris @ RAYS[k])
            away = self._grids[k].first_hit(points[alive] @ RAYS[k])
            keep = np.isfinite(away)
            alive, nearest = alive[keep], np.minimum(nearest, away)[keep]
        out[alive] = np.maximum(nearest, 0)
        return out

    def probes(self) -> np.ndarray:
        """Points just below (and above) the part's largest faces and others spread over it."""
        if self._probes is None:
            normals, ok = _normals(self.tris)
            size = np.linalg.norm(np.cross(self.tris[:, 1] - self.tris[:, 0], self.tris[:, 2] - self.tris[:, 0]), axis=1)
            order = np.argsort(-size, kind="stable")[:np.count_nonzero(ok)]
            if len(order) > 160:
                order = np.concatenate([order[:80], order[np.linspace(80, len(order) - 1, 80).astype(int)]])
            t, n = self.tris[order], normals[order]
            centre = t.mean(axis=1)
            large = size[order] > 100
            on = np.concatenate([centre, *((t[large, k] + centre[large]) / 2 for k in range(3))])
            n = np.concatenate([n, *[n[large]] * 3])
            self._probes = np.concatenate([on + n * d for d in (0.6, -0.6, 1.6, -1.6, 3, -3)])
            self._probe_clearance = np.full(len(self._probes), np.nan)
        return self._probes

    def probe_clearance(self, ids: np.ndarray) -> np.ndarray:
        """Clearance of some of the probes in the part itself."""
        new = ids[np.isnan(self._probe_clearance[ids])]
        self._probe_clearance[new] = self.clearance(self._probes[new])
        return self._probe_clearance[ids]


def _spread(counts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """For groups of the given sizes: the group of every member, and its number within the group."""
    group = np.repeat(np.arange(len(counts)), counts)
    return group, np.arange(len(group)) - np.repeat(np.cumsum(counts) - counts, counts)


class _Grid:
    """Triangles sorted into the cells of a grid in the xy plane, to find what lies above a point."""

    def __init__(self, t: np.ndarray):
        u, v = t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]
        area = u[:, 0] * v[:, 1] - v[:, 0] * u[:, 1]
        ok = np.abs(area) > 1e-6
        t, u, v, area = t[ok], u[ok], v[ok], area[ok]
        # barycentric coordinates and height above the plane as linear functions of x and y: c + a * x + b * y
        x, y, z = t[:, 0].T
        va, vb = v[:, 1] / area, -v[:, 0] / area
        wa, wb = -u[:, 1] / area, u[:, 0] / area
        za, zb = va * u[:, 2] + wa * v[:, 2], vb * u[:, 2] + wb * v[:, 2]
        self.planes = np.stack([-va * x - vb * y, va, vb, -wa * x - wb * y, wa, wb, z - za * x - zb * y, za, zb], axis=1)
        self.n = n = int(np.clip(np.sqrt(len(t)), 1, 64))
        lo, hi = _boxes(t[:, :, :2]) if len(t) else (np.zeros((1, 2)), np.ones((1, 2)))
        self.lo = lo.min(axis=0) - 0.01
        self.cell = (hi.max(axis=0) + 0.01 - self.lo) / n
        first = ((lo - 1e-3 - self.lo) / self.cell).astype(int).clip(0, n - 1)
        size = ((hi + 1e-3 - self.lo) / self.cell).astype(int).clip(0, n - 1) - first + 1
        owner, k = _spread(size.prod(axis=1) if len(t) else np.zeros(0, dtype=int))
        cells = (first[owner, 0] + k // size[owner, 1]) * n + first[owner, 1] + k % size[owner, 1]
        self.members = owner[np.argsort(cells, kind="stable")]
        self.count = np.bincount(cells, minlength=n * n)
        self.start = np.cumsum(self.count) - self.count

    def first_hit(self, p: np.ndarray) -> np.ndarray:
        """Distance along z from points to the first triangle above them, inf if there is none."""
        out = np.full(len(p), np.inf)
        cell = np.floor((p[:, :2] - self.lo) / self.cell).astype(int)
        inside = np.nonzero(((cell >= 0) & (cell < self.n)).all(axis=1))[0]
        cell = cell[inside] @ [self.n, 1]
        group, k = _spread(self.count[cell])
        point = inside[group]
        c = self.planes[self.members[self.start[cell][group] + k]]
        x, y, z = p[point].T
        v, w = c[:, 0] + c[:, 1] * x + c[:, 2] * y, c[:, 3] + c[:, 4] * x + c[:, 5] * y
        away = c[:, 6] + c[:, 7] * x + c[:, 8] * y - z
        hit = (v >= -1e-6) & (w >= -1e-6) & (v + w <= 1 + 1e-6) & (away > -1e-3)
        np.minimum.at(out, point[hit], away[hit])
        return out


def _cut_depth(a: np.ndarray, b: np.ndarray, ignore: float) -> tuple[float, np.ndarray | None]:
    """How far the surfaces of a and b (triangles) reach through each other, and where. Cuts up to 'ignore' are left out."""
    abox, bbox = _boxes(a), _boxes(b)
    lo = np.maximum(abox[0].min(axis=0), bbox[0].min(axis=0))
    hi = np.minimum(abox[1].max(axis=0), bbox[1].max(axis=0))
    if (hi < lo).any():
        return 0.0, None
    na, oka = _normals(a)
    nb, okb = _normals(b)
    best, where = 0.0, None
    for i, j in _candidates(abox, bbox, np.nonzero(oka)[0], np.nonzero(okb)[0], lo, hi):
        for first in (True, False):  # corners of each triangle on both sides of the other's plane
            t, plane, n = (b[j], a[i], na[i]) if first else (a[i], b[j], nb[j])
            d = np.einsum("nij,nj->ni", t - plane[:, :1], n)
            reach = np.minimum(d.max(axis=1), -d.min(axis=1))
            keep = reach > max(ignore, best)
            i, j = i[keep], j[keep]
            if first:
                db, rb = d[keep], reach[keep]
            else:
                da, ra, db, rb = d[keep], reach[keep], db[keep], rb[keep]
        if not len(i):
            continue
        line = np.cross(na[i], nb[j])
        line /= np.maximum(np.linalg.norm(line, axis=1), 1e-12)[:, None]
        alo, ahi = _interval(a[i], da, line)
        blo, bhi = _interval(b[j], db, line)
        length = np.minimum(ahi, bhi) - np.maximum(alo, blo)
        value = np.minimum(np.minimum(ra, rb), 2 * length)
        k = int(np.argmax(value))
        if value[k] > max(ignore, best):
            best = float(value[k])
            middle = np.maximum(alo[k], blo[k]) + length[k] / 2
            # the point on both planes that lies in the middle of the cut
            planes = np.stack([na[i[k]], nb[j[k]], line[k]])
            where = np.linalg.lstsq(planes, np.array([na[i[k]] @ a[i[k], 0], nb[j[k]] @ b[j[k], 0], middle]), rcond=None)[0]
    return best, where


def penetration(a: Solid, b: Solid, turn: np.ndarray, shift: np.ndarray, ignore: float) -> tuple[float, np.ndarray | None]:
    """Approximate depth in LDU to which two parts occupy the same space, 0 if not more than 'ignore', and where.

    Part b is rotated by 'turn' and moved by 'shift' relative to a; the result is in the coordinates of a.
    """
    depth, where = _cut_depth(a.tris, b.tris @ turn.T + shift, ignore)
    if depth:
        return depth, where
    back = np.linalg.pinv(turn)
    best, where = ignore, None
    for first, second in ((a, b), (b, a)):
        points = first.probes()
        there = (points - shift) @ back.T if first is a else points @ turn.T + shift
        ids = np.nonzero(((there > second.lo) & (there < second.hi)).all(axis=1))[0]
        own = first.probe_clearance(ids)  # remembered, so this comes first
        ids, own = ids[2 * own > best], own[2 * own > best]
        if len(ids):
            both = 2 * np.minimum(own, second.clearance(there[ids]))
            k = int(np.argmax(both))
            if both[k] > best:
                best, where = float(both[k]), points[ids[k]] if first is a else there[ids[k]]
    return (best, where) if where is not None else (0.0, None)
