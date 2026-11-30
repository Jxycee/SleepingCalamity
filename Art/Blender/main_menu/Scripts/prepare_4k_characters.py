import bpy
import bmesh
import os
import math
import random
from mathutils import Vector, Matrix, Quaternion, Euler

BASE = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu"
CHARS_DIR = os.path.join(BASE, "Models", "Characters")
HEADS_DIR = os.path.join(BASE, "Models", "Heads")
WPNS_DIR = os.path.join(BASE, "Models", "Weapons")
PREVIEWS = os.path.join(BASE, "Refs", "scene_previews_v2")
EXPORT_CHARS = os.path.join(BASE, "UnityProject", "Assets", "SleepingCalamity", "Models", "Characters")
EXPORT_WPNS = os.path.join(BASE, "UnityProject", "Assets", "SleepingCalamity", "Models", "Weapons")
EXPORT_ENV = os.path.join(BASE, "UnityProject", "Assets", "SleepingCalamity", "Models", "Environment")
for d in (PREVIEWS, EXPORT_CHARS, EXPORT_WPNS, EXPORT_ENV):
    os.makedirs(d, exist_ok=True)

# Note: In Blender scene, characters sit along an arc behind campfire (0,0,0), facing toward -Y (camera/fire).
# In Char local space before scene rotation: +X is forward, +Y is left, +Z is up.
# Rotating Armature around Z by -90 deg makes local +X point to world -Y (toward camera).
CHAR_CONFIGS = {
    1: {"height": 1.80, "pos": (-1.32, 0.88, 0.0), "yaw_deg": -20.0, "eye_dz": -0.0085},
    2: {"height": 1.68, "pos": (-0.48, 1.18, 0.0), "yaw_deg": -6.0,  "eye_dz": -0.0075},
    3: {"height": 1.58, "pos": (0.48,  1.20, 0.0), "yaw_deg": 8.0,   "eye_dz": -0.0075},
    4: {"height": 1.75, "pos": (1.30,  0.90, 0.0), "yaw_deg": 22.0,  "eye_dz": -0.0085},
}

def find_base_color_image(mesh_obj):
    if not mesh_obj.data.materials:
        return None
    mat = mesh_obj.data.materials[0]
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                for out in n.outputs:
                    for link in out.links:
                        if 'Base Color' in link.to_socket.name or 'Color' in link.to_socket.name:
                            return n.image
    return None

def sample_skin_near_eye(mesh_obj, eye_c, iod):
    img = find_base_color_image(mesh_obj)
    if not img:
        return (0.45, 0.34, 0.28)
    w, h = img.size
    pix = list(img.pixels[:])
    uv_layer = mesh_obj.data.uv_layers.active.data
    vert_uv = {}
    for poly in mesh_obj.data.polygons:
        for li in poly.loop_indices:
            vi = mesh_obj.data.loops[li].vertex_index
            if vi not in vert_uv:
                vert_uv[vi] = uv_layer[li].uv.copy()

    samples = []
    for vi, v in enumerate(mesh_obj.data.vertices):
        p = v.co
        if p.x > eye_c.x - iod * 0.18 and abs(p.y - eye_c.y) < iod * 0.22 and (eye_c.z - iod * 0.35) < p.z < (eye_c.z - iod * 0.14):
            if vi in vert_uv:
                u, vv = vert_uv[vi].x % 1.0, vert_uv[vi].y % 1.0
                idx = (int(vv * (h - 1)) * w + int(u * (w - 1))) * 4
                r, g, b = pix[idx], pix[idx+1], pix[idx+2]
                if 0.18 < r < 0.80 and r >= g >= b * 0.85:
                    samples.append((r, g, b))
    if not samples:
        return (0.45, 0.34, 0.28)
    return (
        sum(c[0] for c in samples) / len(samples),
        sum(c[1] for c in samples) / len(samples),
        sum(c[2] for c in samples) / len(samples),
    )

def project_to_face(mesh_obj, y, z, fallback_x):
    origin = Vector((fallback_x + 0.20, y, z))
    direction = Vector((-1.0, 0.0, 0.0))
    inv = mesh_obj.matrix_world.inverted()
    hit, loc, _, _ = mesh_obj.ray_cast(inv @ origin, (inv.to_3x3() @ direction).normalized())
    if hit:
        return mesh_obj.matrix_world @ loc
    return Vector((fallback_x, y, z))

