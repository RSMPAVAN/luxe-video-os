"""Eyes, lids, brows, teeth and tongue shared by every person and animal."""
import math
import numpy as np
from . import lib as K
from .lib import mesh, mat, tube_data


def eyeball(rig, side, c, r, iris="#6B3A1C", iris_deg=33, pupil_deg=15, turn=0):
    """Ball with its pole forward. Rings follow the iris and pupil edges, so they are perfectly round."""
    ms = [mat("eye_white", "#F3EEE4", .22, coat=.5), mat("eye_iris_" + iris[1:], iris, .3, coat=1, var=.45, scale=90),
          mat("eye_pupil", "#070606", .15, coat=1), mat("eye_ring", "#1E0F08", .3, coat=1)]
    rings = [0, pupil_deg * .5, pupil_deg, pupil_deg + .01, iris_deg * .86, iris_deg, iris_deg + .01, iris_deg + 8, iris_deg + 24, iris_deg + 45, 120, 150, 180]
    seg, v, f, mi = 40, [], [], []
    ct, st = math.cos(math.radians(turn)), math.sin(math.radians(turn))
    for a in rings:
        a = math.radians(a)
        k = r * (1 + .03 * max(0, math.cos(a) - math.cos(math.radians(iris_deg + 6))) / .2)
        for i in range(seg):
            b = 2 * math.pi * i / seg
            x, y, z = k * math.sin(a) * math.cos(b), -k * math.cos(a), k * math.sin(a) * math.sin(b)
            v.append((c[0] + x * ct - y * st, c[1] + x * st + y * ct, c[2] + z))
    for j in range(len(rings) - 1):
        k = 2 if rings[j + 1] <= pupil_deg else 1 if rings[j + 1] <= iris_deg * .87 else 3 if rings[j + 1] <= iris_deg else 0
        for i in range(seg):
            a, b = j * seg + i, j * seg + (i + 1) % seg
            f.append((a, b, b + seg, a + seg))
            mi.append(k)
    o = mesh("eye." + side, v, f)
    for x in ms:
        o.data.materials.append(x)
    o.data.polygons.foreach_set("material_index", np.array(mi, dtype=np.int32))
    rig.attach(o, "eye." + side)


def lid(rig, side, c, r, upper, edge, m, lash=None):
    """A slice of a ball that turns about the eye's own axis, with a soft rolled rim."""
    R, n, k = r * 1.05, 24, 14
    sg, span = (1 if upper else -1), 150
    v, f = [], []
    rows = [(1.5, 1.0), (-1.5, 1.02), (-2, 1.07), (1, 1.11), (6, 1.125), (12, 1.10)] + [(12 + (span - 12) * j / k, 1.08) for j in range(1, k + 1)]
    for da, kr in rows:
        for i in range(n + 1):
            b = math.pi * i / n
            x, w = math.cos(b), max(0, math.sin(b))
            # almond shape: the rim comes back to the eye's axis at both corners
            a = math.radians((edge * (.35 + .65 * w ** .8) + da) * sg)
            v.append((c[0] + R * kr * x, c[1] - R * kr * w * math.cos(a), c[2] + R * kr * w * math.sin(a)))
    for j in range(len(rows) - 1):
        for i in range(n):
            a = j * (n + 1) + i
            q = (a, a + 1, a + n + 2, a + n + 1)
            f.append(q if upper else q[::-1])
    b = f"lid_{'up' if upper else 'lo'}.{side}"
    o = K.fix_normals(mesh(b, v, f, m))
    rig.attach(o, b)
    if upper and lash:
        pts = []
        for i in range(1, n):
            t = math.pi * i / n
            x, w = math.cos(t), math.sin(t)
            a = math.radians(edge * (.35 + .65 * w ** .8) - 2.5)
            pts.append((c[0] + R * 1.085 * x, c[1] - R * 1.085 * w * math.cos(a), c[2] + R * 1.085 * w * math.sin(a)))
        o = mesh("lash." + side, *tube_data(pts, [r * .05 * math.sin(math.pi * (i + 1) / (len(pts) + 1)) ** .5 for i in range(len(pts))], 6), lash)
        rig.attach(o, b)


