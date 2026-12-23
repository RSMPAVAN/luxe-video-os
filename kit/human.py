"""One humanoid for the whole studio. A spec (plain numbers and names) goes in, a rigged, talking person comes out.
Change age, build, skin, hair and clothes in the spec; the skeleton, the acting and the nine mouths stay the same."""
import copy
import math
import random
import numpy as np
from . import lib as K
from . import face as FC
from .rig import Rig, FINGERS


def A(*v):
    return np.array(v, dtype=np.float32)


BASE = dict(
    name="person", seed=1, detail=1.0,
    skin="#A8663E", blush="#B4442F", lip="#8E4436", iris="#5A3016", stubble=0.0, stubble_color="#4A3228",
    # joints, metres. eye_z: eye line. S: half the width of the skull
    ankle=.075, foot_x=.095, knee=.445, hip=.845, hip_x=.088, spine=.955, chest=1.12, shoulder=(.176, 1.312),
    upper=.265, fore=.235, arm_angle=40, neck=1.372, head_joint=1.452, eye_z=1.580, head_y=-.018, S=.120,
    # body thickness
    chest_r=(.158, .108, .150), waist_r=(.122, .096, .150), pelvis_r=(.135, .112, .110), belly=None,
    shoulder_r=.066, arm_r=(.053, .044, .043, .031), thigh_r=(.086, .058), calf_r=(.055, .037), calf=.052,
    neck_r=(.055, .062), hand=1.0, foot=(.041, .168), pecs=.012,
    head=dict(jaw=.80, jaw_z=-.56, chin=.26, cheeks=.30, cheek_out=.50, double=0.0, nose=.150, nose_len=.30, nose_w=.135,
              eye_x=.41, eye_r=.245, lids=(31, 27), ear=1.0, brow=.12, mouth_z=-.82, mouth_w=.33, lip=1.0, crown=1.02, back=1.12),
    hair="topknot", hair_color="#1C1516", brow_thick=.072, moustache=None,
    clothes=["dhoti", "sash", "earrings", "bangles"], cloth="#EFE0C2", accent="#D6432B",
    style={},
)


def merge(a, b):
    out = copy.deepcopy(a)
    for k, v in (b or {}).items():
        out[k] = merge(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) else copy.deepcopy(v)
    return out


def vary(spec, seed):
    """A different person from the same recipe: used for crowds and small parts."""
    r = random.Random(seed)
    s = merge(BASE, spec)
    s["seed"], s["name"] = seed, f"{s['name']}_{seed}"
    s["skin"] = r.choice(["#8B5231", "#A8663E", "#B97A4C", "#7A452A", "#C48A5C"])
    fat = r.uniform(.9, 1.28)
    for n in ("chest_r", "waist_r", "pelvis_r"):
        s[n] = tuple(v * fat if i < 2 else v for i, v in enumerate(s[n]))
    h = s["head"]
    h["jaw"] *= r.uniform(.9, 1.15)
    h["nose"] *= r.uniform(.85, 1.3)
    h["cheeks"] *= r.uniform(.8, 1.3)
    s["hair"] = r.choice(["topknot", "short", "turban", "bald"])
    s["hair_color"] = r.choice(["#1C1516", "#241A18", "#6E6660", "#B9B2A8"])
    s["moustache"] = r.choice([None, None, "thin", "thick"])
    s["cloth"] = r.choice(["#EFE0C2", "#DCC9A2", "#C9B79A", "#B9A98C", "#E6D3AE"])
    s["accent"] = r.choice(["#8E6B4A", "#7B8A73", "#A08A62", "#5F7F86"])
    return s