def graft_4k_head(char_idx, arm_obj, body_mesh):
    """Import charX_head_4k.glb, align precisely to body's Head/Neck/Eyes, trim collar seam, transfer weights."""
    head_path = os.path.join(HEADS_DIR, f"char{char_idx}_head_4k.glb")
    bpy.ops.import_scene.gltf(filepath=head_path)
    head_obj = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    head_obj.name = f"Char{char_idx}_Head4K"

    # Measure body head dimensions (in current unscaled ~1m coordinates)
    neck_z = arm_obj.data.bones["Neck"].head_local.z
    head_z = arm_obj.data.bones["Head"].head_local.z
    l_eye_b = arm_obj.data.bones["Left_Eye"].head_local
    r_eye_b = arm_obj.data.bones["Right_Eye"].head_local
    neck_xy = Vector((arm_obj.data.bones["Neck"].head_local.x, arm_obj.data.bones["Neck"].head_local.y))

    body_max_z = max(v.co.z for v in body_mesh.data.vertices)
    # Measure head width (Y span) of body near ear/temple height
    temple_z = head_z + 0.015
    body_head_ys = [v.co.y for v in body_mesh.data.vertices if abs(v.co.z - temple_z) < 0.025 and v.co.x > -0.05]
    body_head_w = (max(body_head_ys) - min(body_head_ys)) if body_head_ys else 0.11

    # On head_4k bust: Z goes [-0.49, +0.49]. Top of head is +0.49; temple/eye height is around +0.18..+0.25.
    h4_zs = [v.co.z for v in head_obj.data.vertices]
    h4_max_z = max(h4_zs)
    # Estimate temple/ear width in upper half of head_4k (top 35% of bust height)
    h4_span = h4_max_z - min(h4_zs)
    h4_temple_z = h4_max_z - h4_span * 0.24
    h4_ys = [v.co.y for v in head_obj.data.vertices if abs(v.co.z - h4_temple_z) < 0.04]
    h4_w = (max(h4_ys) - min(h4_ys)) if h4_ys else 0.30

    # Scale factor from head_4k to body head
    # Refine scale using height from eye-level to top of hair vs body eye-level to top of hair
    s_w = body_head_w / max(0.01, h4_w)
    # Also check head_4k nose-tip X at eye level vs body nose-tip X
    body_nose_x = max(v.co.x for v in body_mesh.data.vertices if abs(v.co.z - l_eye_b.z) < 0.025 and abs(v.co.y) < 0.03)
    h4_nose_x = max(v.co.x for v in head_obj.data.vertices if abs(v.co.z - h4_temple_z) < 0.06 and abs(v.co.y) < 0.05)

    head_obj.scale = (s_w, s_w, s_w)
    bpy.context.view_layer.objects.active = head_obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Align top of head_4k to body_max_z, Y center to neck_xy.y, and nose-tip X to body_nose_x
    h4_zs2 = [v.co.z for v in head_obj.data.vertices]
    h4_max_z2 = max(h4_zs2)
    dz = body_max_z - h4_max_z2
    h4_nose_x2 = max(v.co.x for v in head_obj.data.vertices if v.co.z > (h4_max_z2 - 0.14) and abs(v.co.y) < 0.03)
    dx = body_nose_x - h4_nose_x2
    dy = (l_eye_b.y + r_eye_b.y) * 0.5

    head_obj.location = (dx, dy, dz)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Trim lower bust of head_4k cleanly at collar seam so only head + neck remain, tucked inside body's collar
    # Keep everything above neck_z - 0.018 (tucked slightly inside collar), and trim wide shoulder parts below head_z - 0.02
    bm_h = bmesh.new()
    bm_h.from_mesh(head_obj.data)
    del_verts = []
    for v in bm_h.verts:
        r_neck = math.sqrt((v.co.x - neck_xy.x)**2 + (v.co.y - neck_xy.y)**2)
        if v.co.z < neck_z - 0.015:
            del_verts.append(v)
        elif v.co.z < head_z - 0.025 and r_neck > 0.072:
            # Trim outer shoulders/hood edges of the bust so body's rigged cloak/hoodie handles shoulders
            del_verts.append(v)
    bmesh.ops.delete(bm_h, geom=del_verts, context='VERTS')
    bm_h.to_mesh(head_obj.data)
    bm_h.free()

    # Delete old low-res head from body_mesh (keeping collar, shoulders, and char2's chest braid!)
    bm_b = bmesh.new()
    bm_b.from_mesh(body_mesh.data)
    del_b = []
    for v in bm_b.verts:
        r_neck = math.sqrt((v.co.x - neck_xy.x)**2 + (v.co.y - neck_xy.y)**2)
        if v.co.z > head_z - 0.010:
            del_b.append(v)
        elif v.co.z > neck_z - 0.005 and r_neck < 0.068:
            del_b.append(v)
    bmesh.ops.delete(bm_b, geom=del_b, context='VERTS')
    bm_b.to_mesh(body_mesh.data)
    bm_b.free()

    # Bind Head4K to Armature with smooth Neck -> Head vertex weights
    head_obj.parent = arm_obj
    mod = head_obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    vg_head = head_obj.vertex_groups.new(name="Head")
    vg_neck = head_obj.vertex_groups.new(name="Neck")
    vg_chest = head_obj.vertex_groups.new(name="UpperChest")

    for i, v in enumerate(head_obj.data.vertices):
        z = v.co.z
        if z >= head_z:
            vg_head.add([i], 1.0, 'REPLACE')
        elif z >= neck_z:
            t = (z - neck_z) / max(0.001, head_z - neck_z)
            vg_head.add([i], t, 'REPLACE')
            vg_neck.add([i], 1.0 - t, 'REPLACE')
        else:
            t = max(0.0, min(1.0, (z - (neck_z - 0.02)) / 0.02))
            vg_neck.add([i], t, 'REPLACE')
            vg_chest.add([i], 1.0 - t, 'REPLACE')

    return head_obj

