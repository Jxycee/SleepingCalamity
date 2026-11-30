import bpy
import os
import math
from mathutils import Vector

chars_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Characters"
out_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Refs\eye_checks"
os.makedirs(out_dir, exist_ok=True)

def add_blink_shapekeys(mesh_obj, arm_obj):
    if not mesh_obj.data.shape_keys:
        mesh_obj.shape_key_add(name="Basis", from_mix=False)
    
    l_eye = arm_obj.data.bones.get("Left_Eye")
    r_eye = arm_obj.data.bones.get("Right_Eye")
    if not l_eye or not r_eye:
        print("Missing eye bones!")
        return

    # Eye centers in mesh local space (armature & mesh share origin/scale in Tripo GLB)
    # Note: bone head_local is in armature space; transform to mesh local space
    inv_mesh = mesh_obj.matrix_world.inverted()
    l_pos = inv_mesh @ (arm_obj.matrix_world @ l_eye.head_local)
    r_pos = inv_mesh @ (arm_obj.matrix_world @ r_eye.head_local)

    # Inter-ocular distance gives exact scale reference for eye width/height
    iod = (l_pos - r_pos).length
    # Typical human eye width ~0.42 * IOD, half-width ~0.21 * IOD, half-height ~0.12 * IOD
    half_w = iod * 0.24
    half_h = iod * 0.14

    basis = mesh_obj.data.shape_keys.key_blocks["Basis"]

    for sk_name, eye_c in [("EyeBlink_L", l_pos), ("EyeBlink_R", r_pos)]:
        sk = mesh_obj.shape_key_add(name=sk_name, from_mix=False)
        for i, v in enumerate(basis.data):
            p = v.co
            # Only affect front-of-face vertices near the eye socket
            dx = p.x - eye_c.x
            dy = p.y - eye_c.y
            dz = p.z - eye_c.z
            if dx < -iod * 0.15 or abs(dy) > half_w * 1.15 or abs(dz) > half_h * 1.6:
                continue
            
            # Horizontal cosine falloff (0 at inner/outer corners)
            ny = abs(dy) / (half_w * 1.15)
            wy = 0.5 * (1.0 + math.cos(math.pi * min(1.0, ny)))

            # Upper eyelid closes downward; lower eyelid rises subtly
            # Center of eye crease is slightly below bone head (~ -0.04 * iod)
            crease_z = -iod * 0.035
            rel_z = dz - crease_z

            if rel_z >= 0.0:
                # Upper lid region: 0 at crease -> peak near lid margin -> 0 at brow
                nz = rel_z / (half_h * 1.45)
                if nz < 1.0:
                    # Smooth bell peaking around nz=0.25..0.5, pulling down toward crease
                    wz = math.sin(math.pi * (1.0 - nz)) * (1.0 - nz * 0.4)
                    drop = -rel_z * 0.88 * wy * (1.0 - nz * 0.5)
                    # Push slightly forward (+X) as lid wraps over cornea bulge
                    fwd = iod * 0.035 * wy * wz
                    sk.data[i].co = Vector((p.x + fwd, p.y, p.z + drop))
            else:
                # Lower lid rises slightly (~20% of closure)
                nz = abs(rel_z) / (half_h * 0.85)
                if nz < 1.0:
                    wz = 0.5 * (1.0 + math.cos(math.pi * nz))
                    lift = abs(rel_z) * 0.35 * wy * wz
                    sk.data[i].co = Vector((p.x + iod * 0.01 * wy * wz, p.y, p.z + lift))

def render_face(mesh_obj, arm_obj, tag):
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
    scene.render.resolution_x = 512
    scene.render.resolution_y = 512
    if not scene.world:
        scene.world = bpy.data.worlds.new("World")
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes.get("Background")
    if bg:
        bg.inputs[0].default_value = (0.25, 0.25, 0.28, 1.0)
        bg.inputs[1].default_value = 1.2

    light_data = bpy.data.lights.new("FaceLight", type='AREA')
    light_data.energy = 15.0
    light_obj = bpy.data.objects.new("FaceLight", light_data)
    scene.collection.objects.link(light_obj)
    head_pos = arm_obj.matrix_world @ arm_obj.data.bones["Head"].head_local
    light_obj.location = (head_pos.x + 0.5, head_pos.y - 0.2, head_pos.z + 0.25)
    light_obj.rotation_euler = (Vector(head_pos) - light_obj.location).to_track_quat('-Z', 'Y').to_euler()

    cam_data = bpy.data.cameras.new("FaceCam")
    cam_data.lens = 85
    cam_obj = bpy.data.objects.new("FaceCam", cam_data)
    scene.collection.objects.link(cam_obj)
    target = Vector((head_pos.x + 0.04, head_pos.y, head_pos.z + 0.02))
    cam_obj.location = Vector((head_pos.x + 0.42, head_pos.y, head_pos.z + 0.02))
    cam_obj.rotation_euler = (target - cam_obj.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam_obj

    # Open eyes
    for k in mesh_obj.data.shape_keys.key_blocks:
        if k.name != "Basis":
            k.value = 0.0
    scene.render.filepath = os.path.join(out_dir, f"{tag}_open.png")
    bpy.ops.render.render(write_still=True)

    # Closed eyes
    for k in mesh_obj.data.shape_keys.key_blocks:
        if k.name != "Basis":
            k.value = 1.0
    scene.render.filepath = os.path.join(out_dir, f"{tag}_blink.png")
    bpy.ops.render.render(write_still=True)

for idx in range(1, 5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(chars_dir, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.name != "Icosphere")
    add_blink_shapekeys(mesh, arm)
    render_face(mesh, arm, f"char{idx}")
print("Eye checks complete!")
