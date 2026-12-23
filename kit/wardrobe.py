"""Hair and clothes. Each piece is a function of the Human, so any person can wear any piece."""
import math
import numpy as np
from . import lib as K


def A(*v):
    return np.array(v, dtype=np.float32)


# ---------- hair ----------
def _scalp(H, d, off):
    """Point on the skull along direction d (unit S space around the skull centre), lifted by off (in S)."""
    c = A(0, .16, .40)
    d = np.asarray(d, dtype=np.float32)
    d = d / np.linalg.norm(d)
    t = np.linspace(.4, 1.9, 300, dtype=np.float32)[:, None]
    f = H.f_head((c + d * t) * H.S + H.C, "skull")
    i = int(np.argmax(f > 0))
    return (c + d * (t[i] + off)) * H.S + H.C, d


def _hairline(u, front=.98, side=-.12, back=-.62):
    """Height of the hairline around the head."""
    y = u[:, 1]
    return front + (side - front) * K.sstep(-.72, -.08, y) + (back - side) * K.sstep(.15, .75, y)


def _cap(H, thick, vox=.05, noise=0.0, **line):
    C, S = H.C, H.S

    def f(p):
        u = (p - C) / S
        d = H.f_head(p, "skull") / S - thick
        d = K.smax(d, (_hairline(u, **line) - u[:, 2]) * .75, .10)
        if noise:
            d = d - noise * np.sin(u[:, 0] * 13 + np.sin(u[:, 2] * 9)) * np.sin(u[:, 1] * 14 + u[:, 2] * 8)
        ear = K.s_ell(np.stack([np.abs(u[:, 0]), u[:, 1], u[:, 2]], 1), (1.10, .16, -.20), (.22, .27, .34))
        return K.smax(d, -ear, .05) * S
    R = 1.7 * S
    o = K.sdf_mesh("hair_cap", f, (-R, C[1] - R, C[2] - 1.2 * S), (R, C[1] + R, C[2] + 1.9 * S), H.vox(vox * S), H.hairm)
    H.r.attach(o, "head")
    return o


def topknot(H):
    """Combed back and tied: strands run from the hairline to the knot."""
    S, C, rng = H.S, H.C, H.rng
    _cap(H, .045, front=1.04, side=-.02)
    kn = A(0, .86, .98)
    c0 = A(0, .16, .40)
    parts = []
    for i in range(int(210 * H.s["detail"])):
        a = rng.uniform(-math.pi, math.pi)
        x, y = math.sin(a), -math.cos(a)
        z = float(_hairline(np.array([[x, y * 1.05, 0]]))[0]) + rng.uniform(-.05, .35) + .07 * math.sin(a * 7)
        d0 = A(x, y, z) - c0
        d0[2] = max(d0[2], -.95)
        d1 = kn - c0
        d0, d1 = d0 / np.linalg.norm(d0), d1 / np.linalg.norm(d1)
        om = math.acos(float(np.clip(d0 @ d1, -.999, .999)))
        pts, j = [], rng.uniform(.045, .095)
        first = -.05
        for t in np.linspace(0, 1, 11):
            d = (math.sin((1 - t) * om) * d0 + math.sin(t * om) * d1) / math.sin(om)
            pts.append(_scalp(H, d, first + (j + .05 * t - first) * min(1, t * 4 + .1))[0])
        r = rng.uniform(.030, .050) * S
        parts.append(K.tube_data(pts, [r * (.12 + .88 * math.sin(math.pi * min(1, .04 + t * .78))) for t in np.linspace(0, 1, 11)], 6, .6))
    # the knot itself: a coil of thick strands
    ks = kn * S + C
    ax = A(0, .72, .55) / np.linalg.norm(A(0, .72, .55))
    u = A(1, 0, 0)
    w = np.cross(ax, u)
    for i in range(int(26 * H.s["detail"]) + 6):
        ph = rng.uniform(0, 6.28)
        pts = []
        for t in np.linspace(0, 1, 16):
            b = ph + t * 4.4
            h = .10 + .46 * (i % 9) / 8 + .06 * math.sin(b * 2)
            R = .36 * math.sin(math.pi * min(.93, max(.10, h / .62))) ** .6
            pts.append(ks + (u * math.cos(b) * R + w * math.sin(b) * R + ax * h) * S)
        parts.append(K.tube_data(pts, [.055 * S * math.sin(math.pi * (t * .9 + .05)) ** .5 for t in np.linspace(0, 1, 16)], 6, .7))
    o = K.mesh("hair", *K.merge_data(parts), H.hairm)
    H.r.attach(o, "head")
    o = K.sdf_mesh("knot_core", lambda p: K.s_ell(p, ks + ax * .30 * S, A(.30, .30, .27) * S), ks - .6 * S, ks + .8 * S, .05 * S, H.hairm)
    H.r.attach(o, "head")
    o = K.mesh("hair_tie", *K.ring_data(ks + ax * .06 * S, ax, .27 * S, .055 * S), H.accm)
    H.r.attach(o, "head")