def add_eyelids_on_4k_head(char_idx, head_obj, arm_obj):
    l_bone = arm_obj.data.bones["Left_Eye"].head_local
    r_bone = arm_obj.data.bones["Right_Eye"].head_local
    iod = (l_bone - r_bone).length
    dz = CHAR_CONFIGS[char_idx]["eye_dz"]

    eye_l = project_to_face(head_obj, l_bone.y, l_bone.z + dz, l_bone.x)
    eye_r = project_to_face(head_obj, r_bone.y, r_bone.z + dz, r_bone.x)
    skin_rgb = sample_skin_near_eye(head_obj, eye_l, iod)

    mesh_data = bpy.data.meshes.new(f"Char{char_idx}_Eyelids")
    lid_obj = bpy.data.objects.new(f"Char{char_idx}_Eyelids", mesh_data)
    bpy.context.scene.collection.objects.link(lid_obj)
    lid_obj.parent = arm_obj
    mod = lid_obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    vg = lid_obj.vertex_groups.new(name="Head")

    rx = iod * 0.195
    cols = 14
    rows = 6

    def make_lid_grid(center, is_closed):
        pts = []
        for r in range(rows + 1):
            v_frac = r / rows
            for c in range(cols + 1):
                u_frac = (c / cols) * 2.0 - 1.0
                corner_taper = max(0.0, 1.0 - (u_frac ** 2))
                arch = math.sqrt(corner_taper)
                y = center.y + u_frac * rx
                z_top = center.z + iod * (0.045 + 0.115 * arch)
                if not is_closed:
                    z_bot = z_top - iod * 0.012 * arch
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(head_obj, y, z, center.x)
                    pts.append(Vector((surf.x - iod * 0.08, y, z)))
                else:
                    z_bot = center.z + iod * (0.015 - 0.115 * arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(head_obj, y, z, center.x)
                    pts.append(Vector((surf.x + iod * (0.016 + 0.012 * arch), y, z)))
        return pts

    verts = make_lid_grid(eye_l, False) + make_lid_grid(eye_r, False)
    faces = []
    lash_faces = []
    stride = cols + 1
    per_lid = (rows + 1) * (cols + 1)
    for lid_offset in (0, per_lid):
        for r in range(rows):
            for c in range(cols):
                v0 = lid_offset + r * stride + c
                v1 = v0 + 1
                v2 = v0 + stride + 1
                v3 = v0 + stride
                fi = len(faces)
                faces.append((v0, v1, v2, v3))
                if r == rows - 1:
                    lash_faces.append(fi)

    mesh_data.from_pydata(verts, [], faces)
    mesh_data.update()
    vg.add(list(range(len(verts))), 1.0, 'REPLACE')

    skin_mat = bpy.data.materials.new(f"Char{char_idx}_EyelidSkin")
    skin_mat.use_nodes = True
    bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (skin_rgb[0]*0.68, skin_rgb[1]*0.61, skin_rgb[2]*0.57, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82

    lash_mat = bpy.data.materials.new(f"Char{char_idx}_EyelashCrease")
    lash_mat.use_nodes = True
    bsdf2 = lash_mat.node_tree.nodes.get("Principled BSDF")
    bsdf2.inputs["Base Color"].default_value = (0.06, 0.035, 0.025, 1.0)
    bsdf2.inputs["Roughness"].default_value = 0.90

    mesh_data.materials.append(skin_mat)
    mesh_data.materials.append(lash_mat)
    for fi in lash_faces:
        mesh_data.polygons[fi].material_index = 1

    lid_obj.shape_key_add(name="Basis", from_mix=False)
    sk_l = lid_obj.shape_key_add(name="EyeBlink_L", from_mix=False)
    for i, p in enumerate(make_lid_grid(eye_l, True)):
        sk_l.data[i].co = p
    sk_r = lid_obj.shape_key_add(name="EyeBlink_R", from_mix=False)
    for i, p in enumerate(make_lid_grid(eye_r, True)):
        sk_r.data[per_lid + i].co = p

    return lid_obj

def aim_pose_bone(arm_obj, bone_name, target_dir_arm, twist_deg=0.0):
    pb = arm_obj.pose.bones.get(bone_name)
    if not pb:
        return
    pb.rotation_mode = 'QUATERNION'
    bpy.context.view_layer.update()
    mat_arm = pb.matrix
    cur_dir = (mat_arm.to_3x3() @ Vector((0, 1, 0))).normalized()
    t_dir = Vector(target_dir_arm).normalized()
    q_delta = cur_dir.rotation_difference(t_dir)
    if abs(twist_deg) > 0.01:
        q_delta = Quaternion(t_dir, math.radians(twist_deg)) @ q_delta
    new_rot = (mat_arm.to_3x3().inverted() @ q_delta.to_matrix() @ mat_arm.to_3x3()).to_quaternion()
    pb.rotation_quaternion = (pb.rotation_quaternion @ new_rot).normalized()
    bpy.context.view_layer.update()

def pose_character_seated(char_idx, arm_obj):
    # Note: In local Armature space (+X forward, +Y left, +Z up),
    # Head rest_dir is (0.91, 0, 0.42)! So looking straight forward level is ~ (0.91, 0, 0.42).
    # Looking slightly down at fire: ~ (0.95, ±0.18, 0.25).
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))

    # Drop hips so seat rests firmly on log top (~0.36m in world -> ~0.20 in 1m local units; rest hips are at ~0.54, so -0.33m!)
    hips = arm_obj.pose.bones["Hips"]
    hips.location = Vector((-0.05, 0.0, -0.32 if char_idx != 3 else -0.30))
    bpy.context.view_layer.update()

    if char_idx == 1:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.24, -0.18))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.24, -0.18))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.08,  0.03, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.08, -0.03, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.14, -0.10))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.14, -0.10))
        aim_pose_bone(arm_obj, "Spine",      (0.24, 0.0, 0.97))
        aim_pose_bone(arm_obj, "Chest",      (0.28, 0.0, 0.96))
        aim_pose_bone(arm_obj, "UpperChest", (0.30, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Head",       (0.95, -0.14, 0.28))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.55,  0.22, -0.80))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.75, -0.45, -0.42))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.55, -0.22, -0.80))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.75,  0.45, -0.42))
    elif char_idx == 2:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.94,  0.12, -0.16))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.94, -0.12, -0.16))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.06,  0.02, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.06, -0.02, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.96,  0.04, -0.10))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.96, -0.04, -0.10))
        aim_pose_bone(arm_obj, "Spine",      (0.18, 0.0, 0.98))
        aim_pose_bone(arm_obj, "Chest",      (0.20, 0.0, 0.98))
        aim_pose_bone(arm_obj, "UpperChest", (0.18, 0.0, 0.98))
        aim_pose_bone(arm_obj, "Head",       (0.94,  0.12, 0.34))
        # Right hand rests on knee; Left elbow on left knee with hand propped under chin
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.48, -0.15, -0.86))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.85,  0.28, -0.42))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.66,  0.12, -0.74))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (-0.22, -0.25, 0.94))
    elif char_idx == 3:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.11,  0.10))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.11,  0.10))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.02,  0.00, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.02,  0.00, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.05, -0.10))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.05, -0.10))
        aim_pose_bone(arm_obj, "Spine",      (0.22, 0.0, 0.97))
        aim_pose_bone(arm_obj, "Chest",      (0.25, 0.0, 0.97))
        aim_pose_bone(arm_obj, "UpperChest", (0.24, 0.0, 0.97))
        aim_pose_bone(arm_obj, "Head",       (0.92,  0.18, 0.36))
        # Arms folded across knees
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.75,  0.06, -0.65))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.22, -0.92,  0.24))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.75, -0.06, -0.65))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.22,  0.92,  0.26))
    elif char_idx == 4:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.20, -0.18))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.20, -0.18))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.08,  0.02, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.08, -0.02, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.10, -0.10))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.10, -0.10))
        aim_pose_bone(arm_obj, "Spine",      (0.24, 0.0, 0.97))
        aim_pose_bone(arm_obj, "Chest",      (0.28, 0.0, 0.96))
        aim_pose_bone(arm_obj, "UpperChest", (0.30, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Head",       (0.94,  0.16, 0.28))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.58,  0.20, -0.78))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.72, -0.45, -0.46))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.58, -0.20, -0.78))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.72,  0.45, -0.46))

    bpy.ops.object.mode_set(mode='OBJECT')

def import_weapon(fname, target_height, name):
    bpy.ops.import_scene.gltf(filepath=os.path.join(WPNS_DIR, fname))
    obj = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    obj.name = name
    obj.rotation_mode = 'XYZ'
    zs = [v.co.z for v in obj.data.vertices]
    s = target_height / max(0.001, max(zs) - min(zs))
    obj.scale = (s, s, s)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

def place_weapon_on_bone_world(obj, arm_obj, bone_name, local_offset_char, local_euler_deg_char):
    """Attach weapon to bone via Child Of / world transform WITHOUT inheriting Armature scale!"""
    bpy.context.view_layer.update()
    pb = arm_obj.pose.bones[bone_name]
    # Compute world matrix of bone head in posed armature
    bone_world = arm_obj.matrix_world @ pb.matrix
    # Extract unscaled rotation + position of bone
    loc, rot, _ = bone_world.decompose()
    # In character space, wait: pb.matrix has Y along bone! Easy: use Empty / Armature space directly for preview,
    # or just place in world using Armature posed bone center (unscaled)!
    bone_center_world = arm_obj.matrix_world @ ((pb.head + pb.tail) * 0.5)
    # Build unscaled orientation aligned with Armature's world Z yaw + bone pitch
    bone_rot_world = rot
    obj.rotation_mode = 'XYZ'
    # Place relative to bone center using bone's rotation (or Armature rotation)
    arm_rot = arm_obj.matrix_world.to_quaternion()
    obj.location = bone_center_world + (bone_rot_world @ Vector(local_offset_char))
    # Combine bone_rot_world with local_euler
    q_local = Euler(tuple(math.radians(a) for a in local_euler_deg_char), 'XYZ').to_quaternion()
    obj.rotation_euler = (bone_rot_world @ q_local).to_euler('XYZ')

def make_bark_log(name, length, radius, loc, rot_z_deg, add_pelt=False):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=32, radius1=radius, radius2=radius*0.93, depth=length)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=4, use_grid_fill=True)
    for v in bm.verts:
        ang = math.atan2(v.co.y, v.co.x)
        r_xy = math.sqrt(v.co.x**2 + v.co.y**2)
        if r_xy > radius * 0.6:
            bark = 0.010 * math.sin(ang * 13.0 + v.co.z * 2.5) + 0.006 * math.cos(ang * 23.0 - v.co.z * 4.0)
            v.co.x *= (1.0 + bark / radius)
            v.co.y *= (1.0 + bark / radius)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (math.radians(90), 0, math.radians(rot_z_deg))
    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.08, 0.052, 0.035, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    mesh.materials.append(mat)

    if add_pelt:
        bm_p = bmesh.new()
        bmesh.ops.create_grid(bm_p, x_segments=16, y_segments=16, size=radius*1.45)
        for v in bm_p.verts:
            theta = (v.co.x / (radius * 1.15)) * 1.15
            v.co.x = math.sin(theta) * (radius * 1.09)
            v.co.z = math.cos(theta) * (radius * 1.09) + 0.006 * math.sin(v.co.y*28) * math.cos(v.co.x*19)
        m_p = bpy.data.meshes.new(f"{name}_Pelt")
        bm_p.to_mesh(m_p); bm_p.free()
        for p in m_p.polygons:
            p.use_smooth = True
        p_obj = bpy.data.objects.new(f"{name}_Pelt", m_p)
        bpy.context.scene.collection.objects.link(p_obj)
        p_obj.location = (loc[0], loc[1], loc[2])
        p_obj.rotation_euler = (0, 0, math.radians(rot_z_deg - 90))
        p_mat = bpy.data.materials.new(f"{name}_PeltMat")
        p_mat.use_nodes = True
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.18, 0.12, 0.085, 1.0)
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.96
        m_p.materials.append(p_mat)
    return obj

