"""Models the microwave and renders the layers the app stacks on the desktop.

blender -b -P render_microwave.py -- <out_dir> [test]

Layers: body with the lamp off, body with the lamp on, and the door at a run of
angles. layout.json holds the camera matrix, so the app can place things in the
oven in real 3D and knows where every button landed on screen.
"""
import bpy, sys, os, json, math
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

args = sys.argv[sys.argv.index("--") + 1:]
OUT = args[0]
TEST = "test" in args
os.makedirs(OUT, exist_ok=True)
RES = (1280, 960)
DOOR_FRAMES = 15
OPEN_ANGLE = 104

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.4, metal=0.0, coat=0.0, emit=None, strength=0.0):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    b.inputs["Metallic"].default_value = metal
    b.inputs["Coat Weight"].default_value = coat
    if emit:
        b.inputs["Emission Color"].default_value = (*emit, 1)
        b.inputs["Emission Strength"].default_value = strength
    return m


CREAM = mat("cream", (0.80, 0.70, 0.53), 0.32, coat=0.35)
DARK = mat("panel", (0.022, 0.022, 0.026), 0.3, coat=0.4)
DOORBLK = mat("door", (0.016, 0.016, 0.019), 0.16, coat=0.7)
CHROME = mat("chrome", (0.78, 0.78, 0.8), 0.14, metal=1.0)
LINER = mat("liner", (0.74, 0.72, 0.68), 0.42)
KEY = mat("key", (0.13, 0.13, 0.145), 0.45)
KEY_GO = mat("key_go", (0.055, 0.34, 0.12), 0.42)
KEY_STOP = mat("key_stop", (0.52, 0.05, 0.035), 0.42)
KEY_MODE = mat("key_mode", (0.62, 0.30, 0.045), 0.42)
KEY_OPEN = mat("key_open", (0.66, 0.63, 0.57), 0.36, coat=0.2)
INK = mat("ink", (0.9, 0.9, 0.88), 0.6)
INK_DK = mat("ink_dark", (0.05, 0.05, 0.05), 0.6)
RED = mat("badge", (0.62, 0.055, 0.03), 0.35)
RUBBER = mat("rubber", (0.02, 0.02, 0.02), 0.8)
SCREEN = mat("screen", (0.004, 0.009, 0.007), 0.12, coat=0.6)
PLATE = mat("plate", (0.72, 0.80, 0.80), 0.08, coat=1.0)
LAMP = mat("lamp", (0.9, 0.8, 0.6), 0.5, emit=(1.0, 0.76, 0.42), strength=0.0)