def hairs(rng, base, count, spread, length, rad, lean, sides=4, bend=.3, seg=5):
    """A tuft of tapered strands. base(t) -> (point, outward, along) for t in 0..1."""
    parts = []
    for _ in range(count):
        t = rng.random()
        p, out, along = (np.array(x, dtype=float) for x in base(t))
        up = np.cross(along, out)
        p = p + up * rng.uniform(-1, 1) * spread(t) + out * rng.uniform(-.2, .5) * spread(t)
        d = along * lean(t) + up * rng.uniform(-.25, .25) + out * rng.uniform(.0, .35)
        d /= np.linalg.norm(d)
        L = length(t) * rng.uniform(.7, 1.15)
        c = -out * bend * L
        pts = [p + d * L * s + c * s * s for s in np.linspace(0, 1, seg)]
        parts.append(tube_data(pts, [rad * (1 - s ** 2.2) + rad * .05 for s in np.linspace(0, 1, seg)], sides))
    return K.merge_data(parts)


def mouth_inside(o, F, slot):
    """Paint the faces inside the mouth with their own dark red material."""
    p = K.coords(o)
    x0, y0, z0 = F["mouth"]
    o.data.materials.append(K.mat("mouth_in", "#4A0F14", .55))
    r = np.sqrt(((p[:, 0] - x0) / F["w0"]) ** 2 + ((p[:, 2] - z0) / F["h0"]) ** 2)
    inside = (r < 1.02) & (p[:, 1] > y0 + F["w0"] * .30) & (p[:, 1] < y0 + F["depth"] * 2.4)
    mi = np.zeros(len(o.data.polygons), dtype=np.int32)
    o.data.polygons.foreach_get("material_index", mi)
    for i, q in enumerate(o.data.polygons):
        if inside[q.vertices[0]] and inside[q.vertices[2]]:
            mi[i] = slot
    o.data.polygons.foreach_set("material_index", mi)


def mouth_bits(r, F):
    x0, y0, z0 = F["mouth"]
    w = F["w0"]
    tm, tg = K.mat("teeth", "#F1EADB", .28, coat=.4), K.mat("tongue", "#B8494A", .42, coat=.3)

    def row(p, zc, h):
        q = p - np.array((x0, y0 + w * 1.10, zc), dtype=np.float32)
        ang = np.arctan2(q[:, 0], -q[:, 1])
        rad = np.sqrt(q[:, 0] ** 2 + (q[:, 1] * 1.12) ** 2)
        k = np.maximum(np.abs(rad - w * .84) - w * .07, np.abs(q[:, 2]) - h)
        k = k + w * .012 * np.exp(-(np.sin(ang * 9) / .18) ** 2)       # soft gaps between teeth
        return K.smax(k, q[:, 1] - w * .1, w * .05)
    v = w * .055
    for nm, zc, h, kind in (("teeth_up", z0 + w * .20, w * .17, "upper"), ("teeth_lo", z0 - w * .30, w * .12, "lower")):
        o = K.sdf_mesh(nm, lambda p: row(p, zc, h), (-w * 1.1, y0 - w * .1, zc - w * .4), (w * 1.1, y0 + w * 1.4, zc + w * .4), v, tm)
        r.attach(o, "head", (F, kind))
    o = K.sdf_mesh("tongue", lambda p: K.s_ell(p, (x0, y0 + w * 1.05, z0 - w * .40), (w * .56, w * .74, w * .18)),
                   (-w * .8, y0, z0 - w * .8), (w * .8, y0 + w * 2, z0), v * 1.5, tg)
    o["tongue"] = 1.0
    r.attach(o, "head", (F, "lower"))