def build_campfire_pit():
    random.seed(42)
    stone_mat = bpy.data.materials.new("FireStoneMat")
    stone_mat.use_nodes = True
    stone_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.09, 0.082, 0.078, 1.0)
    stone_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.90

    for i in range(16):
        ang = (i / 16.0) * math.tau + random.uniform(-0.06, 0.06)
        dist = 0.56 + random.uniform(-0.04, 0.04)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=3, radius=random.uniform(0.11, 0.16))
        for v in bm.verts:
            v.co.z *= 0.62
            n = 1.0 + 0.14 * math.sin(v.co.x*20 + i) * math.cos(v.co.y*17)
            v.co *= n
        m = bpy.data.meshes.new(f"FireRock_{i}")
        bm.to_mesh(m); bm.free()
        for p in m.polygons:
            p.use_smooth = True
        m.materials.append(stone_mat)
        ro = bpy.data.objects.new(f"FireRock_{i}", m)
        bpy.context.scene.collection.objects.link(ro)
        ro.location = (math.cos(ang)*dist, math.sin(ang)*dist, 0.04)
        ro.rotation_euler = (random.uniform(0, 0.4), random.uniform(0, 0.4), ang)

    char_mat = bpy.data.materials.new("CharredLogMat")
    char_mat.use_nodes = True
    bsdf = char_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.035, 0.022, 0.018, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.22, 0.015, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.45

    for i in range(6):
        ang = (i / 6.0) * math.tau + 0.35
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=16, radius1=0.065, radius2=0.048, depth=0.66)
        bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=3, use_grid_fill=True)
        for v in bm.verts:
            ang2 = math.atan2(v.co.y, v.co.x)
            v.co.x += 0.005 * math.sin(ang2 * 10 + v.co.z * 8)
        m = bpy.data.meshes.new(f"FireLog_{i}")
        bm.to_mesh(m); bm.free()
        for p in m.polygons:
            p.use_smooth = True
        m.materials.append(char_mat)
        lo = bpy.data.objects.new(f"FireLog_{i}", m)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (math.cos(ang)*0.19, math.sin(ang)*0.19, 0.14)
        lo.rotation_euler = (math.radians(56), 0, ang + math.pi/2)

