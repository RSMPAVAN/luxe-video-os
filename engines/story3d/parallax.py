"""Camera move over a layered still. blender -b -P parallax.py -- <layers dir> <out frames dir> <seconds> <move> [first last]
Moves: pull_back, push_in, slide. The character breathes. Frames that exist are kept."""
import math
import os
import sys

import bpy
import numpy as np
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
src, out, secs, move = a[0], a[1], float(a[2]), a[3]
FPS = 30
N = round(secs * FPS)
first, last = (int(a[4]), int(a[5])) if len(a) > 5 else (0, N - 1)
os.makedirs(out, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)
S = bpy.context.scene
S.render.engine = "BLENDER_EEVEE"
S.eevee.taa_render_samples = 12
S.render.resolution_x, S.render.resolution_y, S.render.fps = 1080, 1920, FPS
S.view_settings.view_transform = "Standard"
S.render.image_settings.file_format = "PNG"
S.render.image_settings.compression = 20
FOV = math.radians(38)
D = 10.0                                  # nearest things at D, farthest at D * (1 + REL)
REL = 1.5
H = 2 * D * math.tan(FOV / 2)


def pixels(path, data=False):
    im = bpy.data.images.load(path)
    if data:
        im.colorspace_settings.name = "Non-Color"
    w, h = im.size
    p = np.empty(w * h * 4, dtype=np.float32)
    im.pixels.foreach_get(p)
    return im, p.reshape(h, w, 4)


def layer(name, color, depth, nx, behind=None, alpha=False):
    """Every point sits on its own ray from the camera, so the first frame is exactly the still."""
    im, px = pixels(color)
    _, dz = pixels(depth, True)
    h, w = dz.shape[:2]
    ny = round(nx * h / w)
    u, v = np.meshgrid(np.linspace(0, 1, nx), np.linspace(0, 1, ny))
    d = dz[np.clip((v * (h - 1)).astype(int), 0, h - 1), np.clip((u * (w - 1)).astype(int), 0, w - 1), 0]
    z = D * (1 + REL * (1 - d) ** 1.35)
    if behind is not None:                 # never behind the ground or the wall: paws and tail would be cut off
        z = np.minimum(z, behind - .12)
    asp = w / h
    over = 1.0
    x, y = (u - .5) * H * asp / D * z * over, (v - .5) * H / D * z * over
    co = np.stack([x, y, -z], -1).reshape(-1, 3).astype(np.float32)
    i = (np.arange(ny - 1)[:, None] * nx + np.arange(nx - 1)[None]).ravel()
    q = np.stack([i, i + 1, i + nx + 1, i + nx], 1)
    if alpha:
        al = px[np.clip((v * (h - 1)).astype(int), 0, h - 1), np.clip((u * (w - 1)).astype(int), 0, w - 1), 3].ravel()
        near = al.copy()
        q = q[(near[q] > .004).any(1)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(co.tolist(), [], q.tolist())
    uv = me.uv_layers.new(name="UVMap")
    li = np.empty(len(me.loops), dtype=np.int32)
    me.loops.foreach_get("vertex_index", li)
    uv.data.foreach_set("uv", np.stack([u.ravel(), v.ravel()], 1)[li].astype(np.float32).ravel())
    o = bpy.data.objects.new(name, me)
    S.collection.objects.link(o)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    t, e, tr, mx, ou = (nt.nodes.new(k) for k in ("ShaderNodeTexImage", "ShaderNodeEmission", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader", "ShaderNodeOutputMaterial"))
    t.image, t.interpolation, t.extension = im, "Cubic", "EXTEND"
    im.alpha_mode = "CHANNEL_PACKED"
    nt.links.new(t.outputs[0], e.inputs[0])
    if alpha:
        nt.links.new(t.outputs[1], mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(e.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], ou.inputs[0])
        m.surface_render_method = "BLENDED"
    else:
        nt.links.new(e.outputs[0], ou.inputs[0])
    me.materials.append(m)
    return o, co, u.ravel(), v.ravel(), z


back = layer("back", src + "/back.png", src + "/back_depth.png", 288)
front, co, U, V, _ = layer("front", src + "/front.png", src + "/front_depth.png", 288, behind=back[4], alpha=True)
_, px = pixels(src + "/front.png")
ys, xs = np.nonzero(px[..., 3] > .5)
hh, ww = px.shape[:2]
x0, x1, y0, y1 = xs.min() / ww, xs.max() / ww, ys.min() / hh, ys.max() / hh
cx = (x0 + x1) / 2
focus = float(np.median(-co[:, 2][(U > x0) & (U < x1) & (V > y0) & (V < y1)]))
cam = bpy.data.cameras.new("c")
cam.sensor_fit, cam.angle, cam.clip_end = "VERTICAL", FOV, 200
C = bpy.data.objects.new("c", cam)
S.collection.objects.link(C)
S.camera = C


def ease(t):
    return t * t * (3 - 2 * t)


# start inside the picture, so no edge ever shows
PATH = {"pull_back": (Vector((.10, -.10, -1.9)), Vector((-.10, .05, -.45))), "push_in": (Vector((0, 0, -.45)), Vector((.08, .05, -2.0))),
        "slide": (Vector((-.42, 0, -1.15)), Vector((.42, .04, -1.25)))}[move]
yy = np.clip((V - y0) / (y1 - y0), 0, 1)
for f in range(first, last + 1):
    p = f"{out}/{f:04d}.png"
    if os.path.exists(p):
        continue
    t = f / FPS
    k = ease(f / (N - 1))
    C.location = PATH[0].lerp(PATH[1], k)
    look = Vector((0, 0, -focus)) * 1.0
    d = look - C.location
    C.rotation_euler = (math.atan2(d.y * .55, -d.z), -math.atan2(d.x * .55, -d.z), 0)      # turns a little to the character, never rolls
    br = math.sin(t * 2 * math.pi / 3.4)
    c = co.copy()                          # breathing: the chest rises, the feet stay on the ground
    w = np.exp(-((yy - .55) / .22) ** 2)
    c[:, 0] += (U - cx) * w * .055 * (1 + br) * .5 * H * .56
    c[:, 1] += yy ** 2 * .012 * br * H * .5 * (y1 - y0)
    front.data.vertices.foreach_set("co", c.ravel())
    front.data.update()
    S.render.filepath = p[:-4] + ".part.png"
    bpy.ops.render.render(write_still=True)
    os.replace(p[:-4] + ".part.png", p)
