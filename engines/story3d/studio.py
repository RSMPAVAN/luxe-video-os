"""Plain studio for looking at one character: blender -b -P studio.py -- <character> <out.png> [view ...]"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path[:0] = [ROOT, HERE]
import bpy  # noqa: E402
from mathutils import Vector  # noqa: E402
from kit import lib as K  # noqa: E402


VIEW = "Khronos PBR Neutral"


def setup(res=(700, 900), bg="#CFCFD2", samples=24, look="None"):
    s = bpy.context.scene
    s.render.engine = "BLENDER_EEVEE"
    s.render.resolution_x, s.render.resolution_y = res
    e = s.eevee
    e.taa_render_samples = samples
    e.use_raytracing = True
    e.use_fast_gi = True
    e.fast_gi_method = "GLOBAL_ILLUMINATION"
    e.shadow_ray_count = 2
    s.view_settings.view_transform = VIEW
    s.view_settings.look = look
    w = bpy.data.worlds.new("w")
    s.world = w
    if not w.node_tree:
        w.use_nodes = True
    w.node_tree.nodes["Background"].inputs[0].default_value = (*K.srgb(bg), 1)
    w.node_tree.nodes["Background"].inputs[1].default_value = .5
    return s


def area(name, loc, look, size, power, color=(1, 1, 1)):
    l = bpy.data.lights.new(name, "AREA")
    l.size, l.energy, l.color = size, power, color
    o = K.link(bpy.data.objects.new(name, l))
    o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


def camera(loc, look, lens=85, fstop=None, focus=None):
    c = bpy.data.cameras.get("cam") or bpy.data.cameras.new("cam")
    o = bpy.data.objects.get("cam") or K.link(bpy.data.objects.new("cam", c))
    c.lens, c.sensor_fit, c.sensor_height = lens, "VERTICAL", 36
    o.location = loc
    o.rotation_euler = (Vector(look) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    c.dof.use_dof = bool(fstop)
    if fstop:
        c.dof.aperture_fstop, c.dof.focus_distance = fstop, focus or (Vector(look) - Vector(loc)).length
    bpy.context.scene.camera = o
    return o


def floor(color="#CFCFD2"):
    K.mesh("floor", [(-8, -8, 0), (8, -8, 0), (8, 8, 0), (-8, 8, 0)], [(0, 1, 2, 3)], K.mat("floor", color, .9, haze=False))


def three_point(h=1.7, k=1.0):
    t = (0, 0, h * .7)
    area("key", (-2.2, -2.6, h + 1.3), t, 1.4, 120 * k, (1, .93, .84))
    area("fill", (2.8, -2.2, h), t, 2.4, 30 * k, (.86, .93, 1))
    area("rim", (1.4, 2.6, h + 1.2), t, 1.0, 130 * k, (1, .95, .88))