# Build scene
bpy.ops.wm.read_factory_settings(use_empty=True)

bpy.ops.mesh.primitive_circle_add(vertices=64, radius=8.0, fill_type='NGON', location=(0, 0, 0))
gnd = bpy.context.active_object
gnd.name = "Ground"
g_mat = bpy.data.materials.new("GroundMat")
g_mat.use_nodes = True
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.04, 0.032, 0.026, 1.0)
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.96
gnd.data.materials.append(g_mat)

build_campfire_pit()

make_bark_log("Log_1", 1.10, 0.185, (-1.32, 0.95, 0.17), 110, add_pelt=False)
make_bark_log("Log_2", 1.10, 0.185, (-0.48, 1.24, 0.17), 96,  add_pelt=False)
make_bark_log("Log_3", 1.10, 0.185, (0.48,  1.26, 0.17), 82,  add_pelt=True)
make_bark_log("Log_4", 1.10, 0.185, (1.30,  0.96, 0.17), 68,  add_pelt=True)

char_arms = {}
for idx in range(1, 5):
    cfg = CHAR_CONFIGS[idx]
    bpy.ops.import_scene.gltf(filepath=os.path.join(CHARS_DIR, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.context.selected_objects if o.type == "ARMATURE")
    arm.name = f"Char{idx}_Armature"
    arm.rotation_mode = 'XYZ'
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o, do_unlink=True)
    body_mesh = next(o for o in arm.children if o.type == "MESH")
    body_mesh.name = f"Char{idx}_Body"
    body_mesh.rotation_mode = 'XYZ'

    # Graft 4K 120k-tri head + eyelids in unscaled ~1m bind pose
    head4k = graft_4k_head(idx, arm, body_mesh)
    lids = add_eyelids_on_4k_head(idx, head4k, arm)

    # Now scale Armature to target real-world height & pose seated
    zs = [v.co.z for v in body_mesh.data.vertices] + [v.co.z for v in head4k.data.vertices]
    s = cfg["height"] / max(0.01, max(zs) - min(zs))
    arm.scale = (s, s, s)
    bpy.context.view_layer.update()

    pose_character_seated(idx, arm)

    # Rotate around Z so local +X faces -Y (toward campfire & camera!)
    arm.location = cfg["pos"]
    arm.rotation_euler = (0.0, 0.0, math.radians(-90.0 + cfg["yaw_deg"]))
    bpy.context.view_layer.update()
    char_arms[idx] = arm

