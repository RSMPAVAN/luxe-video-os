"""Skeleton, walk, gestures, blinks and mouth for every kit character.

All rest bones are axis aligned, so a pose rotation is written directly in character axes:
+X is the character's left, -Y is forward, +Z is up. A pose is a plain dict, worked out from time alone,
so any frame can be rendered by itself and always looks the same.
"""
import math
import random
import bpy
import numpy as np
from mathutils import Vector, Quaternion, Matrix

X, Y, Z = Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1))


def rot(axis, deg):
    return Quaternion(axis, math.radians(deg))


def eul(x=0, y=0, z=0):
    return rot(Z, z) @ rot(Y, y) @ rot(X, x)


def clamp01(x):
    return min(1.0, max(0.0, x))


def smooth(x):
    x = clamp01(x)
    return x * x * (3 - 2 * x)


def lerp(a, b, t):
    return a + (b - a) * t


# ---------- faces ----------
# Rhubarb letters. w: half width, up / lo: how far the lips part, jaw: chin drop, pucker: lips forward,
# curl: lower lip under the teeth, tongue: tongue lift. Lengths are fractions of the resting half width.
MOUTHS = {
    "X": dict(w=1.00, up=.00, lo=.00, jaw=.00, pucker=0, curl=0, tongue=0),
    "A": dict(w=.96, up=-.02, lo=-.02, jaw=.00, pucker=.10, curl=0, tongue=0),
    "B": dict(w=1.04, up=.12, lo=.14, jaw=.06, pucker=0, curl=0, tongue=.25),
    "C": dict(w=1.00, up=.20, lo=.48, jaw=.30, pucker=0, curl=0, tongue=.10),
    "D": dict(w=1.02, up=.26, lo=.88, jaw=.62, pucker=0, curl=0, tongue=0),
    "E": dict(w=.74, up=.22, lo=.48, jaw=.34, pucker=.35, curl=0, tongue=.05),
    "F": dict(w=.42, up=.14, lo=.20, jaw=.14, pucker=1.0, curl=0, tongue=0),
    "G": dict(w=.96, up=.13, lo=.03, jaw=.03, pucker=0, curl=1.0, tongue=0),
    "H": dict(w=.96, up=.22, lo=.55, jaw=.34, pucker=0, curl=0, tongue=1.0),
}
LETTERS = [("D", "aAఅఆఁాaఽ"), ("C", "eEiIఇఈఎఏఐిీెేై"), ("E", "oOఒఓఔొోౌ"), ("F", "uUwWqQఉఊుూవ"),
           ("A", "mMbBpPమబపభఫంm"), ("G", "fFvV"), ("H", "lLలళ"), ("B", "")]


def cues_from_words(words):
    """Rough mouth cues from words with times, used only when no Rhubarb file is given."""
    out = []
    for w in words:
        s, e = float(w["start"]), float(w["end"])
        shapes = []
        for ch in str(w.get("w") or w.get("word") or ""):
            if not (ch.isalpha() or ord(ch) > 0x900):
                continue
            v = next(k for k, letters in LETTERS if ch in letters or k == "B")
            if not shapes or shapes[-1] != v:
                shapes.append(v)
        shapes = shapes or ["C"]
        while len(shapes) > max(1, int((e - s) / .07)):
            i = next((i for i, v in enumerate(shapes) if v == "B"), len(shapes) - 1)
            shapes.pop(i)
        d = (e - s) / len(shapes)
        out += [dict(start=s + i * d, end=s + (i + 1) * d, value=v) for i, v in enumerate(shapes)]
    return out


def mouth_at(cues, t, blend=.055):
    """Weights of the mouth shapes at time t; neighbours overlap, so the mouth glides and never snaps."""
    w = {}
    total = 0
    for c in cues:
        s, e = c["start"], c["end"]
        if e < t - blend or s > t + blend:
            continue
        k = max(0.0, min(t + blend, e) - max(t - blend, s)) / (2 * blend)
        w[c["value"]] = w.get(c["value"], 0) + k
        total += k
    if total < 1:
        w["X"] = w.get("X", 0) + 1 - total
    return w


