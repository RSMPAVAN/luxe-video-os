"""Small modelling toolbox for the LUXE kit. Runs inside Blender (bpy). Metres, Z up, characters face -Y."""
import math
import random
import bpy
import bmesh
import numpy as np
from mathutils import Vector, Matrix

# ---------- palette: one accent (vermilion), everything else quiet ----------
PAL = dict(
    sky_top="#6FB4C6", sky_low="#FBE3C4", haze="#F3DDC2", sea="#1F8D90", sea_deep="#125E6B",
    stone="#D8BD94", stone_dark="#B5966C", stone_light="#EAD6B4", wood="#A66A38", wood_dark="#6E4022",
    wood_light="#D09A5E", cream="#F4E7CE", rope="#C9A56B", accent="#E2452A", leaf="#5E9450",
    leaf_dark="#3F7446", iron="#3B3A3C", mark_teal="#37B4AA", mark_gold="#C5AB5C",
)


def srgb(h):
    h = h.lstrip("#")
    c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [x / 12.92 if x <= .04045 else ((x + .055) / 1.055) ** 2.4 for x in c]


def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)


HAZE = dict(near=16.0, far=150.0, amount=.78, color=PAL["haze"])


def _haze(nt, shader_out):
    """Distance haze inside every material: free depth, no volume rendering."""
    N, L = nt.nodes, nt.links
    cam = N.new("ShaderNodeCameraData")
    mr = N.new("ShaderNodeMapRange")
    mr.inputs["From Min"].default_value = HAZE["near"]
    mr.inputs["From Max"].default_value = HAZE["far"]
    mr.inputs["To Max"].default_value = HAZE["amount"]
    mr.interpolation_type = "SMOOTHERSTEP"
    L.new(cam.outputs["View Distance"], mr.inputs["Value"])
    em = N.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (*srgb(HAZE["color"]), 1)
    mix = N.new("ShaderNodeMixShader")
    L.new(mr.outputs["Result"], mix.inputs[0])
    L.new(shader_out, mix.inputs[1])
    L.new(em.outputs[0], mix.inputs[2])
    return mix.outputs[0]