def mesh_glass():
    """Dark door glass with the punched dots you squint through."""
    m = bpy.data.materials.new("doorglass")
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader")
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    tr.inputs[0].default_value = (0.92, 0.92, 0.9, 1)
    pr = nt.nodes.new("ShaderNodeBsdfPrincipled")
    pr.inputs["Base Color"].default_value = (0.012, 0.012, 0.014, 1)
    pr.inputs["Roughness"].default_value = 0.09
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])

    def math_node(op, a, b=None):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        for i, v in enumerate((a, b)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    pitch = 0.05
    sq = []
    for ax in ("X", "Z"):
        cell = math_node("PINGPONG", math_node("DIVIDE", sep.outputs[ax], pitch), 0.5)
        sq.append(math_node("POWER", math_node("SUBTRACT", cell, 0.5), 2.0))
    d = math_node("SQRT", math_node("ADD", *sq))
    hole = math_node("LESS_THAN", d, 0.36)
    # dark share: 0.10 in a hole, 0.52 between holes
    fac = math_node("SUBTRACT", 0.52, math_node("MULTIPLY", hole, 0.42))
    nt.links.new(fac, mix.inputs[0])
    nt.links.new(tr.outputs[0], mix.inputs[1])
    nt.links.new(pr.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    return m


GLASS = mesh_glass()


# ---------------------------------------------------------------- helpers
def box(name, x0, x1, y0, y1, z0, z1, m, bevel=0.0, seg=4):
    bpy.ops.mesh.primitive_cube_add(size=1)
    o = bpy.context.object
    o.name = name
    o.scale = (x1 - x0, y1 - y0, z1 - z0)
    o.location = ((x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    o.data.materials.append(m)
    if bevel:
        b = o.modifiers.new("b", "BEVEL")
        b.width, b.segments = bevel, seg
        for p in o.data.polygons:
            p.use_smooth = True
        w = o.modifiers.new("w", "WEIGHTED_NORMAL")
        w.keep_sharp = False
    return o


def cut(o, x0, x1, y0, y1, z0, z1, bevel=0.0):
    c = box("cut", x0, x1, y0, y1, z0, z1, o.data.materials[0], bevel)
    mod = o.modifiers.new("cut", "BOOLEAN")
    mod.object, mod.operation, mod.solver = c, "DIFFERENCE", "EXACT"
    c.hide_render = True
    c.hide_viewport = False
    c.display_type = "WIRE"
    # keep weighted normals last
    for md in o.modifiers:
        if md.type == "WEIGHTED_NORMAL":
            bpy.context.view_layer.objects.active = o
            bpy.ops.object.modifier_move_to_index(modifier=md.name, index=len(o.modifiers) - 1)
    return c


FONT = bpy.data.fonts.load(r"C:\Windows\Fonts\arialbd.ttf")


def text(s, x, y, z, size, m, spacing=1.0):
    bpy.ops.object.text_add(location=(x, y, z), rotation=(math.pi / 2, 0, 0))
    o = bpy.context.object
    o.data.body, o.data.size, o.data.font = s, size, FONT
    o.data.align_x, o.data.align_y = "CENTER", "CENTER"
    o.data.extrude = 0.003
    o.data.space_character = spacing
    o.data.materials.append(m)
    return o


# ---------------------------------------------------------------- the microwave
W, H, FY, BY = 2.5, 2.95, -1.8, 1.7           # half width, height, front, back
CX0, CX1, CZ0, CZ1, CB = -2.22, 1.0, 0.38, 2.6, 1.4  # cavity
DF = FY - 0.27                                # front of door and panel
DX1 = 1.24                                    # door's free edge

body = []
shell = box("shell", -W, W, FY, BY, 0.12, H, CREAM, 0.11, 6)
cutter = cut(shell, CX0 - 0.02, CX1 + 0.02, FY - 1, CB + 0.02, CZ0 - 0.02, CZ1 + 0.02)
body.append(shell)
t = 0.012
body += [
    box("l_floor", CX0, CX1, FY + .01, CB, CZ0 - t, CZ0, LINER),
    box("l_ceil", CX0, CX1, FY + .01, CB, CZ1, CZ1 + t, LINER),
    box("l_left", CX0 - t, CX0, FY + .01, CB, CZ0, CZ1, LINER),
    box("l_right", CX1, CX1 + t, FY + .01, CB, CZ0, CZ1, LINER),
    box("l_back", CX0, CX1, CB, CB + t, CZ0, CZ1, LINER),
]
lamp = box("lamp", CX1 - .02, CX1 - .005, -0.5, 0.3, 1.95, 2.3, LAMP, 0.005)
body.append(lamp)
for i in range(5):
    body.append(box("vent", CX1 - .008, CX1 - .002, -.9 + i * .0, 0.7, .95 + i * .13, 1.0 + i * .13, DARK))
for sx in (-1, 1):
    for y in (FY + .35, BY - .35):
        bpy.ops.mesh.primitive_cylinder_add(radius=.17, depth=.14, location=(sx * 2.05, y, .07))
        f = bpy.context.object
        f.data.materials.append(RUBBER)
        body.append(f)

TX, TY = (CX0 + CX1) / 2, -0.2
bpy.ops.mesh.primitive_cylinder_add(radius=1.38, depth=.05, vertices=128, location=(TX, TY, CZ0 + .1))
plate = bpy.context.object
plate.data.materials.append(PLATE)
pb = plate.modifiers.new("b", "BEVEL")
pb.width, pb.segments = .02, 3
body.append(plate)
bpy.ops.mesh.primitive_torus_add(major_radius=1.36, minor_radius=.035, major_segments=128,
                                 location=(TX, TY, CZ0 + .13))
rim = bpy.context.object
rim.data.materials.append(PLATE)
bpy.ops.object.shade_smooth()
body.append(rim)

# control panel
body.append(box("panel", DX1 + .025, W, DF, FY, .12, H, DARK, .05))
PX0, PX1 = DX1 + .14, W - .115
KF = DF - .035
buttons = {}


def key(name, label, x0, x1, z0, z1, m, ink=INK, size=.13):
    body.append(box("k_" + name, x0, x1, KF, DF + .02, z0, z1, m, .025, 3))
    body.append(text(label, (x0 + x1) / 2, KF - .001, (z0 + z1) / 2, size, ink))
    buttons[name] = (x0, x1, z0, z1)


SZ0, SZ1 = 2.43, 2.80
body.append(box("bezel", PX0 - .03, PX1 + .03, DF - .012, DF + .01, SZ0 - .03, SZ1 + .03, CHROME, .02))
body.append(box("screen", PX0, PX1, DF - .02, DF + .01, SZ0, SZ1, SCREEN, .015))
gap = .045
pw = PX1 - PX0
half, third = (pw - gap) / 2, (pw - 2 * gap) / 3
z = 2.33
h = .245
key("recipe", "RECIPE", PX0, PX0 + half, z - h, z, KEY_MODE, size=.085)
key("surprise", "SURPRISE", PX1 - half, PX1, z - h, z, KEY_MODE, size=.085)
z -= h + gap
h = .255
for row in (("1", "2", "3"), ("4", "5", "6"), ("7", "8", "9"), ("30", "0", "metal")):
    for i, k in enumerate(row):
        x = PX0 + i * (third + gap)
        label = {"30": "+30", "metal": "MAX"}.get(k, k)
        key(k, label, x, x + third, z - h, z, KEY, size=.15 if len(label) == 1 else .105)
    z -= h + gap
h = .27
key("stop", "STOP", PX0, PX0 + half, z - h, z, KEY_STOP, size=.115)
key("start", "START", PX1 - half, PX1, z - h, z, KEY_GO, size=.115)
z -= h + gap
key("open", "OPEN", PX0, PX1, .24, z, KEY_OPEN, INK_DK, size=.13)

# door, hinged on its left edge
bpy.ops.object.empty_add(location=(-W + .02, FY - .02, 0))
hinge = bpy.context.object
door = []
slab = box("slab", -W, DX1, DF, FY - .015, .12, H, DOORBLK, .05)
GX0, GX1, GZ0, GZ1 = -2.12, .74, .62, 2.6
door_cut = cut(slab, GX0, GX1, DF - 1, FY + 1, GZ0, GZ1, .09)
door.append(slab)
door.append(box("glass", GX0 - .03, GX1 + .03, DF + .11, DF + .13, GZ0 - .03, GZ1 + .03, GLASS))
door.append(text("WARMTRON", -1.02, DF - .001, .43, .17, INK, 1.25))
door.append(text("nine hundred watts of bad ideas", -1.02, DF - .001, .27, .072, INK, 1.1))
hx = 1.0
door.append(box("handle", hx - .065, hx + .065, DF - .27, DF - .15, .5, 2.6, CHROME, .055, 6))
for hz in (.68, 2.42):
    door.append(box("post", hx - .045, hx + .045, DF - .2, DF + .02, hz - .06, hz + .06, CHROME, .02))
for o in door + [door_cut]:
    o.parent = hinge
    o.matrix_parent_inverse = hinge.matrix_world.inverted()

# ---------------------------------------------------------------- ground shadow
bpy.ops.mesh.primitive_plane_add(size=40, location=(0, 0, 0))
ground = bpy.context.object
ground.is_shadow_catcher = True


# ---------------------------------------------------------------- lights, camera
def area(loc, target, size, power, color=(1, 1, 1)):
    d = bpy.data.lights.new("a", "AREA")
    d.size, d.energy, d.color = size, power, color
    o = bpy.data.objects.new("a", d)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o


area((-5, -8, 9), (0, 0, 1.2), 4, 900, (1, .97, .93))
area((7, -7, 4), (0, 0, 1.2), 5, 260, (.86, .92, 1))
area((0, 4, 8), (0, 0, 2), 5, 330)
world = bpy.data.worlds.new("w")
sc.world = world
world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (.55, .6, .68, 1)
bg.inputs[1].default_value = .42

inside = [area((CX1 - .12, -.1, 2.1), (TX, TY, 1.0), .5, 0, (1, .74, .42)),
          area((TX, -.2, CZ1 - .05), (TX, TY, 0), 1.6, 0, (1, .80, .52))]
for o in inside:
    o.visible_camera = False

cd = bpy.data.cameras.new("cam")
cam = bpy.data.objects.new("cam", cd)
sc.collection.objects.link(cam)
sc.camera = cam
AIM = Vector((-.95, -1.0, 1.72))
cam.location = (.5, -19, 5.3)
cam.rotation_euler = (AIM - cam.location).to_track_quat("-Z", "Y").to_euler()
cd.sensor_width = 36
cd.lens = 36 / (8.5 / (AIM - cam.location).length)

r = sc.render
r.engine = "CYCLES"
r.resolution_x, r.resolution_y = RES
r.resolution_percentage = 50 if TEST else 100
r.film_transparent = True
r.use_persistent_data = True
r.image_settings.file_format = "PNG"
r.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "Standard"
cy = sc.cycles
cy.samples = 48 if TEST else 96
cy.use_denoising = True
cy.film_transparent_glass = True
cy.transparent_max_bounces = 16
try:
    pr = bpy.context.preferences.addons["cycles"].preferences
    for kind in ("OPTIX", "CUDA"):
        try:
            pr.compute_device_type = kind
            pr.get_devices()
            if any(d.type == kind for d in pr.devices):
                for d in pr.devices:
                    d.use = d.type == kind
                cy.device = "GPU"
                break
        except TypeError:
            pass
except Exception as e:
    print("GPU unavailable", e)
print("DEVICE", cy.device)


def shoot(name):
    r.filepath = os.path.join(OUT, name)
    bpy.ops.render.render(write_still=True)


def lamp_power(on):
    inside[0].data.energy = 26 if on else 0
    inside[1].data.energy = 34 if on else 0
    b = next(n for n in LAMP.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Emission Strength"].default_value = 7 if on else 0


# body layers: no door at all
for o in door:
    o.hide_render = True
for on in (False, True):
    lamp_power(on)
    shoot("body_on.png" if on else "body_off.png")

# door layers: body lights and shades the door but isn't drawn
lamp_power(False)
for o in door:
    o.hide_render = False
for o in body:
    o.visible_camera = False
ground.hide_render = True
frames = [0, DOOR_FRAMES - 1] if TEST else [] if "body" in args else range(DOOR_FRAMES)
for i in frames:
    hinge.rotation_euler = (0, 0, -math.radians(OPEN_ANGLE * i / (DOOR_FRAMES - 1)))
    shoot(f"door_{i:02d}.png")

# ---------------------------------------------------------------- layout
bpy.context.view_layer.update()


def px(p):
    v = world_to_camera_view(sc, cam, Vector(p))
    return [v.x * RES[0], (1 - v.y) * RES[1]]


def quad(x0, x1, z0, z1, y):
    return [px((x0, y, z1)), px((x1, y, z1)), px((x1, y, z0)), px((x0, y, z0))]


dg = bpy.context.evaluated_depsgraph_get()
P = cam.calc_matrix_camera(dg, x=RES[0], y=RES[1]) @ cam.matrix_world.inverted()
# the soft floor shadow must die out before the edge of the picture
import numpy as np
for name in ("body_off.png", "body_on.png"):
    path = os.path.join(OUT, name)
    im = bpy.data.images.load(path)
    im.alpha_mode = "CHANNEL_PACKED"
    w, h_ = im.size
    a = np.array(im.pixels[:], dtype=np.float32).reshape(h_, w, 4)
    xs, ys = np.arange(w) / w, np.arange(h_) / h_
    fade = np.clip(np.minimum(xs, 1 - xs) / .07, 0, 1)[None] * np.clip(np.minimum(ys, 1 - ys) / .1, 0, 1)[:, None]
    fade = fade * fade * (3 - 2 * fade)
    soft = a[..., 3] < .9
    a[..., 3] = np.where(soft, np.clip(a[..., 3] * fade - .02, 0, 1), a[..., 3])
    im.pixels[:] = a.ravel()
    im.filepath_raw, im.file_format = path, "PNG"
    im.save()

json.dump({
    "size": RES, "door_frames": DOOR_FRAMES,
    "matrix": [list(row) for row in P],
    "buttons": {k: quad(*v, KF) for k, v in buttons.items()},
    "screen": quad(PX0, PX1, SZ0, SZ1, DF - .02),
    "cavity": quad(CX0, CX1, CZ0, CZ1, FY),
    "door": quad(-W, DX1, .12, H, DF),
    "panel": quad(DX1, W, .12, H, DF),
    "table": [TX, TY, CZ0 + .13], "table_radius": 1.36,
    "cavity_box": [CX0, CX1, FY, CB, CZ0, CZ1],
}, open(os.path.join(OUT, "layout.json"), "w"), indent=1)
print("DONE")