def face_warp(p, face, w=1.0, up=0.0, lo=0.0, jaw=0.0, pucker=0.0, curl=0.0, tongue=0.0, smile=0.0, skew=0.0,
              cheek=0.0, back=None):
    """Move face points (n, 3) from the modelled mouth hole to a wanted mouth. Same formula for skin,
    moustache, teeth and tongue, so they always travel together."""
    mx, my, mz = face["mouth"]
    w0, h0 = face["w0"], face["h0"]
    x, y, z = p[:, 0] - mx, p[:, 1], p[:, 2] - mz
    ang = np.arctan2(z / h0, x / w0)
    r = np.sqrt((x / w0) ** 2 + (z / h0) ** 2)
    ca, sa = np.cos(ang), np.sin(ang)
    side = np.abs(ca) ** 2.2
    W = w0 * w
    tx = W * ca
    tz = np.where(sa > 0, up, lo) * w0 * sa + (smile * w0 * .34) * side - smile * w0 * .10 + skew * w0 * .3 * ca
    dx, dz = tx - w0 * ca, tz - h0 * sa
    out_d = np.where(r > 1, (1 - 1 / np.maximum(r, 1e-6)) * np.sqrt(x * x + z * z), 0)
    reach = w0 * face.get("reach", .62)
    k = np.exp(-(out_d / reach) ** 2)
    inner = np.minimum(r, 1)
    depth = 1 - _s(my + face["depth"], my + face["depth"] * 2.2, y)
    d = np.zeros_like(p)
    d[:, 0] = dx * inner * k * depth
    d[:, 2] = dz * inner * k * depth
    if jaw:
        jk = _s(0, -w0 * 1.0, z) * np.exp(-(x / (w0 * 2.4)) ** 2) * (1 - _s(my + face["depth"], my + face["depth"] * 3.4, y))
        d[:, 2] -= jaw * w0 * .62 * jk
        d[:, 1] += jaw * w0 * .16 * jk
    front = np.exp(-(out_d / (w0 * .5)) ** 2) * depth
    if pucker:
        d[:, 1] -= pucker * w0 * .34 * front * (1 - _s(my + .01, my + face["depth"], y) * .8)
    if curl:
        low = np.exp(-((z + h0) / (w0 * .22)) ** 2) * np.exp(-(x / w0) ** 2) * depth
        d[:, 1] += curl * w0 * .16 * low
        d[:, 2] += curl * w0 * .10 * low
    lift = cheek + max(0, smile) * .5
    if lift:
        for s in (-1, 1):
            c = np.array(face["cheek"], dtype=np.float32) * np.array([s, 1, 1], dtype=np.float32)
            q = np.exp(-(((p - c) ** 2).sum(-1)) / face["cheek_r"] ** 2)
            d[:, 2] += lift * w0 * .20 * q
            d[:, 1] -= lift * w0 * .10 * q
            d[:, 0] += s * lift * w0 * .06 * q
    return d