def mat(name, color, rough=.7, var=0.0, scale=3.0, bump=0.0, bscale=30.0, stretch=(1, 1, 1), sss=0.0,
        sss_color=None, metal=0.0, coat=0.0, sheen=0.0, spec=.5, image=None, attr=None, attr_color=None,
        random_tint=0.0, haze=True):
    """Principled material with gentle painted variation. attr: name of a vertex float mixed towards attr_color."""
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    m = bpy.data.materials.new(name)
    if not m.node_tree:
        m.use_nodes = True
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    b = N.get("Principled BSDF")
    rgb = srgb(color) if isinstance(color, str) else color
    b.inputs["Base Color"].default_value = (*rgb, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Sheen Weight"].default_value = sheen
    b.inputs["Specular IOR Level"].default_value = spec
    if sss:
        b.inputs["Subsurface Weight"].default_value = sss
        b.inputs["Subsurface Radius"].default_value = (1.0, .55, .4)
        b.inputs["Subsurface Scale"].default_value = .02
    col = None
    if image:
        t = N.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(image, check_existing=True)
        col = t.outputs["Color"]
    if var or bump:
        co = N.new("ShaderNodeTexCoord")
        mp = N.new("ShaderNodeMapping")
        mp.inputs["Scale"].default_value = stretch
        L.new(co.outputs["Object"], mp.inputs[0])
    if var:
        n = N.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = scale
        n.inputs["Detail"].default_value = 4
        L.new(mp.outputs[0], n.inputs["Vector"])
        r = N.new("ShaderNodeMapRange")
        r.inputs["From Min"].default_value, r.inputs["From Max"].default_value = .3, .7
        r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = 1 - var, 1 + var * .6
        L.new(n.outputs[0], r.inputs["Value"])
        col = _mul(nt, col, rgb, r.outputs["Result"])
    if random_tint:
        oi = N.new("ShaderNodeObjectInfo")
        r = N.new("ShaderNodeMapRange")
        r.inputs["To Min"].default_value, r.inputs["To Max"].default_value = 1 - random_tint, 1 + random_tint * .6
        L.new(oi.outputs["Random"], r.inputs["Value"])
        col = _mul(nt, col, rgb, r.outputs["Result"])
    if attr:
        a = N.new("ShaderNodeAttribute")
        a.attribute_name = attr
        mx = N.new("ShaderNodeMix")
        mx.data_type = "RGBA"
        L.new(a.outputs["Fac"], mx.inputs[0])
        if col:
            L.new(col, mx.inputs[6])
        else:
            mx.inputs[6].default_value = (*rgb, 1)
        mx.inputs[7].default_value = (*(srgb(attr_color) if isinstance(attr_color, str) else attr_color), 1)
        col = mx.outputs[2]
    if col:
        L.new(col, b.inputs["Base Color"])
    if bump:
        n = N.new("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = bscale
        n.inputs["Detail"].default_value = 5
        L.new(mp.outputs[0], n.inputs["Vector"])
        bp = N.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = .02
        L.new(n.outputs[0], bp.inputs["Height"])
        L.new(bp.outputs[0], b.inputs["Normal"])
    out = N.get("Material Output")
    if haze:
        L.new(_haze(nt, b.outputs[0]), out.inputs["Surface"])
    return m


def _mul(nt, col, rgb, fac):
    v = nt.nodes.new("ShaderNodeVectorMath")
    v.operation = "SCALE"
    if col:
        nt.links.new(col, v.inputs[0])
    else:
        v.inputs[0].default_value = rgb
    nt.links.new(fac, v.inputs["Scale"])
    return v.outputs[0]


# ---------- objects ----------
def link(obj, m=None, parent=None):
    bpy.context.scene.collection.objects.link(obj)
    if m:
        obj.data.materials.append(m)
    if parent:
        obj.parent = parent
    return obj


def empty(name, loc=(0, 0, 0), parent=None):
    o = bpy.data.objects.new(name, None)
    o.location = loc
    return link(o, None, parent)


def mesh(name, verts, faces, m=None, parent=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(map(float, v)) for v in verts], [], [tuple(map(int, f)) for f in faces])
    if smooth:
        me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.update()
    return link(bpy.data.objects.new(name, me), m, parent)


def fix_normals(o):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


def rbox(name, size, loc=(0, 0, 0), rot=(0, 0, 0), bevel=.03, seg=3, m=None, parent=None, taper=1.0, wobble=0.0, rng=None):
    """Rounded box. taper scales the top, wobble moves the corners a little so nothing looks machine made."""
    sx, sy, sz = (s / 2 for s in size)
    rng = rng or random
    v = []
    for z in (-1, 1):
        for y in (-1, 1):
            for x in (-1, 1):
                k = taper if z > 0 else 1
                j = [rng.uniform(-wobble, wobble) for _ in range(3)]
                v.append((x * sx * k + j[0], y * sy * k + j[1], z * sz + j[2]))
    f = [(0, 2, 3, 1), (4, 5, 7, 6), (0, 1, 5, 4), (2, 6, 7, 3), (0, 4, 6, 2), (1, 3, 7, 5)]
    o = mesh(name, v, f, m, parent)
    o.location, o.rotation_euler = loc, rot
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments, b.limit_method = min(bevel, min(sx, sy, sz) * .95), seg, "NONE"
        b.harden_normals = True
    return o


def lathe(name, prof, seg=32, m=None, parent=None, loc=(0, 0, 0), square=0.0, rot=(0, 0, 0)):
    """Turn a (radius, z) profile. square > 0 pushes the section towards a rounded square."""
    v, f = [], []
    for r, z in prof:
        for i in range(seg):
            a = 2 * math.pi * i / seg
            c, s = math.cos(a), math.sin(a)
            k = 1.0
            if square:
                n = 2 + square * 6
                k = (abs(c) ** n + abs(s) ** n) ** (-1 / n)
            v.append((r * c * k, r * s * k, z))
    n = len(prof)
    for j in range(n - 1):
        for i in range(seg):
            a, b = j * seg + i, j * seg + (i + 1) % seg
            f.append((a, b, b + seg, a + seg))
    f.append(tuple(range(seg - 1, -1, -1)))
    f.append(tuple((n - 1) * seg + i for i in range(seg)))
    o = mesh(name, v, f, m, parent)
    o.location, o.rotation_euler = loc, rot
    return o


def round_prof(pts, r=.02, n=3):
    """Round the corners of a lathe profile so the highlights are soft."""
    out = [pts[0]]
    for i in range(1, len(pts) - 1):
        p, a, b = (Vector((*pts[k], 0)) for k in (i, i - 1, i + 1))
        d1, d2 = (a - p), (b - p)
        q = min(r, d1.length * .45, d2.length * .45)
        s, e = p + d1.normalized() * q, p + d2.normalized() * q
        for k in range(n + 1):
            t = k / n
            c = s * (1 - t) ** 2 + p * 2 * t * (1 - t) + e * t * t
            out.append((c.x, c.y))
    out.append(pts[-1])
    return out


def tube_data(pts, rad, sides=8, flat=1.0, up=None, cap=True):
    """Swept tube; rad is one number or one per point; flat squashes the section."""
    P = [Vector(p) for p in pts]
    n = len(P)
    R = [rad] * n if isinstance(rad, (int, float)) else list(rad)
    T = [(P[min(i + 1, n - 1)] - P[max(i - 1, 0)]).normalized() for i in range(n)]
    u = Vector(up) if up else (Vector((0, 0, 1)) if abs(T[0].z) < .9 else Vector((1, 0, 0)))
    v, f = [], []
    for i in range(n):
        u = (u - T[i] * u.dot(T[i]))
        u = u.normalized() if u.length > 1e-6 else T[i].orthogonal().normalized()
        w = T[i].cross(u)
        for k in range(sides):
            a = 2 * math.pi * k / sides
            v.append(P[i] + (w * math.cos(a) + u * math.sin(a) * flat) * R[i])
    for i in range(n - 1):
        for k in range(sides):
            a, b = i * sides + k, i * sides + (k + 1) % sides
            f.append((a, b, b + sides, a + sides))
    if cap:
        f.append(tuple(range(sides - 1, -1, -1)))
        f.append(tuple((n - 1) * sides + k for k in range(sides)))
    return v, f


def tube(name, pts, rad, sides=8, m=None, parent=None, flat=1.0, up=None):
    return mesh(name, *tube_data(pts, rad, sides, flat, up), m, parent)


def merge_data(parts):
    V, F = [], []
    for v, f in parts:
        o = len(V)
        V += list(v)
        F += [tuple(i + o for i in q) for q in f]
    return V, F


def join(name, objs, parent=None):
    """Apply modifiers and transforms and join: fewer objects, faster sync, smaller scenes."""
    dg = bpy.context.evaluated_depsgraph_get()
    bm = bmesh.new()
    mats = []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = bpy.data.meshes.new_from_object(ev)
        me.transform(o.matrix_world)
        remap = []
        for x in (me.materials[:] or [None]):
            if x not in mats:
                mats.append(x)
            remap.append(mats.index(x))
        a = np.zeros(len(me.polygons), dtype=np.int32)
        me.polygons.foreach_get("material_index", a)
        me.polygons.foreach_set("material_index", np.array(remap, dtype=np.int32)[np.clip(a, 0, len(remap) - 1)])
        bm.from_mesh(me)
        bpy.data.meshes.remove(me)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    for x in mats:
        me.materials.append(x)
    for o in objs:
        bpy.data.objects.remove(o, do_unlink=True)
    return link(bpy.data.objects.new(name, me), None, parent)


# ---------- signed distance sculpting: p is an (n, 3) array, result is metres ----------
def length(a):
    return np.sqrt((a * a).sum(-1))


def s_ell(p, c, r, rot=None):
    q = p - np.array(c, dtype=np.float32)
    if rot is not None:
        q = q @ np.array(Matrix(rot).to_3x3(), dtype=np.float32) if not isinstance(rot, np.ndarray) else q @ rot
    r = np.array(r, dtype=np.float32)
    k0 = length(q / r)
    k1 = length(q / (r * r))
    return k0 * (k0 - 1) / np.maximum(k1, 1e-6)


def s_cap(p, a, b, ra, rb=None):
    """Capsule with two radii."""
    a, b = np.array(a, dtype=np.float32), np.array(b, dtype=np.float32)
    rb = ra if rb is None else rb
    ab = b - a
    h = np.clip(((p - a) @ ab) / (ab @ ab), 0, 1)
    return length(p - a - h[:, None] * ab) - (ra + (rb - ra) * h)


def s_box(p, c, half, r=.02):
    q = np.abs(p - np.array(c, dtype=np.float32)) - (np.array(half, dtype=np.float32) - r)
    return length(np.maximum(q, 0)) + np.minimum(q.max(-1), 0) - r


def smin(a, b, k):
    h = np.clip(.5 + .5 * (b - a) / k, 0, 1)
    return b + (a - b) * h - k * h * (1 - h)


def smax(a, b, k):
    return -smin(-a, -b, k)


def sdf_mesh(name, fn, lo, hi, vox, m=None, parent=None, project=2, relax=1):
    import openvdb as vdb
    lo, hi = np.array(lo, dtype=np.float32), np.array(hi, dtype=np.float32)
    n = np.ceil((hi - lo) / vox).astype(int) + 1
    ax = [lo[i] + np.arange(n[i], dtype=np.float32) * vox for i in range(3)]
    d = np.empty(n, dtype=np.float32)
    step = max(1, int(1_500_000 // (n[1] * n[2])))
    for i in range(0, n[0], step):
        g = np.stack(np.meshgrid(ax[0][i:i + step], ax[1], ax[2], indexing="ij"), -1)
        d[i:i + step] = fn(g.reshape(-1, 3)).reshape(g.shape[:3])
    grid = vdb.FloatGrid(background=float(vox * 3))
    grid.copyFromArray(np.clip(d, -3 * vox, 3 * vox))
    pts, quads = grid.convertToQuads(0.0)
    p = (pts * vox + lo).astype(np.float32)
    e = np.concatenate([quads[:, [0, 1]], quads[:, [1, 2]], quads[:, [2, 3]], quads[:, [3, 0]]])
    for _ in range(relax):
        s, c = np.zeros_like(p), np.zeros(len(p), dtype=np.float32)
        for a, b in ((0, 1), (1, 0)):
            np.add.at(s, e[:, a], p[e[:, b]])
            np.add.at(c, e[:, a], 1)
        p = p * .5 + s / np.maximum(c, 1)[:, None] * .5
        for _ in range(project):
            p = p - _grad_step(fn, p, vox * .3)
    o = mesh(name, p, quads, m, parent)
    return fix_normals(o)


def _grad_step(fn, p, h):
    f = fn(p)
    g = np.stack([(fn(p + np.eye(3, dtype=np.float32)[i] * h) - fn(p - np.eye(3, dtype=np.float32)[i] * h)) / (2 * h)
                  for i in range(3)], -1)
    g2 = np.maximum((g * g).sum(-1), .15)
    return np.clip(f / g2, -h * 2, h * 2)[:, None] * g


def coords(o):
    a = np.empty(len(o.data.vertices) * 3, dtype=np.float32)
    o.data.vertices.foreach_get("co", a)
    return a.reshape(-1, 3)


def set_attr(o, name, values):
    a = o.data.attributes.new(name, "FLOAT", "POINT")
    a.data.foreach_set("value", np.asarray(values, dtype=np.float32))


def sstep(a, b, x):
    t = np.clip((x - a) / (b - a), 0, 1)
    return t * t * (3 - 2 * t)


def ease(x):
    x = min(1.0, max(0.0, x))
    return x * x * x * (x * (x * 6 - 15) + 10)


def triangles():
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for i in dg.object_instances:
        if i.object.type == "MESH":
            me = i.object.data
            n += len(me.loop_triangles) or sum(len(p.vertices) - 2 for p in me.polygons)
    return n


def cut(o, keep):
    """Drop the vertices outside keep, so two parts meet on the same surface and the join does not show."""
    k = keep(coords(o))
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v, ok in zip(bm.verts, k) if not ok], context="VERTS")
    bm.to_mesh(o.data)
    bm.free()


def ring_data(c, axis, R, r, n=28, k=10):
    a = Vector(axis).normalized()
    u = a.orthogonal().normalized()
    w = a.cross(u)
    c = Vector(c)
    v, f = [], []
    for i in range(n):
        d = u * math.cos(2 * math.pi * i / n) + w * math.sin(2 * math.pi * i / n)
        for j in range(k):
            b = 2 * math.pi * j / k
            v.append(c + d * (R + r * math.cos(b)) + a * r * math.sin(b))
    for i in range(n):
        for j in range(k):
            f.append((i * k + j, i * k + (j + 1) % k, ((i + 1) % n) * k + (j + 1) % k, ((i + 1) % n) * k + j))
    return v, f