class Human:
    def __init__(self, spec=None):
        s = self.s = merge(BASE, spec)
        self.rng = random.Random(s["seed"])
        self.C = A(0, s["head_y"], s["eye_z"])
        self.S = s["S"]
        self.hand_axes = {}
        self.r = Rig(s["name"], self._joints())
        self.Pn = {k: A(*v[1]) for k, v in self.r.J.items()}
        self._materials()
        self._measure_face()
        self.body()
        self.face()
        if s["hair"]:
            HAIR[s["hair"]](self)
        if s["moustache"]:
            self.moustache(s["moustache"])
        for c in s["clothes"]:
            CLOTHES[c](self)
        self.style = {**dict(size=self.S / .10, lids=tuple(s["head"]["lids"]), toe=s["foot"][1] * .85, heel=.05), **s["style"]}

    def vox(self, v):
        return v / self.s["detail"]

    # ---------- skeleton ----------
    def _joints(self):
        s, J = self.s, {}
        J["root"] = (None, (0, 0, 0))
        J["hips"] = ("root", (0, 0, s["hip"] + .03))
        J["spine"] = ("hips", (0, 0, s["spine"]))
        J["chest"] = ("spine", (0, 0, s["chest"]))
        J["neck"] = ("chest", (0, .008, s["neck"]))
        J["head"] = ("neck", (0, s["head_y"] + .01, s["head_joint"]))
        J["tail"] = ("hips", (0, 0, s["spine"]))
        if s["belly"]:
            J["belly"] = ("spine", tuple(s["belly"][0]))
        a = math.radians(s["arm_angle"])
        C, S, h = self.C, self.S, s["head"]
        self.eye = A(h["eye_x"] * S, C[1] - h.get("eye_y", .60) * S, C[2])
        for q, g in (("L", 1), ("R", -1)):
            sx, sz = s["shoulder"]
            d = A(g * math.sin(a), 0, -math.cos(a))
            sh = A(g * sx, .004, sz)
            el = sh + d * s["upper"]
            wr = el + (d + A(0, -.09, 0)) * s["fore"]
            J[f"clav.{q}"] = ("chest", (g * .04, 0, sz - .01))
            J[f"arm.{q}"] = (f"clav.{q}", tuple(sh))
            J[f"fore.{q}"] = (f"arm.{q}", tuple(el))
            J[f"hand.{q}"] = (f"fore.{q}", tuple(wr))
            for f, (o, t, _) in self.hand_layout(wr, el, g).items():
                J[f"{f}1.{q}"] = (f"hand.{q}", tuple(o))
                J[f"{f}2.{q}"] = (f"{f}1.{q}", tuple(t))
            J[f"thigh.{q}"] = ("hips", (g * s["hip_x"], 0, s["hip"]))
            J[f"shin.{q}"] = (f"thigh.{q}", (g * (s["hip_x"] + s["foot_x"]) / 2, -.014, s["knee"]))
            J[f"foot.{q}"] = (f"shin.{q}", (g * s["foot_x"], .006, s["ankle"]))
            e = (g * self.eye[0], self.eye[1], self.eye[2])
            for b in ("eye", "lid_up", "lid_lo"):
                J[f"{b}.{q}"] = ("head", e)
            J[f"brow.{q}"] = ("head", (g * h["eye_x"] * S, C[1] - .95 * S, C[2] + .45 * S))
        return J

    def hand_layout(self, wr, el, g):
        """Finger joints: base, middle, tip. The thumb side is forward (-Y), the palm faces the body."""
        k = self.s["hand"]
        d = (wr - el) / np.linalg.norm(wr - el)
        fw = A(0, -1, 0)
        fw = fw - d * (fw @ d)
        fw /= np.linalg.norm(fw)
        out = {}
        for f, w, base, l1, l2 in (("index", .027, .082, .036, .030), ("middle", .009, .086, .040, .032),
                                   ("ring", -.009, .083, .036, .030), ("pinky", -.026, .076, .029, .024)):
            o = wr + (d * base + fw * w) * k
            dd = d + fw * w * 1.6
            dd /= np.linalg.norm(dd)
            out[f] = (o, o + dd * l1 * k, o + dd * (l1 + l2) * k)
        n = A(-g * .7, 0, -.25)
        o = wr + (d * .026 + fw * .024) * k
        dd = d * .62 + fw * .78 + n * .22
        dd /= np.linalg.norm(dd)
        m = o + dd * .040 * k
        d2 = d * .86 + fw * .50 + n * .12
        out["thumb"] = (o, m, m + d2 / np.linalg.norm(d2) * .032 * k)
        self.hand_axes[g] = (d, fw)
        return out

    # ---------- materials ----------
    def _materials(self):
        s = self.s
        self.skin = skin_material(s["name"] + "_skin", s["skin"], (("blush", s["blush"]), ("stubble", s["stubble_color"]), ("lips", s["lip"])))
        self.hairm = K.mat("hair_" + s["hair_color"][1:], s["hair_color"], .55, var=.25, scale=40, spec=.35)
        self.clothm = K.mat("cloth_" + s["cloth"][1:], s["cloth"], .88, var=.07, scale=9, bump=.16, bscale=260, sheen=.12)
        self.accm = K.mat("cloth_" + s["accent"][1:], s["accent"], .80, var=.10, scale=8, bump=.18, bscale=240, sheen=.12)
        self.gold = K.mat("gold", "#D9A441", .28, metal=.95)

    # ---------- shapes ----------
    def f_neck(self, p):
        s = self.s
        r0, r1 = s["neck_r"]
        return K.s_cap(p, A(0, .012, s["neck"] - .03), A(0, self.C[1] + .035, self.C[2] - .72 * self.S), r1, r0)

    def f_torso(self, p):
        s = self.s
        sx, sz = s["shoulder"]
        d = K.s_ell(p, A(0, .004, (s["chest"] + sz) / 2 - .01), s["chest_r"])
        d = K.smin(d, K.s_ell(p, A(0, .0, (s["spine"] + s["chest"]) / 2), s["waist_r"]), .07)
        d = K.smin(d, K.s_ell(p, A(0, .008, s["hip"] + .035), s["pelvis_r"]), .06)
        if s["belly"]:
            d = K.smin(d, K.s_ell(p, *s["belly"]), .08)
        d = K.smin(d, K.s_cap(p, A(-sx * .72, .012, sz + .008), A(sx * .72, .012, sz + .008), s["shoulder_r"] * .86), .06)
        if s["pecs"]:
            for g in (1, -1):
                d = K.smin(d, K.s_ell(p, A(g * .066, -s["chest_r"][1] * .62, sz - .085), A(.074, .040, .050)), .05)
        d = K.smin(d, self.f_neck(p), .05)
        return K.smin(d, K.s_cap(p, A(-.085, .03, sz + .03), A(.085, .03, sz + .03), .038), .05)      # trapezius

    def f_arm(self, p, q):
        a, b, c = (self.Pn[f"{n}.{q}"] for n in ("arm", "fore", "hand"))
        r = self.s["arm_r"]
        d = K.smin(K.s_cap(p, a, b, r[0], r[1]), K.s_cap(p, b, c, r[2], r[3]), .02)
        d = K.smin(d, K.s_ell(p, a, (self.s["shoulder_r"] * .92,) * 3), .03)
        return K.smin(d, K.s_cap(p, b, b + (c - b) * .45, r[2] * 1.05, r[2] * .92), .03)

    def f_hand(self, p, q):
        g = 1 if q == "L" else -1
        el, wr = self.Pn[f"fore.{q}"], self.Pn[f"hand.{q}"]
        k = self.s["hand"]
        L = self.hand_layout(wr, el, g)
        d, fw = self.hand_axes[g]
        n = np.cross(d, fw)
        qv = (p - (wr + d * .046 * k)) @ np.stack([d, fw, n], 1)
        h = K.s_box(qv, (0, 0, 0), (.044 * k, .037 * k, .017 * k), .015 * k)
        h = K.smin(h, K.s_cap(p, wr - d * .03, wr + d * .02 * k, self.s["arm_r"][3], .024 * k), .02 * k)
        th = L["thumb"]
        h = K.smin(h, K.s_cap(p, wr + (d * .02 + fw * .012) * k, th[0] + d * .012 * k, .021 * k, .018 * k), .014 * k)
        for f, rad in (("index", .0118), ("middle", .0122), ("ring", .0115), ("pinky", .0102), ("thumb", .0138)):
            o, m, t = L[f]
            fd = K.smin(K.s_cap(p, o - (m - o) * .3, m, rad * 1.08 * k, rad * k), K.s_cap(p, m, t, rad * k, rad * .88 * k), .002 * k)
            h = K.smin(h, fd, .0055 * k)
        return h

    def f_leg(self, p, q):
        s = self.s
        g = 1 if q == "L" else -1
        a, b, c = (self.Pn[f"{n}.{q}"] for n in ("thigh", "shin", "foot"))
        d = K.smin(K.s_cap(p, a, b, *s["thigh_r"]), K.s_cap(p, b, c, *s["calf_r"]), .03)
        d = K.smin(d, K.s_ell(p, b + (c - b) * .33 + A(0, .020, 0), A(s["calf"], s["calf"], (b[2] - c[2]) * .30)), .03)
        d = K.smin(d, K.s_ell(p, b + A(0, -.016, .0), (.040, .036, .046)), .02)
        w, L = s["foot"]
        k, z = w / .040, c[2]
        f = K.s_cap(p, c + A(0, .024, -z + .036), c + A(g * .008, -L * .62, -z + .030), .036 * k, .030 * k)
        f = K.smin(f, K.s_ell(p, c + A(g * .006, -L * .66, -z + .024), A(w * 1.12, L * .36, .026)), .03)
        for i in range(5):                                                       # toes
            t = c + A(g * (-.030 + .0165 * i) * k, -L * (.99 - .075 * i), -z + .017)
            rr = (.0145 if i == 0 else .0105) * k
            f = K.smin(f, K.s_cap(p, t + A(0, .035, .004), t, rr, rr), .007)
        d = K.smin(d, f, .035)
        return K.smax(d, .002 - p[:, 2], .006)

    # ---------- weights: every cloth and body part asks the same function ----------
    def weights(self, p, arms=True, legs=True, belly=True):
        s, P = self.s, self.Pn
        z = p[:, 2]
        out = {}
        k1 = K.sstep(s["hip"] + .02, s["spine"] + .06, z)
        k2 = K.sstep(s["spine"] + .02, s["chest"] + .07, z)
        k3 = K.sstep(s["neck"] - .025, s["neck"] + .045, z)
        k4 = K.sstep(s["head_joint"] - .02, s["head_joint"] + .05, z)
        out["hips"], out["spine"] = 1 - k1, k1 * (1 - k2)
        out["chest"], out["neck"], out["head"] = k1 * k2 * (1 - k3), k1 * k2 * k3 * (1 - k4), k1 * k2 * k3 * k4
        if s["belly"] and belly:
            c, r = s["belly"]
            b = np.exp(-(((p - A(*c)) / A(*r)) ** 2).sum(-1) * .55) * K.sstep(.10, -.10, p[:, 1])
            for n in ("hips", "spine", "chest"):
                out[n] = out[n] * (1 - b)
            out["belly"] = b
        for q, g in (("L", 1), ("R", -1)):
            if arms:
                a, b, c = (P[f"{n}.{q}"] for n in ("arm", "fore", "hand"))
                w = K.sstep(-.035, .035, self._core(p) - self.f_arm(p, q)) * (p[:, 0] * g > 0)
                e = K.sstep(-.040, .040, (p - b) @ ((b - a) / np.linalg.norm(b - a)))
                h = K.sstep(-.022, .022, (p - c) @ ((c - b) / np.linalg.norm(c - b)))
                cl = K.sstep(.03, .13, p[:, 0] * g) * K.sstep(s["chest"] + .06, s["shoulder"][1] - .02, z) * (1 - k3) * .8
                for n in list(out):
                    out[n] = out[n] * (1 - w) * (1 - (cl if n in ("chest", "spine") else 0))
                out[f"clav.{q}"] = cl * (1 - w)
                out[f"arm.{q}"], out[f"fore.{q}"], out[f"hand.{q}"] = w * (1 - e), w * e * (1 - h), w * e * h
            if legs:
                w = K.sstep(s["hip"] + .055, s["hip"] - .075, z) * K.sstep(-.03, .03, p[:, 0] * g)
                e = K.sstep(s["knee"] + .055, s["knee"] - .055, z)
                f = K.sstep(s["ankle"] + .035, s["ankle"] - .012, z)
                out["hips"] = out["hips"] * (1 - K.sstep(s["hip"] + .055, s["hip"] - .075, z)) if q == "L" else out["hips"]
                out[f"thigh.{q}"], out[f"shin.{q}"], out[f"foot.{q}"] = w * (1 - e), w * e * (1 - f), w * e * f
        return {k: v for k, v in out.items() if v.max() > .001}

    def _core(self, p):
        """The trunk without shoulders, used to split arm from chest."""
        s = self.s
        sx, sz = s["shoulder"]
        d = K.s_ell(p, A(0, 0, (s["hip"] + sz) / 2), A(max(s["chest_r"][0], s["waist_r"][0]) * .95, .2, (sz - s["hip"]) * .75))
        return np.minimum(d, K.s_cap(p, A(-sx * .55, 0, sz), A(sx * .55, 0, sz), s["shoulder_r"] * .9))

    def add(self, name, fn, lo, hi, vox, m, w=None, face=None, keep=None, **kw):
        o = K.sdf_mesh(name, fn, lo, hi, self.vox(vox), m, **kw)
        if keep is not None:
            K.cut(o, keep)
        self.r.attach(o, w if isinstance(w, str) else (w or self.weights)(K.coords(o)), face)
        return o

    # ---------- body ----------
    def body(self):
        s, P = self.s, self.Pn
        covered = "shirt" in s["clothes"]
        nk = s["neck"] + .012
        if not covered:
            sx = s["shoulder"][0] + s["upper"] + s["fore"]
            o = self.add("body", lambda p: K.smin(K.smin(self.f_torso(p), self.f_arm(p, "L"), .035), self.f_arm(p, "R"), .035),
                         (-sx, -.24, s["hip"] - .12), (sx, .24, s["head_joint"] + .02), .0085, self.skin,
                         keep=lambda p: ((p[:, 2] < nk + .004) | (np.abs(p[:, 0]) > .096)) & self._before_wrist(p))
            K.set_attr(o, "blush", np.full(len(o.data.vertices), .06))
        for q, g in (("L", 1), ("R", -1)):
            wr, el = P[f"hand.{q}"], P[f"fore.{q}"]
            d = (wr - el) / np.linalg.norm(wr - el)
            lay = self.hand_layout(wr, el, g)
            tips = np.stack([v[2] for v in lay.values()] + [wr - d * .05])
            if covered:
                self.add("arm." + q, lambda p: self.f_arm(p, q), np.minimum(P[f"arm.{q}"], wr) - .09, np.maximum(P[f"arm.{q}"], wr) + .09, .0075,
                         self.skin, keep=self._before_wrist)
            o = self.add("hand." + q, lambda p: K.smin(self.f_hand(p, q), self.f_arm(p, q), .014), tips.min(0) - .035, tips.max(0) + .035, .0036,
                         self.skin, w=lambda p: self.hand_weights(p, q, g), keep=lambda p: (p - wr) @ d > -.026)
            p = K.coords(o)
            ends = np.min([K.length(p - v[2]) for v in lay.values()], 0)
            kn = np.min([K.length(p - v[1]) for v in lay.values()], 0)
            K.set_attr(o, "blush", .10 + .30 * np.exp(-(ends / .013) ** 2) + .12 * np.exp(-(kn / .012) ** 2))
            c = P[f"foot.{q}"]
            top = s["knee"] + .16 if set(s["clothes"]) & {"dhoti", "shorts"} else s["hip"] - .02
            hx = P[f"thigh.{q}"][0]
            o = self.add("leg." + q, lambda p: self.f_leg(p, q), (min(c[0], hx) - .13, -s["foot"][1] - .07, -.01),
                         (max(c[0], hx) + .13, .13, top), .0062, self.skin, keep=lambda p: p[:, 2] < top - .02)
            K.set_attr(o, "blush", .10 + .2 * K.sstep(.05, .0, K.coords(o)[:, 2]))

    def _before_wrist(self, p):
        ok = np.ones(len(p), bool)
        for q in "LR":
            wr, el = self.Pn[f"hand.{q}"], self.Pn[f"fore.{q}"]
            d = (wr - el) / np.linalg.norm(wr - el)
            ok &= ~(((p - wr) @ d > -.020) & (K.length(p - wr) < .2))
        return ok

    def hand_weights(self, p, q, g):
        wr, el = self.Pn[f"hand.{q}"], self.Pn[f"fore.{q}"]
        d = (wr - el) / np.linalg.norm(wr - el)
        L = self.hand_layout(wr, el, g)
        k = self.s["hand"]
        h = K.sstep(-.022, .022, (p - wr) @ d)
        out = {f"fore.{q}": 1 - h, f"hand.{q}": h.copy()}
        dist = np.stack([np.minimum(K.s_cap(p, L[f][0], L[f][1], .011 * k), K.s_cap(p, L[f][1], L[f][2], .011 * k)) for f in FINGERS], 1)
        near = np.exp(-np.maximum(dist, 0) / (.0022 * k))
        near /= np.maximum(near.sum(1, keepdims=True), 1e-9)
        for i, f in enumerate(FINGERS):
            o, m, t = L[f]
            u = (m - o) / np.linalg.norm(m - o)
            a = K.sstep(-.009 * k, .007 * k, (p - o) @ u) * near[:, i]
            if f != "thumb":
                a = a * K.sstep(.060 * k, .078 * k, (p - wr) @ d)
            b = K.sstep(-.006 * k, .006 * k, (p - m) @ u)
            out[f"{f}1.{q}"], out[f"{f}2.{q}"] = a * (1 - b), a * b
            out[f"hand.{q}"] = out[f"hand.{q}"] * (1 - a)
        return out

    # ---------- head ----------
    def f_head(self, p, parts="all"):
        """Everything in units of S, eye line at z = 0."""
        h, u = self.s["head"], (p - self.C) / self.S
        d = K.s_ell(u, (0, .16, .40), (1.0, h["back"], h["crown"]))
        d = K.smin(d, K.s_ell(u, (0, -.08, h["jaw_z"]), (h["jaw"], .80, .74)), .30)
        d = K.smin(d, K.s_ell(u, (0, -.62, -1.10), (h["chin"] * 1.15, h["chin"], h["chin"] * .85)), .28)
        m = np.stack([np.abs(u[:, 0]), u[:, 1], u[:, 2]], 1)
        d = K.smin(d, K.s_ell(m, (h["cheek_out"], -.50, -.40), (h["cheeks"], h["cheeks"], h["cheeks"] * .9)), .25)
        if h["double"]:
            d = K.smin(d, K.s_ell(u, (0, -.26, h["jaw_z"] - .72), (h["double"], h["double"] * .92, .42)), .22)
        d = K.smin(d, K.s_cap(m, (.10, -.88, .34), (.62, -.66, .34), h["brow"]), .16)                       # brow ridge
        d = K.smax(d, -K.s_ell(m, (h["eye_x"], -1.10, .0), (h["eye_r"] * 1.30, .42, h["eye_r"] * 1.15)), .14)   # sockets
        if h["ear"]:
            e = K.s_ell(m, (1.02, .20, -.14), (.13, .24, .33))
            e = K.smax(e, -K.s_ell(m, (1.13, .10, -.10), (.09, .14, .22)), .05)
            e = K.smin(e, K.s_ell(m, (1.02, .10, -.42), (.09, .11, .11)), .06)
            e = K.smin(e, K.s_ell(m, (1.06, .16, -.16), (.05, .07, .09)), .05)
            d = K.smin(d, e, .07)
        if parts == "skull":
            return d * self.S
        n, L, w = h["nose"], h["nose_len"], h["nose_w"]
        y0 = -.86
        nz = K.s_cap(u, (0, y0, .16), (0, y0 - .08 - n * .6, -L), .09, n * .80)
        nz = K.smin(nz, K.s_ell(u, (0, y0 - .10 - n * .7, -L - .02), (n * 1.05, n, n * .92)), .08)
        nz = K.smin(nz, K.s_ell(m, (w * 1.1, y0 - .05, -L - .06), (n * .68, n * .80, n * .60)), .06)
        nz = K.smax(nz, -K.s_ell(m, (n * .52, y0 - .12 - n * .25, -L - n * .98), (n * .30, n * .42, n * .30)), .03)
        d = K.smin(d, nz, .13)
        if parts == "nolips":
            return d * self.S
        F = self.F
        _, my, mz = (A(*F["mouth"]) - self.C) / self.S
        w0, lp = F["w0"] / self.S, h["lip"]
        cup = .012 * np.exp(-(u[:, 0] / (w0 * .22)) ** 2)
        d = K.smin(d, K.s_ell(u, (0, my + .045, mz + .075 * lp), (w0 * 1.12, .10, .085 * lp)) + cup, .045)
        d = K.smin(d, K.s_ell(u, (0, my + .055, mz - .085 * lp), (w0 * .98, .115, .100 * lp)), .045)
        d = K.smax(d, -K.s_ell(u, (0, my - .06, mz - .27 * lp), (.18, .09, .06)), .08)
        hole = K.s_ell(u, (0, my + .05, mz), (w0, .62, F["h0"] / self.S))
        return K.smax(d, -hole, .030) * self.S

    def _measure_face(self):
        """Walk a ray from the front until it meets the skin, so parts sit on the face whatever its shape."""
        h, S, C = self.s["head"], self.S, self.C

        def front(x, z, part="nolips"):
            y = np.linspace(-2.2, .5, 1400, dtype=np.float32)
            p = np.stack([np.full_like(y, x), y, np.full_like(y, z)], 1) * S + C
            return float(p[np.argmax(self.f_head(p, part) < 0), 1])
        self.front = front
        mz = h["mouth_z"]
        self.F = dict(mouth=(0.0, front(0, mz) - .02 * S, float(C[2] + mz * S)), w0=h["mouth_w"] * S, h0=.062 * S, depth=.42 * S,
                      reach=.75, cheek=(h["cheek_out"] * S, float(C[1] - .80 * S), float(C[2] - .42 * S)), cheek_r=.42 * S,
                      brow=(h["eye_x"] * S, float(C[1] - .90 * S), float(C[2] + .42 * S)), scale=S / .10)

    def face(self):
        s, h, S, C, F = self.s, self.s["head"], self.S, self.C, self.F
        nk = s["neck"] + .012
        base = self.f_neck if s["belly"] else self.f_torso
        R = 1.45 * S
        o = K.sdf_mesh("face", lambda p: K.smin(self.f_head(p), base(p), .30 * S), (-R, C[1] - 1.6 * S, nk - .02),
                       (R, C[1] + 1.5 * S, C[2] + 1.6 * S), self.vox(.036 * S), self.skin)
        K.cut(o, lambda p: (p[:, 2] > nk - .004) & ((np.abs(p[:, 0]) < .100) | (p[:, 2] > nk + .06)))
        p = K.coords(o)
        u = (p - C) / S
        m = np.stack([np.abs(u[:, 0]), u[:, 1], u[:, 2]], 1)

        def gm(c, r):
            return np.exp(-(((m - A(*c)) / A(*r)) ** 2).sum(-1))
        K.set_attr(o, "blush", np.clip(.06 + .24 * gm((.55, -.85, -.42), (.34, .5, .28)) + .26 * gm((0, -1.15, -h["nose_len"]), (.2, .3, .2))
                                       + .25 * gm((1.08, .15, -.12), (.18, .3, .36)) + .10 * gm((h["eye_x"], -.95, 0), (.38, .4, .30)), 0, 1))
        my, mz = (A(*F["mouth"]) - C)[1:] / S
        st = K.sstep(-.35, -.62, u[:, 2] - .25 * m[:, 0]) * K.sstep(.35, -.25, u[:, 1]) * K.sstep(-2.0, -1.5, u[:, 2])
        K.set_attr(o, "stubble", st * s["stubble"])
        lp = np.sqrt((u[:, 0] / (h["mouth_w"] * 1.10)) ** 2 + ((u[:, 2] - mz) / (.150 * h["lip"])) ** 2)
        K.set_attr(o, "lips", K.sstep(1.12, .80, lp) * (u[:, 1] < my + .25) * .62)
        FC.mouth_inside(o, F, 1)
        w = self.weights(p, arms=False, legs=False, belly=False)
        k = K.sstep(-1.75, -1.05, u[:, 2] + .55 * np.clip(-u[:, 1], -.4, 1.0))
        for n in list(w):
            w[n] = w[n] * (1 - k)
        w["head"] = w.get("head", 0) + k
        self.r.attach(o, w, (F, "skin"))
        FC.mouth_bits(self.r, F)
        lash = K.mat("lash", "#120C0B", .5)
        for q, sg in (("L", 1), ("R", -1)):
            c = (sg * self.eye[0], self.eye[1], self.eye[2])
            r = h["eye_r"] * S
            FC.eyeball(self.r, q, c, r, s["iris"])
            FC.lid(self.r, q, c, r, True, h["lids"][0], self.skin, lash)
            FC.lid(self.r, q, c, r, False, h["lids"][1], self.skin)
            self.brow(q, sg)

    def brow(self, q, sg):
        h, S, C, s = self.s["head"], self.S, self.C, self.s
        ex, th = h["eye_x"], s["brow_thick"]
        if not th:
            return
        ts = np.linspace(0, 1, 13)
        line = []
        for t in ts:
            x = ex - .27 + .62 * t
            z = h["eye_r"] + .15 + .12 * math.sin(math.pi * min(1, t * .85 + .12)) - .10 * t * t
            line.append(A(sg * x * S, self.front(x, z, "skull") - .008 * S, C[2] + z * S))

        def prof(t):
            return th * S * (math.sin(math.pi * min(1, .18 + t * .80)) ** .7)
        o = K.mesh("brow." + q, *self._tuft(line, prof, int(130 * s["detail"]), .20 * S, .0085 * S, sg, .55), self.hairm)
        self.r.attach(o, "brow." + q)

    def _tuft(self, line, prof, count, length, rad, sg, flat):
        """A solid core with strands combed over it, along a line that follows the face."""
        n = len(line) - 1

        def base(t):
            i = min(n - 1, int(t * n))
            f = t * n - i
            al = line[i + 1] - line[i]
            return line[i] * (1 - f) + line[i + 1] * f, A(sg * t * .45, -1, .1), al / np.linalg.norm(al)
        core = K.tube_data(line, [prof(i / n) * .88 + 1e-4 for i in range(n + 1)], 12, flat, (0, -1, 0))
        return K.merge_data([core, FC.hairs(self.rng, base, count, lambda t: prof(t) * .9, lambda t: length * (1 - .35 * t), rad, lambda t: 1.0, bend=.25)])

    def moustache(self, kind):
        h, S, C, F = self.s["head"], self.S, self.C, self.F
        big = kind == "thick"
        W = h["mouth_w"] * (1.42 if big else 1.12)
        th = h.get("moustache", .115) if big else .042
        parts = []
        for sg in (1, -1):
            line = []
            for t in np.linspace(0, 1, 15):
                z = h["mouth_z"] + (.215 if big else .175) - (.10 if big else .05) * t ** 1.8 + (.3 * max(0, t - .8) if big else 0)
                line.append(A(sg * W * (t + .015) * S, self.front(W * t, z) - .03 * S, C[2] + z * S))

            def prof(t):
                return th * S * (1 - .10 * t) * (max(0, 1 - t ** 3.2)) ** .7
            parts.append(self._tuft(line, prof, int((420 if big else 150) * self.s["detail"]), (.30 if big else .16) * S, .0095 * S, sg, .62))
        o = K.mesh("moustache", *K.merge_data(parts), self.hairm)
        self.r.attach(o, "head", (F, "moustache"))