def short(H):
    _cap(H, .10, noise=.018)


def bald(H):
    pass


def turban(H):
    C, S = H.C, H.S
    _cap(H, .05, vox=.07)

    def f(p):
        u = (p - C) / S
        best = np.full(len(p), 9.0, dtype=np.float32)
        for i, (z, R, tilt) in enumerate(((.92, 1.10, .16), (1.12, 1.08, -.18), (1.34, .92, .12), (1.52, .66, -.1))):
            zz = u[:, 2] - z - tilt * u[:, 0] - .12 * u[:, 1]
            rad = np.sqrt(u[:, 0] ** 2 + ((u[:, 1] - .12) / 1.08) ** 2)
            best = K.smin(best, np.sqrt((rad - R * .92) ** 2 + (zz * .85) ** 2) - .20, .05)
        best = K.smin(best, K.s_ell(u, (0, .15, 1.2), (.95, 1.0, .55)), .05)
        return (best - .012 * np.sin(u[:, 2] * 40 + u[:, 0] * 9)) * S
    R = 1.7 * S
    o = K.sdf_mesh("turban", f, (-R, C[1] - R, C[2] + .4 * S), (R, C[1] + R, C[2] + 2.1 * S), H.vox(.055 * S), H.clothm)
    H.r.attach(o, "head")