# Import weapons at 1:1 world scale and place accurately on characters' back/side/waist!
# Note: in weapon GLB space, Z is vertical axis of weapon; in bone_world space, Y is bone UP axis!
# Rotating weapon by (-90, 0, 0) maps weapon Z -> bone Y (upward along spine)!
axe = import_weapon("weapon_battleaxe.glb", 1.12, "Weapon_Battleaxe")
# Diagonally across Char1's back (axe blade over his right shoulder / viewer's left!)
place_weapon_on_bone_world(axe, char_arms[1], "UpperChest", (-0.02, 0.02, -0.15), (-85, 34, 90))

staff = import_weapon("weapon_lantern_staff.glb", 1.98, "Weapon_LanternStaff")
staff.location = (-0.90, 0.96, 0.99)
staff.rotation_euler = (math.radians(2), math.radians(-2), math.radians(-15))

buckler = import_weapon("weapon_buckler_shield.glb", 0.56, "Weapon_BucklerShield")
# Resting leaning beside Char3's left-viewer / right-character leg/log
buckler.location = (0.85, 0.98, 0.30)
buckler.rotation_euler = (math.radians(-10), math.radians(18), math.radians(-35))

dagger = import_weapon("weapon_dagger.glb", 0.42, "Weapon_Dagger")
# Sheathed upright/slightly angled at Char3's lower back left hip
place_weapon_on_bone_world(dagger, char_arms[3], "Hips", (-0.08, -0.02, -0.14), (-95, -18, 90))