def skin_material(name, color, layers, **kw):
    """Skin with painted layers on top (vertex attributes): blood under the skin, beard shadow, lips."""
    import bpy
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = K.mat(name, color, .50, **{**dict(var=.05, scale=9, bump=.06, bscale=170, sss=.10, spec=.35), **kw})
    nt = m.node_tree
    b = nt.nodes["Principled BSDF"]
    src = b.inputs["Base Color"].links[0].from_socket
    for attr, col in layers:
        a = nt.nodes.new("ShaderNodeAttribute")
        a.attribute_name = attr
        mx = nt.nodes.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        fac = a.outputs["Fac"]
        if attr == "stubble":
            no = nt.nodes.new("ShaderNodeTexNoise")
            no.inputs["Scale"].default_value = 900
            tc = nt.nodes.new("ShaderNodeTexCoord")
            nt.links.new(tc.outputs["Object"], no.inputs["Vector"])
            mr = nt.nodes.new("ShaderNodeMapRange")
            mr.inputs["From Min"].default_value, mr.inputs["From Max"].default_value = .42, .6
            mr.inputs["To Min"].default_value = .35
            nt.links.new(no.outputs[0], mr.inputs["Value"])
            mu = nt.nodes.new("ShaderNodeMath")
            mu.operation = "MULTIPLY"
            nt.links.new(fac, mu.inputs[0])
            nt.links.new(mr.outputs[0], mu.inputs[1])
            fac = mu.outputs[0]
        nt.links.new(fac, mx.inputs[0])
        nt.links.new(src, mx.inputs[6])
        mx.inputs[7].default_value = (*K.srgb(col), 1)
        src = mx.outputs[2]
    nt.links.new(src, b.inputs["Base Color"])
    return m


from .wardrobe import HAIR, CLOTHES  # noqa: E402  (they need the helpers above)