def curly_big(H):
    """Big soft curls: a dark core and several hundred corkscrew locks of different size."""
    S, C, rng = H.S, H.C, H.rng
    _cap(H, .20, noise=.05, front=.80, side=-.05, back=-.85)
    parts, n = [], int(620 * H.s["detail"])
    ga = math.pi * (3 - math.sqrt(5))
    for i in range(n):
        z = 1 - 2 * (i + .5) / n * .92
        r = math.sqrt(max(0, 1 - z * z))
        d = A(r * math.cos(i * ga), r * math.sin(i * ga), z)
        p, d = _scalp(H, d, 0)
        u = (p - C) / S
        line = float(_hairline(u[None], front=.80, side=-.02, back=-.95)[0])
        if u[2] < line:
            continue
        if abs(u[0]) > .85 and -.15 < u[1] < .42 and u[2] < .16:
            continue
        near = max(0, 1 - (u[2] - line) / .5)
        fall = A(0, 0, -1) + d * 1.0 + A(rng.uniform(-.5, .5), rng.uniform(-.5, .5), rng.uniform(-.1, .5))
        ax = fall / np.linalg.norm(fall)
        e1 = np.cross(ax, A(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        e1 /= np.linalg.norm(e1)
        e2 = np.cross(ax, e1)
        R = rng.uniform(.07, .125) * S
        ln = rng.uniform(.28, .50) * S * (1 - .25 * near)
        turns = rng.uniform(1.1, 2.0)
        ph = rng.uniform(0, 6.28)
        m = 20
        lift = rng.uniform(.16, .40) * (1 - .45 * near) + .10
        pts, rad = [], []
        for t in np.linspace(0, 1, m):
            b = ph + turns * 6.283 * t
            k = R * (.35 + .9 * math.sin(math.pi * (.12 + t * .78)))
            pts.append(p + d * S * lift * min(1, t * 3.2) + ax * ln * t + (e1 * math.cos(b) + e2 * math.sin(b)) * k)
            rad.append(.047 * S * (.45 + .55 * math.sin(math.pi * min(1, .15 + t * .6))) * (1 - t ** 5 * .9))
        parts.append(K.tube_data(pts, rad, 7, .72))
        if rng.random() < .55:                                             # loose thin strands beside the lock
            q = A(rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)) * .05 * S
            parts.append(K.tube_data([x + q * (1 + 1.6 * j / m) for j, x in enumerate(pts)], [a * .28 for a in rad], 4))
    o = K.mesh("curls", *K.merge_data(parts), H.hairm)
    H.r.attach(o, "head")


HAIR = dict(topknot=topknot, short=short, bald=bald, turban=turban, curly_big=curly_big)


# ---------- period clothes ----------
def dhoti(H):
    """Long cloth tucked for work: full at the thigh, folds that run from the waist, a pleated fall in front."""
    s, P = H.s, H.Pn
    hip, knee = s["hip"], s["knee"]
    legs = [(P[f"thigh.{q}"], P[f"shin.{q}"], P[f"foot.{q}"], g) for q, g in (("L", 1), ("R", -1))]
    t0 = s["thigh_r"][0]
    hem = knee - .165

    def f(p):
        z = p[:, 2]
        d = K.s_ell(p, A(0, .006, hip + .03), A(s["pelvis_r"][0] + .020, s["pelvis_r"][1] + .020, .13))
        for a, b, c, g in legs:
            e = b + (c - b) * .46 + A(g * .006, .008, 0)
            leg = K.smin(K.s_cap(p, a, b + A(0, .004, 0), t0 + .024, t0 + .008), K.s_cap(p, b + A(0, .004, 0), e, t0 + .008, t0 - .004), .04)
            ang = np.arctan2(p[:, 1] - .004, (p[:, 0] - a[0]) * g)
            fold = np.sin(ang * 8 + (z - hip) * 10 * g + 1.5 * np.sin(z * 9 + g)) * .5 + np.sin(ang * 15 - z * 16) * .28
            d = K.smin(d, leg - .0080 * fold * K.sstep(hip + .05, knee, z), .05)
        d = K.smax(d, hem + .010 * np.sin(np.arctan2(p[:, 1], p[:, 0]) * 5) - z, .010)
        inner = np.minimum(*(np.minimum(K.s_cap(p, a - A(0, 0, .02), b, t0 - .001, t0 - .020),
                                        K.s_cap(p, b, b + (c - b) * .9, t0 - .020, t0 - .030)) for a, b, c, g in legs))
        return K.smax(K.smax(d, -inner, .008), z - (s["spine"] + .012), .012)
    R = s["pelvis_r"][0] + .16
    H.add("dhoti", f, (-R, -.24, hem - .03), (R, .24, s["spine"] + .05), .0080, H.clothm, w=lambda p: _loose(H, p))
    # pleated fall
    top, bot = s["spine"] + .005, knee + .02
    y0 = -(s["pelvis_r"][1] + .040)
    v, fc = [], []
    nx, nz = 57, 40
    for j in range(nz):
        t = j / (nz - 1)
        z = top + (bot - top) * t
        half = .042 + .036 * t
        for i in range(nx):
            a = i / (nx - 1)
            wave = math.sin(a * math.pi * 11 + .5 * math.sin(t * 5))
            v.append((-(1 - 2 * a) * half + .008 * math.sin(t * 6), y0 - .010 * wave * (.5 + .7 * t) - .020 * math.sin(math.pi * min(1, t * 1.2)) * (1 - (2 * a - 1) ** 2), z + .006 * math.sin(a * 9)))
    for j in range(nz - 1):
        for i in range(nx - 1):
            k = j * nx + i
            fc.append((k, k + nx, k + nx + 1, k + 1))
    o = K.mesh("pleats", v, fc, H.clothm)
    _thick(o, .003)
    k = np.array([t[2] for t in v])
    a = K.sstep(top - .02, bot, k)
    H.r.attach(o, {"hips": 1 - a, "tail": a * .45, "thigh.L": a * .275, "thigh.R": a * .275})


def _loose(H, p):
    """Wide cloth follows the legs softly, and both legs share the middle."""
    s = H.s
    z = p[:, 2]
    w = K.sstep(s["hip"] + .06, s["hip"] - .14, z)
    side = K.sstep(-.055, .055, p[:, 0])
    e = K.sstep(s["knee"] + .07, s["knee"] - .07, z)
    return {"hips": 1 - w, "thigh.L": w * side * (1 - e), "thigh.R": w * (1 - side) * (1 - e), "shin.L": w * side * e, "shin.R": w * (1 - side) * e}


def _thick(o, t, bevel=False):
    m = o.modifiers.new("s", "SOLIDIFY")
    m.thickness, m.offset = t, 0
    return o


def sash(H):
    s = H.s
    z0 = s["spine"] + .005
    ra, rb = s["waist_r"][0] + .026, s["waist_r"][1] + .028

    def f(p):
        x, y, z = p[:, 0], p[:, 1], p[:, 2] - z0 - .06 * p[:, 0]
        ang = np.arctan2(y / rb, x / ra)
        rad = np.sqrt((x / ra) ** 2 + (y / rb) ** 2)
        d = np.sqrt(((rad - .97) * rb / .42) ** 2 + z ** 2) - .044
        d = d * .45 - .0030 * np.sin(z * 230 + 2.2 * np.sin(ang * 2)) - .0015 * np.sin(z * 420 + ang * 5)
        return K.smin(d, K.s_ell(p, A(ra * .55, -rb * .98, z0 + .004), A(.034, .028, .030)), .008)
    H.add("sash", f, (-ra - .07, -rb - .07, z0 - .09), (ra + .07, rb + .07, z0 + .09), .0062, H.accm)
    for i, (dx, ln) in enumerate(((0, .36), (.030, .29))):
        v, fc = [], []
        nx, nz = 13, 26
        x0, y0 = ra * .55 + dx, -rb * 1.02 - .016 - .006 * i
        for j in range(nz):
            t = j / (nz - 1)
            for k in range(nx):
                a = k / (nx - 1) - .5
                w = .030 + .030 * t
                v.append((x0 + a * w + .012 * t + .006 * math.sin(t * 7 + i), y0 - .006 * math.sin(a * 16 + t * 3) * (.4 + t) - .018 * math.sin(math.pi * min(1, t * 1.6)), z0 - ln * t))
        for j in range(nz - 1):
            for k in range(nx - 1):
                q = j * nx + k
                fc.append((q, q + nx, q + nx + 1, q + 1))
        o = K.mesh(f"sash_tail{i}", v, fc, H.accm)
        _thick(o, .004)
        a = K.sstep(0, .25, np.repeat(np.linspace(0, 1, nz), nx))
        H.r.attach(o, {"hips": 1 - a, "tail": a * .7, "thigh.L": a * .3})


def drape(H, name, m, x0, x1, z_front, z_back, surf, off=.012, fold=.006, nx=22, waves=3.0, uv=True, extra=0.0, skew=0.0, thick=.006):
    """A long cloth laid over the left shoulder. Every row is found by walking a ray to the body, then it hangs."""
    sz = H.s["shoulder"][1] - .05
    rows = []
    for t in np.linspace(0, 1, 15):
        rows.append(("f", z_front + (sz - z_front) * t))
    for a in np.linspace(0, math.pi, 17)[1:-1]:
        rows.append(("a", a))
    for t in np.linspace(0, 1, 15):
        rows.append(("b", sz + (z_back - sz) * t))
    ts = np.linspace(.5, 0, 500, dtype=np.float32)
    grid = []
    for kind, val in rows:
        line = []
        for i in range(nx):
            x = x0 + (x1 - x0) * i / (nx - 1)
            if kind == "f":
                o, d = A(x + skew * (sz - val), 0, val), A(0, -1, 0)
            elif kind == "b":
                o, d = A(x, 0, val), A(0, 1, 0)
            else:
                o, d = A(x, 0, sz), A(0, -math.cos(val), math.sin(val))
            f = surf(o + d * ts[:, None])
            hit = ts[int(np.argmax(f < 0))] if (f < 0).any() else .02
            line.append([o, d, float(hit)])
        grid.append(line)
    # hang: going down the front (and the back) the cloth never moves inwards
    for i in range(nx):
        for rng in (range(14, -1, -1), range(len(rows) - 15, len(rows))):
            far = 0
            for j in rng:
                far = max(far, grid[j][i][2])
                grid[j][i][2] = far
    v, fc, uvs = [], [], []
    H_ = np.array([[c[2] for c in l] for l in grid])
    for _ in range(3):
        H_[:, 1:-1] = (H_[:, :-2] + 2 * H_[:, 1:-1] + H_[:, 2:]) / 4
        H_[1:-1] = (H_[:-2] + 2 * H_[1:-1] + H_[2:]) / 4
    for j, l in enumerate(grid):
        t = j / (len(grid) - 1)
        for i, (o, d, _) in enumerate(l):
            a = i / (nx - 1)
            h = H_[j, i] + off + fold * (1 + math.sin(a * 6.283 * waves + 1.2 * math.sin(t * 5)))
            v.append(o + d * h + A(.004 * math.sin(t * 17 + a * 3), 0, 0))
            uvs.append((a, t))
    for j in range(len(grid) - 1):
        for i in range(nx - 1):
            q = j * nx + i
            fc.append((q, q + nx, q + nx + 1, q + 1))
    o = K.fix_normals(K.mesh(name, v, fc, m))
    set_uv(o, np.array(uvs))
    w = H.weights(K.coords(o), legs=False)
    # the part on the shoulder point moves with the collar bone, not with the arm
    for q in "LR":
        for b in ("arm", "fore", "hand"):
            if f"{b}.{q}" in w:
                w[f"clav.{q}"] = w.get(f"clav.{q}", 0) + w[f"{b}.{q}"] * .65
                w[f"{b}.{q}"] = w[f"{b}.{q}"] * .35
    H.r.attach(o, w)
    sd = o.modifiers.new("sub", "SUBSURF")
    sd.levels = sd.render_levels = 1
    _thick(o, thick)
    return o


def set_uv(o, uv):
    l = o.data.uv_layers.new(name="UVMap")
    idx = np.empty(len(o.data.loops), dtype=np.int32)
    o.data.loops.foreach_get("vertex_index", idx)
    l.data.foreach_set("uv", uv[idx].astype(np.float32).ravel())


def uppercloth(H):
    s = H.s
    x = s["shoulder"][0]
    drape(H, "uppercloth", H.accm, x * .34, x * .92, s["chest"] - .04, s["spine"] + .03, lambda p: K.smin(H.f_torso(p), H.f_arm(p, "L"), .035), waves=3.5, fold=.005)


def earrings(H):
    S, C = H.S, H.C
    for g in (1, -1):
        c = A(g * 1.05 * S, C[1] + .06 * S, C[2] - .62 * S)
        o = K.mesh("earring", *K.ring_data(c, (1, 0, 0), .105 * S, .026 * S), H.gold)
        H.r.attach(o, "head")


def bangles(H):
    for q in "LR":
        wr, el = H.Pn[f"hand.{q}"], H.Pn[f"fore.{q}"]
        d = (wr - el) / np.linalg.norm(wr - el)
        r = H.s["arm_r"][3]
        o = K.mesh("bangle." + q, *K.ring_data(wr - d * .022, d, r + .009, .0062), H.gold)
        H.r.attach(o, "fore." + q)


def armlet(H):
    a, b = H.Pn["arm.R"], H.Pn["fore.R"]
    d = (b - a) / np.linalg.norm(b - a)
    r = (H.s["arm_r"][0] + H.s["arm_r"][1]) / 2
    H.r.attach(K.mesh("armlet", *K.ring_data(a + (b - a) * .52, d, r + .003, .008), H.gold), "arm.R")


CLOTHES = dict(dhoti=dhoti, sash=sash, uppercloth=uppercloth, earrings=earrings, bangles=bangles, armlet=armlet)