quiver = import_weapon("weapon_quiver.glb", 0.62, "Weapon_Quiver")
place_weapon_on_bone_world(quiver, char_arms[4], "UpperChest", (0.06, 0.04, -0.15), (-82, 24, 90))

bow = import_weapon("weapon_bow.glb", 1.18, "Weapon_Bow")
place_weapon_on_bone_world(bow, char_arms[4], "UpperChest", (0.04, 0.03, -0.18), (-82, 28, 70))

sword = import_weapon("weapon_longsword.glb", 0.90, "Weapon_Longsword")
place_weapon_on_bone_world(sword, char_arms[4], "Hips", (-0.09, -0.04, -0.14), (-80, 38, 90))

# Lighting
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE_NEXT' if 'BLENDER_EEVEE_NEXT' in [e.identifier for e in bpy.types.RenderSettings.bl_rna.properties['engine'].enum_items] else 'BLENDER_EEVEE'
scene.render.resolution_x = 1280
scene.render.resolution_y = 720
if not scene.world:
    scene.world = bpy.data.worlds.new("World")
scene.world.use_nodes = True
bg = scene.world.node_tree.nodes.get("Background")
if bg:
    bg.inputs[0].default_value = (0.008, 0.010, 0.018, 1.0)
    bg.inputs[1].default_value = 0.6

