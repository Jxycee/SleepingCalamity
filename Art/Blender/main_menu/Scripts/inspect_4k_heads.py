import bpy
import os
from mathutils import Vector

hdir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Heads"
out = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Refs\head_4k_previews"
os.makedirs(out, exist_ok=True)

for idx in range(1, 5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(hdir, f"char{idx}_head_4k.glb"))
    mesh = next(o for o in bpy.data.objects if o.type == "MESH")
    pts = [mesh.matrix_world @ v.co for v in mesh.data.vertices]
    xs = [p.x for p in pts]; ys = [p.y for p in pts]; zs = [p.z for p in pts]
    print(f"HEAD4K_{idx}: verts={len(mesh.data.vertices)} faces={len(mesh.data.polygons)} X:[{min(xs):.3f},{max(xs):.3f}] Y:[{min(ys):.3f},{max(ys):.3f}] Z:[{min(zs):.3f},{max(zs):.3f}]")

    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.18, 0.18, 0.2, 1.0)

    # Warm campfire-like side key + cool fill
    k_l = bpy.data.lights.new("Key", type='AREA')
    k_l.color = (1.0, 0.72, 0.45); k_l.energy = 35.0; k_l.size = 0.8
    k_o = bpy.data.objects.new("Key", k_l)
    scene.collection.objects.link(k_o)
    target = Vector((0.0, 0.0, max(zs) - 0.18))
    k_o.location = Vector((1.2, -0.8, target.z + 0.1))
    k_o.rotation_euler = (target - k_o.location).to_track_quat('-Z', 'Y').to_euler()

    f_l = bpy.data.lights.new("Fill", type='AREA')
    f_l.color = (0.65, 0.75, 1.0); f_l.energy = 10.0; f_l.size = 1.2
    f_o = bpy.data.objects.new("Fill", f_l)
    scene.collection.objects.link(f_o)
    f_o.location = Vector((1.0, 1.0, target.z + 0.3))
    f_o.rotation_euler = (target - f_o.location).to_track_quat('-Z', 'Y').to_euler()

    cam_d = bpy.data.cameras.new("Cam")
    cam_d.lens = 85
    cam_o = bpy.data.objects.new("Cam", cam_d)
    scene.collection.objects.link(cam_o)
    # Tripo image_to_model models face +X or -Y? Test +X!
    cam_o.location = Vector((1.35, 0.0, target.z))
    cam_o.rotation_euler = (target - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam_o
    scene.render.filepath = os.path.join(out, f"head4k_{idx}.png")
    bpy.ops.render.render(write_still=True)
