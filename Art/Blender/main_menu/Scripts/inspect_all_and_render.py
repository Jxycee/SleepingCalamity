import bpy
import os
from mathutils import Vector

chars_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Characters"
wpns_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Weapons"
previews_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Refs\3d_previews"
os.makedirs(previews_dir, exist_ok=True)

def render_preview(name, cam_pos, target_pos, out_path):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    scene.render.filepath = out_path
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.2, 0.2, 0.22, 1.0)
        bg.inputs[1].default_value = 1.2
    light_data = bpy.data.lights.new("KeyLight", type='SUN')
    light_data.energy = 3.0
    light_obj = bpy.data.objects.new("KeyLight", light_data)
    scene.collection.objects.link(light_obj)
    light_obj.rotation_euler = (0.8, 0.2, 0.5)

    cam_data = bpy.data.cameras.new("Cam")
    cam_obj = bpy.data.objects.new("Cam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector(cam_pos)
    direction = Vector(target_pos) - Vector(cam_pos)
    cam_obj.rotation_euler = direction.to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam_obj
    bpy.ops.render.render(write_still=True)

for fname in ["char1_rigged.glb", "char2_rigged.glb", "char3_rigged.glb", "char4_rigged.glb"]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(chars_dir, fname))
    arm = next((o for o in bpy.data.objects if o.type == "ARMATURE"), None)
    mesh = next((o for o in bpy.data.objects if o.type == "MESH" and o.name != "Icosphere"), None)
    print(f"CHAR {fname}: arm={arm.name if arm else None} mesh={mesh.name if mesh else None} verts={len(mesh.data.vertices) if mesh else 0}")
    if arm:
        for bn in ["Hips", "UpperChest", "Head", "Left_Eye", "Right_Eye"]:
            b = arm.data.bones.get(bn)
            if b:
                print(f"  {bn}: head={tuple(round(x,4) for x in b.head_local)} tail={tuple(round(x,4) for x in b.tail_local)}")
    if mesh:
        zs = [v.co.z for v in mesh.data.vertices]
        print(f"  Z range: {min(zs):.4f} .. {max(zs):.4f}")
    render_preview(fname, (1.6, 0.0, 0.55), (0.0, 0.0, 0.52), os.path.join(previews_dir, fname.replace(".glb", "_front.png")))

for fname in sorted(os.listdir(wpns_dir)):
    if not fname.endswith(".glb"):
        continue
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(wpns_dir, fname))
    meshes = [o for o in bpy.data.objects if o.type == "MESH"]
    all_pts = [o.matrix_world @ v.co for o in meshes for v in o.data.vertices]
    xs = [p.x for p in all_pts]; ys = [p.y for p in all_pts]; zs = [p.z for p in all_pts]
    cx, cy, cz = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2, (min(zs)+max(zs))/2
    span = max(max(xs)-min(xs), max(ys)-min(ys), max(zs)-min(zs))
    print(f"WPN {fname}: meshes={len(meshes)} X:[{min(xs):.3f},{max(xs):.3f}] Y:[{min(ys):.3f},{max(ys):.3f}] Z:[{min(zs):.3f},{max(zs):.3f}]")
    render_preview(fname, (cx + span*1.4, cy + span*0.5, cz + span*0.2), (cx, cy, cz), os.path.join(previews_dir, fname.replace(".glb", ".png")))