fire_l = bpy.data.lights.new("FireLight", type='POINT')
fire_l.color = (1.0, 0.44, 0.12); fire_l.energy = 240.0; fire_l.shadow_soft_size = 0.25
fire_obj = bpy.data.objects.new("FireLight", fire_l)
scene.collection.objects.link(fire_obj)
fire_obj.location = (0.0, 0.0, 0.42)

lant_l = bpy.data.lights.new("LanternLight", type='POINT')
lant_l.color = (1.0, 0.60, 0.18); lant_l.energy = 38.0
lant_obj = bpy.data.objects.new("LanternLight", lant_l)
scene.collection.objects.link(lant_obj)
lant_obj.location = (-0.98, 0.92, 1.66)

rim_l = bpy.data.lights.new("NightRim", type='AREA')
rim_l.color = (0.30, 0.42, 0.72); rim_l.energy = 55.0; rim_l.size = 3.0
rim_obj = bpy.data.objects.new("NightRim", rim_l)
scene.collection.objects.link(rim_obj)
rim_obj.location = (0.0, 4.5, 2.8)
rim_obj.rotation_euler = (Vector((0, 0.8, 0.8)) - rim_obj.location).to_track_quat('-Z', 'Y').to_euler()

cam_d = bpy.data.cameras.new("PreviewCam")
cam_d.lens = 35
cam_o = bpy.data.objects.new("PreviewCam", cam_d)
scene.collection.objects.link(cam_o)
scene.camera = cam_o

# 1. Front Menu View
cam_o.location = Vector((0.0, -3.25, 0.90))
cam_o.rotation_euler = (Vector((0.0, 0.9, 0.78)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_front_v2.png")
bpy.ops.render.render(write_still=True)

# 2. Back Check View
cam_o.location = Vector((0.0, 3.85, 1.12))
cam_o.rotation_euler = (Vector((0.0, 0.7, 0.75)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_back_v2.png")
bpy.ops.render.render(write_still=True)

# 3. Close-up of Char1 & Char2 faces in scene to verify PS5-level grafted 4K heads + blink!
cam_d.lens = 75
c2_head = char_arms[2].matrix_world @ char_arms[2].pose.bones["Head"].head
cam_o.location = Vector((c2_head.x - 0.05, c2_head.y - 0.65, c2_head.z + 0.06))
cam_o.rotation_euler = (c2_head + Vector((0, 0, 0.04)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.resolution_x = 512; scene.render.resolution_y = 512
scene.render.filepath = os.path.join(PREVIEWS, "char2_closeup_open.png")
bpy.ops.render.render(write_still=True)

bpy.data.objects["Char2_Eyelids"].data.shape_keys.key_blocks["EyeBlink_L"].value = 1.0
bpy.data.objects["Char2_Eyelids"].data.shape_keys.key_blocks["EyeBlink_R"].value = 1.0
scene.render.filepath = os.path.join(PREVIEWS, "char2_closeup_blink.png")
bpy.ops.render.render(write_still=True)

print("v2 full scene & 4K head graft renders complete!")
