"""The still life used as the victim in every demo picture. blender -b -P render_sample.py -- <out.png>"""
import bpy, sys, math, random
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
random.seed(5)


def mat(name, col, rough=.4, coat=0.0, bump=0.0, scale=60, metal=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*col, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat
    b.inputs["Metallic"].default_value = metal
    if bump:
        n, k = nt.nodes.new("ShaderNodeTexNoise"), nt.nodes.new("ShaderNodeBump")
        n.inputs["Scale"].default_value = scale
        k.inputs["Strength"].default_value = bump
        k.inputs["Distance"].default_value = .02
        nt.links.new(n.outputs[0], k.inputs["Height"])
        nt.links.new(k.outputs[0], b.inputs["Normal"])
    return m


def checks(a, b, scale):
    m = mat("checks", a, .75)
    nt = m.node_tree
    p = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    c, t = nt.nodes.new("ShaderNodeTexChecker"), nt.nodes.new("ShaderNodeTexCoord")
    c.inputs["Color1"].default_value, c.inputs["Color2"].default_value = (*a, 1), (*b, 1)
    c.inputs["Scale"].default_value = scale
    nt.links.new(t.outputs["Object"], c.inputs[0])
    nt.links.new(c.outputs[0], p.inputs["Base Color"])
    return m


def ball(loc, r, m, squash=1.0, dent=False):
    bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=64, ring_count=32, location=loc)
    o = bpy.context.object
    o.scale.z = squash
    if dent:                                       # apples dip at the top
        for v in o.data.vertices:
            q = math.hypot(v.co.x, v.co.y) / r
            if v.co.z > 0:
                v.co.z -= r * .32 * math.exp(-(q / .28) ** 2)
    o.data.materials.append(m)
    bpy.ops.object.shade_smooth()
    return o


def lathe(profile, m, loc):
    me = bpy.data.meshes.new("l")
    n = 96
    vs = [(r * math.cos(math.tau * i / n), r * math.sin(math.tau * i / n), z) for r, z in profile for i in range(n)]
    fs = [(j * n + i, j * n + (i + 1) % n, (j + 1) * n + (i + 1) % n, (j + 1) * n + i) for j in range(len(profile) - 1) for i in range(n)]
    me.from_pydata(vs, [], fs)
    o = bpy.data.objects.new("l", me)
    sc.collection.objects.link(o)
    o.location = loc
    me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = True
    return o


bpy.ops.mesh.primitive_plane_add(size=30)
bpy.context.object.data.materials.append(checks((.80, .055, .04), (.86, .80, .70), 1.25))
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 7, 0), rotation=(math.pi / 2, 0, 0))
bpy.context.object.data.materials.append(mat("wall", (.05, .27, .30), .8))

orange, apple = mat("orange", (.92, .30, .015), .38, .3, .5, 55), mat("apple", (.50, .012, .014), .2, .6)
green, lemon = mat("green", (.28, .50, .04), .25, .5), mat("lemon", (.92, .66, .03), .35, .3, .4, 45)
stem, leaf = mat("stem", (.10, .05, .02), .8), mat("leaf", (.05, .25, .03), .45)
blue, white = mat("blue", (.04, .13, .50), .18, .8), mat("white", (.86, .84, .78), .2, .8)

lathe([(.0, .06), (.7, .06), (.8, .0), (.72, .14), (1.3, .5), (1.66, 1.0), (1.72, 1.04), (1.66, 1.06), (1.24, .62), (.6, .3), (0, .28)], blue, (-.5, 0, 0))
for (x, y, z, r, m, d) in ((-1.15, -.25, 1.05, .56, orange, 0), (-.1, -.55, 1.02, .55, apple, 1), (.3, .35, 1.08, .56, orange, 0),
                           (-.75, .6, 1.1, .56, green, 1), (-.45, -.02, 1.72, .57, orange, 0), (.42, -.12, 1.62, .5, green, 1)):
    ball((x, y, z), r, m, .94, bool(d))
    if d:
        bpy.ops.mesh.primitive_cylinder_add(radius=.025, depth=.34, location=(x + .03, y, z + r * .78), rotation=(.2, .25, 0))
        bpy.context.object.data.materials.append(stem)
o = ball((-.35, -.1, 2.27), .13, leaf, .12)
o.scale = (2.2, 1, .14)
o.rotation_euler = (.2, -.35, .5)
o = ball((1.75, -1.5, .40), .40, lemon)
o.scale = (1.32, 1, 1)
o.rotation_euler = (0, 0, .5)
ball((-2.65, -1.3, .52), .54, apple, .94, True)

lathe([(0, .02), (.55, .02), (.6, .08), (.62, 1.3), (.64, 1.34), (.58, 1.34), (.56, .12), (0, .12)], white, (2.35, .3, 0))
bpy.ops.mesh.primitive_torus_add(major_radius=.36, minor_radius=.075, location=(2.98, .3, .7), rotation=(math.pi / 2, 0, 0), major_segments=64)
bpy.context.object.data.materials.append(white)
bpy.ops.object.shade_smooth()
bpy.ops.mesh.primitive_cylinder_add(radius=.565, depth=.02, location=(2.35, .3, 1.16), vertices=64)
bpy.context.object.data.materials.append(mat("coffee", (.045, .016, .006), .08))


def area(loc, size, power, col):
    d = bpy.data.lights.new("a", "AREA")
    d.size, d.energy, d.color = size, power, col
    o = bpy.data.objects.new("a", d)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, .8)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


area((-6, -4, 6), 2.2, 720, (1, .92, .80))
area((6, -6, 4), 5, 150, (.75, .87, 1))
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (.16, .18, .22, 1)
cd = bpy.data.cameras.new("c")
cam = bpy.data.objects.new("c", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cam.location = (.6, -9.5, 3.9)
cam.rotation_euler = (Vector((.05, 0, 1.0)) - cam.location).to_track_quat("-Z", "Y").to_euler()
cd.lens = 47
r = sc.render
r.engine = "CYCLES"
r.resolution_x, r.resolution_y = 1200, 900
sc.view_settings.view_transform = "Standard"
sc.cycles.samples = 96
sc.cycles.use_denoising = True
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    pr.compute_device_type = "CUDA"
    pr.get_devices()
    for d in pr.devices:
        d.use = d.type == "CUDA"
    sc.cycles.device = "GPU"
except Exception as e:
    print("using the CPU:", e)
r.filepath = OUT
bpy.ops.render.render(write_still=True)
print("DONE")