def _s(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


MOODS = ("smile", "frown", "smirk", "cheek", "brow_up", "brow_in")


def add_face_shapes(o, face, kind="skin"):
    """Shape keys: nine mouth letters plus moods. kind: skin, moustache, lower (teeth, tongue), upper."""
    from .lib import coords
    p = coords(o)
    o.shape_key_add(name="Basis", from_mix=False)

    def put(name, d):
        k = o.shape_key_add(name=name, from_mix=False)
        k.slider_min, k.slider_max = -1.5, 1.5
        k.data.foreach_set("co", (p + d).astype(np.float32).ravel())
    rows = {f"m_{k}": dict(v) for k, v in MOUTHS.items()}
    rows.update(smile=dict(smile=1.0, w=1.14, up=face["h0"] / face["w0"], lo=face["h0"] / face["w0"]),
                frown=dict(smile=-.85, w=.94, up=face["h0"] / face["w0"], lo=face["h0"] / face["w0"]),
                smirk=dict(skew=1.0, smile=.25, up=face["h0"] / face["w0"], lo=face["h0"] / face["w0"]),
                cheek=dict(cheek=1.0, up=face["h0"] / face["w0"], lo=face["h0"] / face["w0"]))
    for name, a in rows.items():
        if kind == "upper":
            d = np.zeros_like(p)
            d[:, 1] -= a.get("pucker", 0) * face["w0"] * .10
        elif kind == "lower":
            d = np.zeros_like(p)
            j = a.get("jaw", 0) * face["w0"] * .62
            d[:, 2] -= j
            d[:, 2] += a.get("tongue", 0) * face["w0"] * .34 * o.get("tongue", 0) * _s(face["mouth"][1] + face["depth"] * .9, face["mouth"][1], p[:, 1])
        elif kind == "moustache":
            # follows the upper lip and its corners, never opens
            q = p.copy()
            q[:, 2] = np.maximum(q[:, 2], face["mouth"][2] + face["h0"] * 1.02)
            b = dict(a)
            b["lo"] = 0
            d = face_warp(q, face, **b)
            d[:, 2] = d[:, 2] * .75
        else:
            d = face_warp(p, face, **a)
        put(name, d)
    if kind == "skin" and "brow" in face:
        S = face["w0"]
        for name, sign in (("brow_up", 1), ("brow_in", 0)):
            d = np.zeros_like(p)
            for g in (-1, 1):
                c = np.array(face["brow"], dtype=np.float32) * np.array((g, 1, 1), dtype=np.float32)
                if not sign:
                    c[0] *= .45
                q = np.exp(-((p - c) ** 2 / (np.array((1.1, 1.2, .55), dtype=np.float32) * S) ** 2).sum(-1))
                if sign:
                    d[:, 2] += q * .010 * face["scale"]
                else:
                    d[:, 0] -= g * q * .004 * face["scale"]
                    d[:, 1] -= q * .005 * face["scale"]
                    d[:, 2] -= q * .005 * face["scale"]
            put(name, d)


def blink_at(t, seed=0, every=3.1):
    """0 open, 1 closed. Blinks at steady but uneven times."""
    b = 0.0
    k = int(t // every)
    for i in (k - 1, k, k + 1):
        r = random.Random(f"{seed}/{i}")
        for t0 in [i * every + r.uniform(.3, every - .5)] + ([i * every + r.uniform(.3, every - .5) + .32] if r.random() < .2 else []):
            d = t - t0
            if -.07 < d < .16:
                b = max(b, smooth(1 + d / .07) if d < 0 else smooth(1 - (d - .03) / .13))
    return b


# ---------- skeleton ----------
class Rig:
    def __init__(self, name, joints, belly=False):
        """joints: name -> (parent, (x, y, z)) in character space."""
        self.name, self.J = name, {k: (p, Vector(c)) for k, (p, c) in joints.items()}
        arm = bpy.data.armatures.new(name)
        self.ob = bpy.data.objects.new(name, arm)
        bpy.context.scene.collection.objects.link(self.ob)
        bpy.context.view_layer.objects.active = self.ob
        bpy.ops.object.mode_set(mode="EDIT")
        for n, (p, c) in self.J.items():
            b = arm.edit_bones.new(n)
            b.head, b.tail, b.roll = c, c + Vector((0, .05, 0)), 0
            if p:
                b.parent = arm.edit_bones[p]
        bpy.ops.object.mode_set(mode="OBJECT")
        for b in self.ob.pose.bones:
            b.rotation_mode = "QUATERNION"
        self.ob.hide_render = True
        self.parts, self.faces = [], []
        self.last = {}

    def attach(self, o, weights, face=None):
        """weights: a bone name, or {bone: array of weights}."""
        n = len(o.data.vertices)
        if isinstance(weights, str):
            weights = {weights: np.ones(n)}
        tot = np.maximum(sum(weights.values()), 1e-6)
        for b, w in weights.items():
            g = o.vertex_groups.new(name=b)
            w = np.round(w / tot, 3)
            for val in np.unique(w):
                if val > .001:
                    g.add(np.nonzero(w == val)[0].tolist(), float(val), "REPLACE")
        md = o.modifiers.new("rig", "ARMATURE")
        md.object = self.ob
        o.modifiers.move(len(o.modifiers) - 1, 0)
        o.parent = self.ob
        self.parts.append(o)
        if face:
            add_face_shapes(o, *face)
            self.faces.append(o)
        return o

    def P(self, n):
        return self.J[n][1]

    def fk(self, pose):
        G = {}
        for n, (p, c) in self.J.items():
            q = pose.get(n, Quaternion())
            loc = pose.get("loc:" + n, Vector())
            if p:
                gp, qp = G[p]
                G[n] = (gp + qp @ (c - self.J[p][1] + loc), qp @ q)
            else:
                G[n] = (c + loc, q)
        return G

    def limb(self, pose, a, b, c, target, pole, end_rot=None):
        """Two-bone reach. target and pole are in character space; end_rot is the wanted world turn of the end."""
        G = self.fk(pose)
        par = self.J[a][0]
        gp, qp = G[par]
        pa, pb, pc = self.P(a), self.P(b), self.P(c)
        root = gp + qp @ (pa - self.P(par))
        l1, l2 = (pb - pa).length, (pc - pb).length
        v = target - root
        d = min(max(v.length, abs(l1 - l2) * 1.05 + 1e-4), (l1 + l2) * .9985)
        v = v.normalized()
        side = pole - v * pole.dot(v)
        side = side.normalized() if side.length > 1e-5 else v.orthogonal()
        ca = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
        mid = root + v * (l1 * ca) + side * (l1 * math.sqrt(max(0, 1 - ca * ca)))
        end = root + v * d
        q1 = _aim(pb - pa, pc - pb, mid - root, end - mid)
        q2 = _aim(pc - pb, pb - pa, end - mid, mid - root)
        pose[a] = qp.inverted() @ q1
        pose[b] = q1.inverted() @ q2
        if end_rot is not None:
            pose[c] = q2.inverted() @ end_rot
        return pose

    def apply(self, pose, shapes, frame=None):
        for n in self.J:
            b = self.ob.pose.bones[n]
            q = pose.get(n, Quaternion()).copy()
            if n in self.last and self.last[n].dot(q) < 0:
                q.negate()
            self.last[n] = q
            b.rotation_quaternion = q
            b.location = pose.get("loc:" + n, Vector())
            s = pose.get("scale:" + n, 1.0)
            b.scale = (s, s, s) if isinstance(s, (int, float)) else s
            if frame is not None:
                b.keyframe_insert("rotation_quaternion", frame=frame)
                b.keyframe_insert("location", frame=frame)
                if "scale:" + n in pose:
                    b.keyframe_insert("scale", frame=frame)
        for o in self.faces:
            for k in o.data.shape_keys.key_blocks[1:]:
                k.value = shapes.get(k.name, 0)
                if frame is not None:
                    k.keyframe_insert("value", frame=frame)


def _aim(rest, rest_ref, now, now_ref):
    """Turn that takes a rest direction to a new one and keeps the bend plane, so limbs do not twist."""
    def frame(d, r):
        d = d.normalized()
        n = d.cross(r)
        if n.length < 1e-5:
            return None
        n.normalize()
        return Matrix((d, n, d.cross(n))).transposed()
    A, B = frame(rest, rest_ref), frame(now, now_ref)
    if A is None or B is None:
        return rest.rotation_difference(now)
    return (B @ A.transposed()).to_quaternion()


# ---------- walk ----------
class Walk:
    """A straight walk whose feet are planted by distance, so they never slide, even when starting or stopping."""

    def __init__(self, start, end, t0, seconds, step, ramp=.45):
        self.a, self.b, self.t0, self.T = Vector((*start, 0)), Vector((*end, 0)), t0, seconds
        self.D = (self.b - self.a).length
        self.n = max(1, round(self.D / step))
        self.L = self.D / self.n
        self.ramp = min(ramp, seconds / 2)
        d = (self.b - self.a)
        self.heading = math.degrees(math.atan2(d.x, -d.y))

    Q0 = -.8

    def q(self, t):
        """Steps taken: starts with a small first step and ends with the step that brings the feet together."""
        t = t - self.t0
        r, T = self.ramp, self.T
        total = self.n + 1.0 - self.Q0
        v = total / (T - r)
        if t <= 0:
            return self.Q0
        if t < r:
            return self.Q0 + v * t * t / (2 * r)
        if t < T - r:
            return self.Q0 + v * (t - r / 2)
        t = min(t, T)
        return self.Q0 + total - v * (T - t) ** 2 / (2 * r)

    def body(self, t):
        q, n = self.q(t), self.n
        if q < .7:
            k = .7 * max(0, (q + .8) / 1.5) ** (1.5 / .7)
        elif q < n - .5:
            k = q
        else:
            k = n - .5 + .5 * (1 - (1 - clamp01((q - n + .5) / 1.5)) ** 3)
        return self.a + (self.b - self.a) * clamp01(k / n)

    def foot(self, t, side):
        """(distance along the path, lift 0..1, pitch in degrees)."""
        off = 0.0 if side == "L" else 1.0
        L, S, q = self.L, .60, self.q(t)
        c = (q - off + 1.0) / 2 + 1e-9
        k, f = math.floor(c), c - math.floor(c)
        soft = smooth((q - self.Q0) / .35)

        def at(i):
            return min(max(L * (2 * i + off - .4), 0), self.D)
        s0, s1 = at(k), at(k + 1)
        nxt = clamp01((s1 - s0) / L)
        if f < S:
            travel = clamp01((s0 - at(k - 1)) / L)
            pitch = 20 * (1 - smooth(f / .10)) * travel - 34 * smooth((f - .42) / (S - .42)) * nxt
            return s0, 0.0, pitch * soft
        u = (f - S) / (1 - S)
        return lerp(s0, s1, smooth(u) * .6 + u * .4), math.sin(math.pi * u) ** 1.2 * nxt, lerp(-34, 20, smooth(u * 1.15)) * nxt * soft


# ---------- acting ----------
# Face numbers: brow raise, brow_tilt (+ inner end up: worry, - inner end down: anger), brow_in (pulled together),
# lid (0 open, 1 half shut, negative wide), low (lower lid up), then body: head, chest, shoulders, breath speed.
FEEL = {
    "neutral": dict(),
    "happy": dict(smile=.85, cheek=.55, low=.42, brow=.35, chest=-2, head=-2),
    "tender": dict(smile=.45, cheek=.3, low=.25, brow=.2, brow_tilt=7, lid=.12, head=3, tilt=5),
    "proud": dict(smile=.38, lid=.18, brow=.15, head=-7, chest=-6, shoulders=-.25),
    "hopeful": dict(smile=.35, brow=.6, brow_tilt=6, lid=-.12, head=-5, chest=-3, breath=1.25),
    "sad": dict(frown=.7, brow=.1, brow_tilt=15, brow_in=.4, lid=.34, head=10, chest=6, shoulders=-.5, breath=.75),
    "worried": dict(frown=.35, brow=.45, brow_tilt=13, brow_in=.8, lid=-.05, low=.15, head=3, chest=2, shoulders=.35, breath=1.5),
    "afraid": dict(frown=.45, brow=.9, brow_tilt=13, brow_in=.7, lid=-.32, head=-4, chest=-4, shoulders=.8, breath=2.2, mouth=dict(B=.6)),
    "angry": dict(frown=.55, brow=-.75, brow_tilt=-13, brow_in=1.0, lid=.24, low=.3, head=5, chest=3, shoulders=.4, breath=1.5),
    "determined": dict(frown=.1, brow=-.5, brow_tilt=-8, brow_in=.7, lid=.12, low=.28, head=2, chest=-4, shoulders=-.1, breath=1.1),
    "surprised": dict(brow=1.1, lid=-.36, head=-6, chest=-4, shoulders=.4, mouth=dict(E=.8)),
    "confused": dict(frown=.25, smirk=-.4, brow=.15, brow_l=.7, brow_r=-.45, brow_in=.35, tilt=9, lid=.05),
    "cheeky": dict(smirk=.9, smile=.35, brow_l=.8, brow_r=-.25, lid=.30, low=.35, head=2, tilt=-7, cheek=.35),
    "laughing": dict(smile=1.0, cheek=.9, low=.75, lid=.55, brow=.5, head=-11, chest=-5, breath=2.6, mouth=dict(D=.85)),
}

# Hand targets are in arm lengths from the shoulder: x outwards (minus crosses the body), y (minus is forward), z up.
GEST = {
    "point": dict(hands="R", to=(-.10, -.80, .10), pole=(.7, .2, -.8), twist=-75, flex=0, fingers=dict(index=-4, middle=72, ring=78, pinky=78, thumb=30), beat=(0, -.04, .02)),
    "finger_up": dict(hands="R", to=(-.02, -.46, .22), pole=(.7, .1, -.9), twist=-70, flex=-14, fingers=dict(index=-2, middle=80, ring=84, pinky=84, thumb=46), beat=(0, -.02, .03), beats=1.8),
    "open_palm": dict(hands="L", to=(.32, -.56, -.10), pole=(.6, .3, -1), twist=100, flex=-14, fingers=dict(all=9), beat=(0, 0, .035)),
    "shrug": dict(hands="LR", to=(.40, -.42, -.14), pole=(.5, .5, -1), twist=105, flex=-24, fingers=dict(all=8), shoulders=.9, beats=.5, beat=(0, 0, .02), tilt=7),
    "think": dict(hands="R", to=(-.40, -.40, .26), pole=(.5, -.1, -1), twist=-80, flex=30, fingers=dict(index=30, middle=66, ring=72, pinky=74, thumb=-6), beat=(0, 0, .006), head=4, tilt=5),
    "heart": dict(hands="R", to=(-.44, -.44, -.18), pole=(.8, .2, -.7), twist=-40, flex=12, fingers=dict(all=14), beat=(0, 0, .008)),
    "wipe_brow": dict(hands="R", to=(-.24, -.46, .56), pole=(1, -.1, -.3), twist=-60, flex=16, fingers=dict(all=26), beat=(.06, 0, .0), beats=.9),
    "namaste": dict(hands="LR", to=(-.415, -.52, -.03), pole=(1, .1, -.6), twist=-42, flex=-46, fingers=dict(all=2, thumb=4), beat=(0, 0, .004), head=5),
    "wave": dict(hands="R", to=(.38, -.22, .60), pole=(1, .2, -.5), twist=-70, flex=0, fingers=dict(all=4), beat=(.09, 0, 0), beats=2.0),
    "fists": dict(hands="LR", to=(.05, -.42, -.30), pole=(.9, .5, -.7), twist=0, flex=0, fingers=dict(all=86, thumb=50), shoulders=.4, beats=.8, beat=(0, 0, .01)),
    "carry": dict(hands="LR", to=(-.10, -.66, -.42), pole=(.7, .6, -.8), twist=60, flex=-20, fingers=dict(all=34), beat=(0, 0, 0), chest=-6),
    "hand_down": dict(hands="R", to=(.22, -.42, -.52), pole=(.4, 1, 0), twist=-60, flex=-62, fingers=dict(all=6), beat=(0, 0, .004)),
}


class Actor:
    """Turns a list of actions into a pose for any moment. Style numbers come from the character."""
    base = dict(step=.60, lift=.07, hip_drop=.025, bob=.020, sway=.022, arm_swing=24, elbow=20, toe=.17, heel=.05,
                foot_out=7, belly=0.0, lean=3, arm_out=9, lids=(46, 40), meet=6, curl=dict(all=22, thumb=12))

    def __init__(self, rig, style=None, at=(0, 0), facing=0, actions=(), cues=(), seed=0, world=None, name="a"):
        self.st = {**self.base, **(style or {})}
        self.r, self.at0, self.f0, self.seed, self.name = rig, tuple(at), facing, seed, name
        self.world = world if world is not None else {}
        self.world[name] = self
        self.cues = sorted(cues, key=lambda c: c["start"])
        self.acts = sorted(actions, key=lambda a: a["t"])
        self.walks, self.turns = [], []
        pos, face = self.at0, facing
        for a in self.acts:
            if a["do"] == "walk":
                w = Walk(pos, a["to"], a["t"], a["seconds"], a.get("step", self.st["step"]), a.get("ramp", .45))
                if abs(_near(face, w.heading) - face) > 1:
                    self.turns.append((a["t"] - .15, .5, face, _near(face, w.heading), False))
                face, pos = _near(face, w.heading), tuple(a["to"])
                self.walks.append(w)
            elif a["do"] == "turn":
                b = face + a["by"] if "by" in a else _near(face, a["to"])
                self.turns.append((a["t"], a.get("seconds", .7), face, b, True))
                face = b
        self.eye_h = rig.P("eye.L").z

    # -- small time helpers --
    def yaw(self, t, a=0.0, b=1.0):
        y = self.f0
        for t0, s, f0, f1, _ in self.turns:
            if t >= t0:
                y = lerp(f0, f1, smooth(((t - t0) / s - a) / (b - a)))
        return y

    def env(self, a, t, rise=.36, fall=.45):
        e = a["t"] + a.get("seconds", 1.2)
        return smooth(min((t - a["t"]) / a.get("rise", rise), (e + a.get("fall", fall) - t) / a.get("fall", fall)))

    def place(self, t):
        p = Vector((*self.at0, 0))
        for w in self.walks:
            if t >= w.t0:
                p = w.body(t)
        return p

    def head_at(self, t):
        return self.place(t) + Vector((0, 0, self.eye_h - self.seat(t)))

    def seat(self, t):
        d = 0.0
        for a in self.acts:
            if a["do"] == "sit" and t >= a["t"]:
                d = (self.r.P("thigh.L").z - a.get("height", .45) - .07) * self.env({"seconds": 1e6, **a}, t, .9, .9)
        return d

    def feel(self, t):
        """Emotion now: stays until the next one, and crosses over instead of snapping."""
        cur = dict(FEEL["neutral"])
        for a in self.acts:
            if a["do"] not in ("feel", "react") or t < a["t"]:
                continue
            k = smooth((t - a["t"]) / a.get("rise", .55 if a["do"] == "feel" else .14))
            if a["do"] == "react":
                k *= 1 - smooth((t - a["t"] - a.get("seconds", .9)) / .5)
            new = FEEL[a["name"]]
            g = a.get("amount", 1)
            out = {}
            for n in set(cur) | set(new):
                if n == "mouth":
                    m = {q: v * (1 - k) for q, v in cur.get(n, {}).items()}
                    for q, v in new.get(n, {}).items():
                        m[q] = m.get(q, 0) + v * k * g
                    out[n] = m
                else:
                    z = 1.0 if n == "breath" else 0.0
                    out[n] = lerp(cur.get(n, z), z + (new.get(n, z) - z) * g, k)
            cur = out
        return cur

    def aim(self, t, target):
        """Yaw and pitch in degrees from the character's front to a target."""
        if target in (None, "front"):
            return 0.0, 0.0
        if isinstance(target, dict):
            return target.get("yaw", 0), target.get("pitch", 0)
        if target == "camera":
            p = self.world["camera"](t)
        elif isinstance(target, str):
            p = self.world[target].head_at(t)
        else:
            p = Vector(target)
        v = rot(Z, -self.yaw(t)) @ (Vector(p) - self.head_at(t))
        return math.degrees(math.atan2(v.x, -v.y)), math.degrees(math.atan2(v.z, math.hypot(v.x, v.y)))

    def look(self, t, delay, dur):
        y = p = 0.0
        for a in self.acts:
            if a["do"] == "look" and t >= a["t"] + delay:
                k = smooth((t - a["t"] - delay) / dur)
                ty, tp = self.aim(t, a.get("at"))
                y, p = lerp(y, ty, k), lerp(p, tp, k)
        return y, p

    def pose(self, t):
        r, st = self.r, self.st
        yaw, pos, F = self.yaw(t), self.place(t), self.feel(t)
        Rz = rot(Z, yaw)
        walk = next((w for w in self.walks if w.t0 <= t <= w.t0 + w.T), None)
        q, amt = 0.0, 0.0
        if walk:
            q = walk.q(t)
            amt = smooth((q - walk.Q0) / .9) * smooth((walk.n + 1 - q) / 1.1)
        ph = math.pi * (q + .4)                # left foot passes under the body at q = 1.6 (mod 2)
        side, stride = math.cos(ph), math.sin(ph)
        br = math.sin(t * 1.7 + self.seed) if F.get("breath", 1) == 1 else math.sin(self._breath(t) + self.seed)
        deep = .7 + .5 * abs(F.get("breath", 1) - 1)
        shift = math.sin(t * .62 + self.seed * 2) * (1 - amt)
        sit = self.seat(t)
        sitk = clamp01(sit / max(.05, r.P("thigh.L").z - .52)) if sit else 0
        # the pelvis is highest when passing and lowest just after the heel lands: that is the weight
        bob = st["bob"] * math.cos(2 * ph - .35) * amt
        pose = {"root": Rz, "loc:root": pos}
        back = .16 * math.sin(math.pi * .5 * sitk) + .16 * sitk
        pose["loc:hips"] = Vector((st["sway"] * side * amt + .014 * shift, back, -st["hip_drop"] * (.3 + .7 * amt) + bob - sit))
        rise = math.sin(math.pi * sitk)
        pose["hips"] = eul(st["lean"] * amt - 6 * sitk + 26 * rise, -2.8 * side * amt - 1.4 * shift, 6 * stride * amt)
        head = [0.0, F.get("tilt", 0), 0.0]
        chest = [F.get("chest", 0), 0.0, 0.0]
        sh = {s: F.get("shoulders", 0) * .5 for s in "LR"}
        arms = {s: [] for s in "LR"}
        for a in self.acts:
            if a["do"] == "gesture" or a["do"] == "carry":
                k = self.env(a, t)
                if k <= 0:
                    continue
                g = GEST[a.get("name", "carry")]
                beat = math.sin((t - a["t"]) * 2 * math.pi * g.get("beats", 1.2)) * k
                for s in a.get("hand", g["hands"]):
                    arms[s].append((k, {**g, **a.get("change", {})}, beat))
                    sh[s] += g.get("shoulders", 0) * k + (.25 * k if g["to"][2] > .2 else 0)
                head[0] += g.get("head", 0) * k
                head[1] += g.get("tilt", 0) * k
                chest[0] += g.get("chest", 0) * k
                if len(g["hands"]) == 1:
                    chest[2] += (5 if g["hands"] == "R" else -5) * k
            elif a["do"] == "react" and a["name"] in ("surprised", "afraid"):
                chest[0] -= 7 * self.env({**a, "seconds": .25}, t, .12, .6)
                for s in "LR":
                    sh[s] += .5 * self.env({**a, "seconds": .25}, t, .12, .6)
        hy, hp = self.look(t, .06, .55)
        hy, hp = max(-75, min(75, hy)), max(-40, min(40, hp))
        chest[2] += hy * .14
        m = mouth_at(self.cues, t)
        talk = 1 - m.get("X", 0)
        nod = (math.sin(t * 6.1) * 1.3 + math.sin(t * 2.7 + 1) * 2.2) * talk
        pose["spine"] = eul(chest[0] * .4 + 8 * sitk, 1.6 * side * amt + .8 * shift, -5 * stride * amt + chest[2] * .4)
        pose["chest"] = eul(chest[0] * .6 - 1.1 * br * deep, 1.7 * side * amt + .8 * shift, -8 * stride * amt + chest[2] * .6)
        pose["scale:chest"] = 1.0
        pose["neck"] = eul(-hp * .3 + F.get("head", 0) * .4 + head[0] * .4 + .5 * br, head[1] * .4 + -.3 * side * amt, hy * .28 + 3.5 * stride * amt)
        pose["head"] = eul(-hp * .42 + F.get("head", 0) * .6 + head[0] * .6 + nod - st["lean"] * amt * .8, head[1] * .6 + math.sin(t * .9 + 2) * 1.0, hy * .36 + 3.5 * stride * amt)
        for s, g in (("L", 1), ("R", -1)):
            pose["loc:clav." + s] = Vector((0, 0, (.030 * sh[s] + .0035 * br * deep) * st.get("size", 1)))
        if st["belly"]:
            pose["loc:belly"] = Vector((.3 * st["sway"] * math.cos(ph - .8) * amt, 0, st["belly"] * (math.cos(2 * ph - 1.5) * amt + .12 * br)))
            pose["scale:belly"] = 1 + .008 * br + .010 * math.cos(2 * ph - 1.5) * amt
        if "tail" in r.J:
            pose["tail"] = eul(7 * math.cos(2 * ph - 1.1) * amt - 6 * amt + 1.5 * math.sin(t * 1.3), 7 * math.cos(ph - .9) * amt + 2 * math.sin(t * 1.1), 0)
        self._legs(pose, t, yaw, pos, walk, amt, sitk)
        curls = self._arms(pose, t, amt, stride, br, arms, sitk)
        for s, g in (("L", 1), ("R", -1)):
            self._fingers(pose, s, g, curls[s], t)
        shapes = self._face(pose, t, F, m)
        return pose, shapes

    def _breath(self, t):
        x, dt = 0.0, .1
        n = int(t / dt)
        for i in range(n):
            x += 1.7 * self.feel(i * dt).get("breath", 1) * dt
        return x + 1.7 * self.feel(t).get("breath", 1) * (t - n * dt)

    def _legs(self, pose, t, yaw, pos, walk, amt, sitk):
        r, st = self.r, self.st
        path = (walk.b - walk.a).normalized() if walk else None
        for s, sg in (("L", 1), ("R", -1)):
            ank = r.P("foot." + s)
            out = Vector((ank.x, ank.y, 0))
            lift, pitch = 0.0, 0.0
            if walk:
                d, h, pitch = walk.foot(t, s)
                fy = yaw
                p = walk.a + path * d + rot(Z, fy) @ Vector((out.x * (1 - .25 * amt), out.y, 0))
                lift = h * st["lift"]
            else:
                w = (0, .55) if s == "L" else (.45, 1)
                fy = self.yaw(t, *w)
                for t0, sec, f0, f1, own in self.turns:
                    u = ((t - t0) / sec - w[0]) / (w[1] - w[0])
                    if own and 0 < u < 1:
                        lift = math.sin(math.pi * u) * .035 * min(1, abs(f1 - f0) / 30)
                p = pos + rot(Z, fy) @ (out + Vector((sg * .03 * sitk, -.16 * sitk, 0)))
            fq = rot(Z, fy + sg * st["foot_out"])
            piv = -st["toe"] if pitch < 0 else st["heel"]
            rq = rot(X, -pitch)
            moved = rq @ Vector((0, -piv, ank.z))       # the ankle rolls over the toe or the heel
            p = p + fq @ Vector((0, piv + moved.y, 0))
            p.z = moved.z + lift
            pole = rot(Z, fy + sg * (st["foot_out"] * .7 + 10 * sitk)) @ Vector((0, -1, 0))
            r.limb(pose, "thigh." + s, "shin." + s, "foot." + s, p, pole, fq @ rq)

    def _arms(self, pose, t, amt, stride, br, arms, sitk):
        r, st = self.r, self.st
        G = r.fk(pose)
        out = {}
        for s, sg in (("L", 1), ("R", -1)):
            gc, qc = G["clav." + s]
            shp, el, wr = r.P("arm." + s), r.P("fore." + s), r.P("hand." + s)
            l1, l2 = (el - shp).length, (wr - el).length
            LA = l1 + l2
            sw = sg * stride * amt                   # the arm goes with the opposite leg
            ang = math.radians(sw * st["arm_swing"] + 3)
            bend = math.radians(st["elbow"] * (.8 + .3 * amt) + max(0, sw) * 20)
            sp = math.radians(st["arm_out"])
            d1 = Vector((sg * math.sin(sp), -math.sin(ang) * math.cos(sp), -math.cos(ang) * math.cos(sp)))
            d2 = Vector((sg * math.sin(sp * .55), -math.sin(ang + bend), -math.cos(ang + bend))).normalized()
            o = shp - r.P("clav." + s)
            tgt = o + d1 * l1 + d2 * l2 + Vector((0, 0, .003 * br))
            pole = Vector((sg * .45, 1, 0))
            if sitk:
                tgt = tgt.lerp(o + Vector((-sg * .02, -.62, -.60)) * LA, sitk)
                pole = pole.lerp(Vector((sg * .8, .6, -.2)), sitk)
            twist, flex = -8.0, 4.0
            curl = {f: st["curl"].get(f, st["curl"].get("all", 0)) for f in FINGERS}
            for k, g, beat in arms[s]:
                to = Vector(g["to"])
                to = o + Vector((sg * to.x, to.y, to.z)) * LA
                b = g.get("beat", (0, 0, .03))
                to += Vector((sg * b[0], b[1], b[2])) * LA * beat
                tgt = tgt.lerp(to, k) + Vector((sg * .5, -.8, 0)) * math.sin(math.pi * k) * LA * .16
                px, py, pz = g.get("pole", (.6, .6, -.6))
                pole = pole.lerp(Vector((sg * px, py, pz)), k)
                twist, flex = lerp(twist, g.get("twist", 0), k), lerp(flex, g.get("flex", 0), k)
                fg = g.get("fingers", {})
                for f in FINGERS:
                    if f in fg or "all" in fg:
                        curl[f] = lerp(curl[f], fg.get(f, fg.get("all", 0)), k)
            r.limb(pose, "arm." + s, "fore." + s, "hand." + s, gc + qc @ tgt, qc @ pole)
            d = (wr - el).normalized()
            pose["fore." + s] = pose["fore." + s] @ rot(d, sg * twist * .5)
            pose["hand." + s] = rot(d, sg * twist * .5) @ rot(Y, sg * flex)
            out[s] = curl
        return out

    def _fingers(self, pose, s, sg, curl, t):
        for i, f in enumerate(FINGERS):
            c = curl[f] + 2.5 * math.sin(t * 1.1 + i * .7 + self.seed)
            if f == "thumb":
                pose[f"thumb1.{s}"] = rot(Vector((.45, sg * .75, -sg * .45)).normalized(), c * .55)
                pose[f"thumb2.{s}"] = rot(Vector((.45, sg * .75, -sg * .45)).normalized(), c * .7)
            else:
                pose[f"{f}1.{s}"] = rot(Y, sg * c)
                pose[f"{f}2.{s}"] = rot(Y, sg * c * 1.05)

    def _face(self, pose, t, F, m):
        r, st = self.r, self.st
        shapes = {n: F.get(n, 0) for n in ("smile", "frown", "smirk", "cheek")}
        rest = F.get("mouth", {})
        x = m.pop("X", 0)
        for n, v in rest.items():
            m[n] = m.get(n, 0) + x * v
        m["X"] = x * (1 - sum(rest.values()))
        talk = 1 - x
        shapes["smile"] *= 1 - .35 * talk
        for n, v in m.items():
            shapes["m_" + n] = v
        shapes["brow_up"], shapes["brow_in"] = F.get("brow", 0) + .18 * talk * math.sin(t * 2.3), F.get("brow_in", 0)
        G = r.fk(pose)
        gh, qh = G["head"]
        ey, ep = self.look(t, 0, .13)
        hy, hp = self.look(t, .06, .55)
        v = rot(Z, self.yaw(t)) @ (rot(Z, ey) @ rot(X, -ep) @ Vector((0, -1, 0)))
        v = qh.inverted() @ v
        dart = random.Random(f"{self.seed}/{int(t / 1.35)}")
        yaw = math.degrees(math.atan2(v.x, -v.y)) + dart.uniform(-2, 2)
        pit = math.degrees(math.atan2(v.z, math.hypot(v.x, v.y))) + dart.uniform(-1.2, 1.2)
        yaw, pit = max(-30, min(30, yaw)), max(-22, min(22, pit))
        b = blink_at(t, self.seed)
        for a in self.acts:                       # people blink when they look away
            if a["do"] == "look" and -.05 < t - a["t"] < .2 and a.get("blink", False):
                b = max(b, math.sin(math.pi * (t - a["t"] + .05) / .25))
        up0, lo0 = st["lids"]
        for s, sg in (("L", 1), ("R", -1)):
            pose["eye." + s] = eul(-pit, 0, yaw)
            up = up0 * F.get("lid", 0) - pit * .5
            shut = up0 + st["meet"]
            pose["lid_up." + s] = rot(X, lerp(up, shut, b))
            pose["lid_lo." + s] = rot(X, -lerp(lo0 * F.get("low", 0) * .6 + pit * .25, lo0 - st["meet"], b))
            h = shapes["brow_up"] + F.get("brow_l" if s == "L" else "brow_r", 0) - .25 * b
            sz = st.get("size", 1)
            pose["loc:brow." + s] = Vector((-sg * F.get("brow_in", 0) * .006, -.003 * F.get("brow_in", 0), h * .012)) * sz
            pose["brow." + s] = rot(Y, sg * F.get("brow_tilt", 0))
        return shapes


FINGERS = ("thumb", "index", "middle", "ring", "pinky")


def _near(a, b):
    """The same heading as b, reached by the shorter turn from a."""
    return a + (b - a + 180) % 360 - 180
