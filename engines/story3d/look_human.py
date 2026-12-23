"""blender -b -P look_human.py -- <who> <out prefix> <views, comma separated> [emotion] [mouth]"""
import os
import sys
import time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio as ST  # noqa: E402
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from kit import lib as K, cast  # noqa: E402
from kit.rig import Actor  # noqa: E402

a = sys.argv[sys.argv.index("--") + 1:]
who, out, views = a[0], a[1], a[2].split(",")
mood = a[3] if len(a) > 3 else "neutral"
gest = a[4] if len(a) > 4 else ""
K.reset()
s = ST.setup()
ST.floor()
t0 = time.time()
H = cast.build(who)
print("BUILD", round(time.time() - t0, 1), "TRIS", K.triangles())
E, SC = H.s["eye_z"], H.S / .098
ST.three_point(E + .15)
acts = [dict(do="feel", name=mood, t=-5), dict(do="look", at=dict(yaw=0, pitch=0), t=-5)]
if gest:
    acts.append(dict(do="gesture", name=gest, t=-3, seconds=9))
A = Actor(H.r, H.style, actions=acts, cues=[])
for v in views:
    v, _, tt = v.partition("@")
    H.r.apply(*A.pose(float(tt or 1.0)))
    ang = {"face": 0, "face34": 32, "faceside": 90, "front": 0, "q": 38, "side": 90, "back": 180, "hand": 0}[v]
    if v.startswith("face"):
        look, d, lens = Vector((0, -.03, E - .02 * SC)), 1.35 * SC, 85
    elif v == "hand":
        look, d, lens = Vector((-.3, -.05, H.s["hip"] + .02)), 1.2, 85
    else:
        look, d, lens = Vector((0, 0, E * .53)), 4.2 * E / 1.56, 70
    r = Vector((-1 * __import__("math").sin(__import__("math").radians(ang)), -__import__("math").cos(__import__("math").radians(ang)), .06)) * d
    ST.camera(look + r, look, lens)
    s.render.filepath = f"{out}_{v}{tt}.png"
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print("RENDER", v, round(time.time() - t0, 1))
