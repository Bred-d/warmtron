"""The oven mitt that lives on top of the microwave. blender -b -P render_mitt.py -- <out.png>"""
import bpy, sys, math
from mathutils import Vector

OUT = sys.argv[sys.argv.index("--") + 1]
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene


def cloth(name, color, scale):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = .85
    b.inputs["Sheen Weight"].default_value = .4
    # diamond quilting from two crossed waves
    tc = nt.nodes.new("ShaderNodeTexCoord")
    bump = nt.nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = .55
    bump.inputs["Distance"].default_value = .08
    mul = nt.nodes.new("ShaderNodeMath")
    mul.operation = "MULTIPLY"
    for i, a in enumerate((45, -45)):
        mp = nt.nodes.new("ShaderNodeMapping")
        mp.inputs["Rotation"].default_value = (0, math.radians(a), 0)
        wv = nt.nodes.new("ShaderNodeTexWave")
        wv.inputs["Scale"].default_value = scale
        nt.links.new(tc.outputs["Object"], mp.inputs[0])
        nt.links.new(mp.outputs[0], wv.inputs[0])
        pw = nt.nodes.new("ShaderNodeMath")
        pw.operation = "POWER"
        pw.inputs[1].default_value = .35
        nt.links.new(wv.outputs["Fac"], pw.inputs[0])
        nt.links.new(pw.outputs[0], mul.inputs[i])
    nt.links.new(mul.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs[0], b.inputs["Normal"])
    return m


red = cloth("red", (.62, .045, .03), .75)
cream = cloth("cream", (.82, .74, .58), .01)

mb = bpy.data.metaballs.new("m")
mb.resolution = mb.render_resolution = .05
ob = bpy.data.objects.new("mitt", mb)
sc.collection.objects.link(ob)


def blob(x, z, r, sx=1, sy=.55, sz=1, rot=0):
    e = mb.elements.new(type="ELLIPSOID")
    e.co = (x, 0, z)
    e.radius = r
    e.size_x, e.size_y, e.size_z = sx, sy, sz
    e.rotation = Vector((0, 0, 1)).rotation_difference(Vector((math.sin(rot), 0, math.cos(rot))))


blob(0, .75, 1.15, .95, .5, .95)
blob(.03, 1.45, 1.15, .95, .5, 1.05)
blob(.05, 2.05, 1.1, .88, .48, .95)
blob(-.72, 1.2, .72, .62, .5, 1.0, math.radians(-38))
blob(-1.0, 1.55, .66, .58, .48, .95, math.radians(-30))
bpy.context.view_layer.objects.active = ob
ob.select_set(True)
bpy.ops.object.convert(target="MESH")
mitt = bpy.context.object
mitt.data.materials.clear()
mitt.data.materials.append(red)
bpy.ops.object.shade_smooth()

bpy.ops.mesh.primitive_cylinder_add(radius=.80, depth=.42, vertices=96, location=(0, 0, .12))
cuff = bpy.context.object
cuff.scale.y = .52
b = cuff.modifiers.new("b", "BEVEL")
b.width, b.segments = .12, 6
bpy.ops.object.shade_smooth()
cuff.data.materials.append(cream)
bpy.ops.mesh.primitive_torus_add(major_radius=.17, minor_radius=.035, location=(.82, 0, .05), rotation=(math.pi / 2, 0, 0))
bpy.context.object.data.materials.append(cream)
bpy.ops.object.shade_smooth()


def area(loc, size, power, col):
    d = bpy.data.lights.new("a", "AREA")
    d.size, d.energy, d.color = size, power, col
    o = bpy.data.objects.new("a", d)
    sc.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector((0, 0, 1.2)) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


area((-5, -7, 8), 3, 700, (1, .97, .93))
area((6, -6, 3), 5, 150, (.86, .92, 1))
w = bpy.data.worlds.new("w")
sc.world = w
w.use_nodes = True
next(n for n in w.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (.2, .22, .25, 1)

cd = bpy.data.cameras.new("c")
cam = bpy.data.objects.new("c", cd)
sc.collection.objects.link(cam)
sc.camera = cam
cd.type, cd.ortho_scale = "ORTHO", 3.7
aim = Vector((-.25, 0, 1.3))
cam.location = (0, -12, 3.5)
cam.rotation_euler = (aim - cam.location).to_track_quat("-Z", "Y").to_euler()
r = sc.render
r.engine = "CYCLES"
r.resolution_x = r.resolution_y = 360
r.film_transparent = True
r.image_settings.color_mode = "RGBA"
sc.view_settings.view_transform = "Standard"
sc.cycles.samples = 96
sc.cycles.use_denoising = True
r.filepath = OUT
bpy.ops.render.render(write_still=True)
print("DONE")
