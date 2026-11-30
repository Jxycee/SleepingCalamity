import bpy
import bmesh
import os
import math
import random
from mathutils import Vector, Matrix, Quaternion, Euler

BASE = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu"
CHARS_DIR = os.path.join(BASE, "Models", "Characters")
WPNS_DIR = os.path.join(BASE, "Models", "Weapons")
PREVIEWS = os.path.join(BASE, "Refs", "scene_previews")
os.makedirs(PREVIEWS, exist_ok=True)

# Character target standing heights (meters) and X/Y/yaw in campfire scene
# Scene convention in Blender: Campfire center at (0, 0, 0). Front menu camera at (0, -4.1, 1.05) looking toward (0, 0.4, 0.72).
# Characters sit in an arc behind the campfire (positive Y), facing mostly toward -Y (the fire / camera).
CHAR_CONFIGS = {
    1: {"height": 1.80, "pos": (-1.38, 0.85, 0.0), "yaw_deg": -22.0, "eye_dz": -0.0085},
    2: {"height": 1.68, "pos": (-0.52, 1.18, 0.0), "yaw_deg": -8.0,  "eye_dz": -0.0075},
    3: {"height": 1.58, "pos": (0.48,  1.22, 0.0), "yaw_deg": 10.0,  "eye_dz": -0.0075},
    4: {"height": 1.75, "pos": (1.35,  0.88, 0.0), "yaw_deg": 24.0,  "eye_dz": -0.0085},
}

def sample_skin_near_eye(mesh_obj, eye_c, iod):
    mat = mesh_obj.data.materials[0]
    img = None
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                for out in n.outputs:
                    for link in out.links:
                        if 'Base Color' in link.to_socket.name or 'Color' in link.to_socket.name:
                            img = n.image
                            break
                if img:
                    break
    if not img:
        return (0.42, 0.30, 0.25)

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
    # Sample upper cheek/lower orbital skin near eye (avoiding bright specular highlights)
    for vi, v in enumerate(mesh_obj.data.vertices):
        p = v.co
        if p.x > eye_c.x - iod * 0.15 and abs(p.y - eye_c.y) < iod * 0.22 and (eye_c.z - iod * 0.34) < p.z < (eye_c.z - iod * 0.15):
            if vi in vert_uv:
                u, vv = vert_uv[vi].x % 1.0, vert_uv[vi].y % 1.0
                idx = (int(vv * (h - 1)) * w + int(u * (w - 1))) * 4
                r, g, b = pix[idx], pix[idx+1], pix[idx+2]
                if 0.18 < r < 0.78 and r >= g >= b * 0.85:
                    samples.append((r, g, b))
    if not samples:
        return (0.44, 0.32, 0.27)
    return (
        sum(c[0] for c in samples) / len(samples),
        sum(c[1] for c in samples) / len(samples),
        sum(c[2] for c in samples) / len(samples),
    )

def project_to_face(mesh_obj, y, z, fallback_x):
    origin = Vector((fallback_x + 0.15, y, z))
    direction = Vector((-1.0, 0.0, 0.0))
    inv = mesh_obj.matrix_world.inverted()
    hit, loc, _, _ = mesh_obj.ray_cast(inv @ origin, (inv.to_3x3() @ direction).normalized())
    if hit:
        return mesh_obj.matrix_world @ loc
    return Vector((fallback_x, y, z))

def add_eyelids(char_idx, mesh_obj, arm_obj):
    l_bone = arm_obj.data.bones["Left_Eye"].head_local
    r_bone = arm_obj.data.bones["Right_Eye"].head_local
    iod = (l_bone - r_bone).length
    dz = CHAR_CONFIGS[char_idx]["eye_dz"]

    eye_l = project_to_face(mesh_obj, l_bone.y, l_bone.z + dz, l_bone.x)
    eye_r = project_to_face(mesh_obj, r_bone.y, r_bone.z + dz, r_bone.x)
    skin_rgb = sample_skin_near_eye(mesh_obj, eye_l, iod)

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
                # Start high enough to tuck cleanly under upper lash/brow crease
                z_top = center.z + iod * (0.045 + 0.115 * arch)
                if not is_closed:
                    z_bot = z_top - iod * 0.012 * arch
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(mesh_obj, y, z, center.x)
                    pts.append(Vector((surf.x - iod * 0.08, y, z)))
                else:
                    z_bot = center.z + iod * (0.015 - 0.115 * arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(mesh_obj, y, z, center.x)
                    # Slight outward wrap over cornea
                    pts.append(Vector((surf.x + iod * (0.015 + 0.012 * arch), y, z)))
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

    # Darken & warm skin tone slightly to match eye-socket AO and eliminate bright white patch
    skin_mat = bpy.data.materials.new(f"Char{char_idx}_EyelidSkin")
    skin_mat.use_nodes = True
    bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (skin_rgb[0]*0.60, skin_rgb[1]*0.53, skin_rgb[2]*0.49, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    if "Specular IOR Level" in bsdf.inputs:
        bsdf.inputs["Specular IOR Level"].default_value = 0.2

    lash_mat = bpy.data.materials.new(f"Char{char_idx}_EyelashCrease")
    lash_mat.use_nodes = True
    bsdf2 = lash_mat.node_tree.nodes.get("Principled BSDF")
    bsdf2.inputs["Base Color"].default_value = (0.05, 0.03, 0.02, 1.0)
    bsdf2.inputs["Roughness"].default_value = 0.9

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
    """Orient pose bone's Y axis (tail-head direction) in armature space toward target_dir_arm."""
    pb = arm_obj.pose.bones.get(bone_name)
    if not pb:
        return
    pb.rotation_mode = 'QUATERNION'
    # Current bone direction in armature space (after parent rotations)
    bpy.context.view_layer.update()
    mat_arm = pb.matrix
    cur_dir = (mat_arm.to_3x3() @ Vector((0, 1, 0))).normalized()
    t_dir = Vector(target_dir_arm).normalized()
    q_delta = cur_dir.rotation_difference(t_dir)
    if abs(twist_deg) > 0.01:
        q_twist = Quaternion(t_dir, math.radians(twist_deg))
        q_delta = q_twist @ q_delta
    # Convert world/armature delta into bone local rotation
    new_rot = (mat_arm.to_3x3().inverted() @ q_delta.to_matrix() @ mat_arm.to_3x3()).to_quaternion()
    pb.rotation_quaternion = (pb.rotation_quaternion @ new_rot).normalized()
    bpy.context.view_layer.update()

def pose_character_seated(char_idx, arm_obj):
    # Note: In local Armature space (before Armature object rotation), character faces +X, +Y is Left, +Z is Up!
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))

    # Drop hips so knees sit naturally on a ~0.34m log (in 1.75m scale; in 1m local units that's ~0.195m)
    # Wait: leg length is ~0.54 in local 1m units. Sitting on log at ~0.23m local Z -> drop hips ~0.26m!
    hips = arm_obj.pose.bones["Hips"]
    hips.location = Vector((0.0, 0.0, -0.25))
    bpy.context.view_layer.update()

    # Legs seated on log: thighs go forward (+X), slightly outward, slightly down; shins go straight down (-Z) to boots on dirt
    if char_idx == 1:
        # Wide relaxed manly sit
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.26, -0.22), twist_deg=-10)
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.26, -0.22), twist_deg=10)
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.10,  0.04, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.10, -0.04, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.15, -0.15))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.15, -0.15))
        # Torso leans thoughtfully forward
        aim_pose_bone(arm_obj, "Spine",      (0.28, 0.0, 0.96))
        aim_pose_bone(arm_obj, "Chest",      (0.32, 0.0, 0.95))
        aim_pose_bone(arm_obj, "UpperChest", (0.34, 0.0, 0.94))
        aim_pose_bone(arm_obj, "Head",       (0.22, -0.15, 0.96))
        # Elbows on thighs, hands clasped between knees
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.55,  0.25, -0.78))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.75, -0.45, -0.42))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.55, -0.25, -0.78))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.75,  0.45, -0.42))
    elif char_idx == 2:
        # Seated, knees together-ish, left hand propped on chin!
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.94,  0.14, -0.22))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.94, -0.14, -0.22))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.08,  0.02, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.08, -0.02, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.96,  0.05, -0.15))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.96, -0.05, -0.15))
        aim_pose_bone(arm_obj, "Spine",      (0.20, 0.0, 0.98))
        aim_pose_bone(arm_obj, "Chest",      (0.22, 0.0, 0.97))
        aim_pose_bone(arm_obj, "UpperChest", (0.20, 0.0, 0.98))
        aim_pose_bone(arm_obj, "Head",       (0.15, 0.12, 0.98))
        # Right hand rests near knee; left arm bends up so hand rests under chin
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.45, -0.18, -0.87))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.85,  0.30, -0.40))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.68,  0.15, -0.72))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (-0.20, -0.35, 0.92))
    elif char_idx == 3:
        # Knees tucked up higher, arms folded/crossed over knees!
        hips.location = Vector((0.0, 0.0, -0.27))
        bpy.context.view_layer.update()
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.12,  0.08))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.12,  0.08))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.00,  0.00, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.00,  0.00, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.05, -0.15))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.05, -0.15))
        aim_pose_bone(arm_obj, "Spine",      (0.26, 0.0, 0.96))
        aim_pose_bone(arm_obj, "Chest",      (0.28, 0.0, 0.96))
        aim_pose_bone(arm_obj, "UpperChest", (0.28, 0.0, 0.96))
        aim_pose_bone(arm_obj, "Head",       (0.18, 0.14, 0.97))
        # Crossed arms resting on raised knees
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.75,  0.08, -0.65))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.25, -0.92,  0.22))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.75, -0.08, -0.65))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.25,  0.92,  0.25))
    elif char_idx == 4:
        # Forward lean, elbows on knees, hands clasped loosely
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.92,  0.22, -0.22))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.92, -0.22, -0.22))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.08,  0.02, -1.00))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.08, -0.02, -1.00))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.12, -0.15))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.12, -0.15))
        aim_pose_bone(arm_obj, "Spine",      (0.26, 0.0, 0.96))
        aim_pose_bone(arm_obj, "Chest",      (0.30, 0.0, 0.95))
        aim_pose_bone(arm_obj, "UpperChest", (0.32, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Head",       (0.20, 0.16, 0.96))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.58,  0.22, -0.78))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.72, -0.45, -0.46))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.58, -0.22, -0.78))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.72,  0.45, -0.46))

    bpy.ops.object.mode_set(mode='OBJECT')

def import_weapon(fname, target_height, name):
    bpy.ops.import_scene.gltf(filepath=os.path.join(WPNS_DIR, fname))
    meshes = [o for o in bpy.context.selected_objects if o.type == "MESH"]
    obj = meshes[0]
    obj.name = name
    # Normalize height along Z
    zs = [v.co.z for v in obj.data.vertices]
    cur_h = max(zs) - min(zs)
    s = target_height / max(0.001, cur_h)
    obj.scale = (s, s, s)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    return obj

def attach_to_bone(obj, arm_obj, bone_name, local_offset, local_euler_deg):
    obj.parent = arm_obj
    obj.parent_type = 'BONE'
    obj.parent_bone = bone_name
    # Note: In Blender, BONE parenting sets origin at bone TAIL! Adjust to bone head/center cleanly:
    b = arm_obj.data.bones[bone_name]
    bone_len = (b.tail_local - b.head_local).length
    obj.location = Vector(local_offset) + Vector((0, -bone_len * 0.5, 0))
    obj.rotation_euler = tuple(math.radians(a) for a in local_euler_deg)

def make_bark_log(name, length, radius, loc, rot_z_deg, add_pelt=False):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=24, radius1=radius, radius2=radius*0.95, depth=length)
    # Add longitudinal bark ridges & noise
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=2, use_grid_fill=True)
    for v in bm.verts:
        ang = math.atan2(v.co.y, v.co.x)
        r_xy = math.sqrt(v.co.x**2 + v.co.y**2)
        if r_xy > radius * 0.6:
            bark = 0.012 * math.sin(ang * 11.0 + v.co.z * 3.0) + 0.008 * math.cos(ang * 19.0 - v.co.z * 5.0)
            v.co.x *= (1.0 + bark / radius)
            v.co.y *= (1.0 + bark / radius)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (math.radians(90), 0, math.radians(rot_z_deg))
    mat = bpy.data.materials.new(f"{name}_Mat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.09, 0.06, 0.04, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    mesh.materials.append(mat)

    if add_pelt:
        # Simple fur pelt draped over top of log
        bm_p = bmesh.new()
        bmesh.ops.create_grid(bm_p, x_segments=12, y_segments=12, size=radius*1.35)
        for v in bm_p.verts:
            # Wrap around cylinder top
            theta = (v.co.x / (radius * 1.15)) * 1.1
            v.co.x = math.sin(theta) * (radius * 1.08)
            v.co.z = math.cos(theta) * (radius * 1.08) + 0.005 * math.sin(v.co.y*25)
        m_p = bpy.data.meshes.new(f"{name}_Pelt")
        bm_p.to_mesh(m_p); bm_p.free()
        p_obj = bpy.data.objects.new(f"{name}_Pelt", m_p)
        bpy.context.scene.collection.objects.link(p_obj)
        p_obj.location = (loc[0], loc[1], loc[2])
        p_obj.rotation_euler = (0, 0, math.radians(rot_z_deg - 90))
        p_mat = bpy.data.materials.new(f"{name}_PeltMat")
        p_mat.use_nodes = True
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.19, 0.13, 0.09, 1.0)
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.95
        m_p.materials.append(p_mat)
    return obj

def build_campfire_pit():
    random.seed(42)
    # Stone ring
    stone_mat = bpy.data.materials.new("FireStoneMat")
    stone_mat.use_nodes = True
    stone_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.10, 0.09, 0.085, 1.0)
    stone_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.90

    for i in range(15):
        ang = (i / 15.0) * math.tau + random.uniform(-0.08, 0.08)
        dist = 0.54 + random.uniform(-0.04, 0.04)
        bm = bmesh.new()
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=random.uniform(0.11, 0.16))
        for v in bm.verts:
            v.co.z *= 0.65
            n = 1.0 + 0.18 * math.sin(v.co.x*18 + i) * math.cos(v.co.y*15)
            v.co *= n
        m = bpy.data.meshes.new(f"FireRock_{i}")
        bm.to_mesh(m); bm.free()
        m.materials.append(stone_mat)
        ro = bpy.data.objects.new(f"FireRock_{i}", m)
        bpy.context.scene.collection.objects.link(ro)
        ro.location = (math.cos(ang)*dist, math.sin(ang)*dist, 0.05)
        ro.rotation_euler = (random.uniform(0, 0.5), random.uniform(0, 0.5), ang)

    # Charred burning logs in teepee
    char_mat = bpy.data.materials.new("CharredLogMat")
    char_mat.use_nodes = True
    bsdf = char_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.04, 0.025, 0.02, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.95
    if "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (1.0, 0.25, 0.02, 1.0)
        bsdf.inputs["Emission Strength"].default_value = 0.8

    for i in range(6):
        ang = (i / 6.0) * math.tau + 0.25
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.065, radius2=0.05, depth=0.68)
        m = bpy.data.meshes.new(f"FireLog_{i}")
        bm.to_mesh(m); bm.free()
        m.materials.append(char_mat)
        lo = bpy.data.objects.new(f"FireLog_{i}", m)
        bpy.context.scene.collection.objects.link(lo)
        lo.location = (math.cos(ang)*0.17, math.sin(ang)*0.17, 0.18)
        lo.rotation_euler = (math.radians(52), 0, ang + math.pi/2)

# Build whole scene
bpy.ops.wm.read_factory_settings(use_empty=True)

# Ground plane
bpy.ops.mesh.primitive_circle_add(vertices=48, radius=8.0, fill_type='NGON', location=(0, 0, 0))
gnd = bpy.context.active_object
gnd.name = "Ground"
g_mat = bpy.data.materials.new("GroundMat")
g_mat.use_nodes = True
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.045, 0.038, 0.032, 1.0)
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.96
gnd.data.materials.append(g_mat)

build_campfire_pit()

# Sitting Logs matching arc behind fire
make_bark_log("Log_1", 1.15, 0.19, (-1.35, 0.90, 0.17), 112, add_pelt=False)
make_bark_log("Log_2", 1.15, 0.19, (-0.52, 1.22, 0.17), 96,  add_pelt=False)
make_bark_log("Log_3", 1.15, 0.19, (0.48,  1.26, 0.17), 82,  add_pelt=True)
make_bark_log("Log_4", 1.15, 0.19, (1.35,  0.92, 0.17), 66,  add_pelt=True)

char_arms = {}
for idx in range(1, 5):
    cfg = CHAR_CONFIGS[idx]
    bpy.ops.import_scene.gltf(filepath=os.path.join(CHARS_DIR, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.context.selected_objects if o.type == "ARMATURE")
    arm.name = f"Char{idx}_Armature"
    for o in list(bpy.data.objects):
        if o.type == "MESH" and o.name.startswith("Icosphere"):
            bpy.data.objects.remove(o, do_unlink=True)
    mesh = next(o for o in arm.children if o.type == "MESH")
    mesh.name = f"Char{idx}_Mesh"

    # Scale to target height in meters
    zs = [v.co.z for v in mesh.data.vertices]
    cur_h = max(zs) - min(zs)
    s = cfg["height"] / cur_h
    arm.scale = (s, s, s)
    bpy.context.view_layer.update()

    # Add Eyelids (before posing so raycasts work cleanly in bind pose!)
    lid = add_eyelids(idx, mesh, arm)

    # Pose seated!
    pose_character_seated(idx, arm)

    # Orient in scene: local +X is character front. Rotate Z so character faces -Y (yaw_deg=0 -> -90 deg around Z)
    arm.location = cfg["pos"]
    arm.rotation_euler = (0, 0, math.radians(-90.0 + cfg["yaw_deg"]))
    char_arms[idx] = arm

# Import & attach all 7 weapons cleanly!
# Note: Weapon GLBs have Z up along shaft/blade length, X thin thickness, Y width.
axe = import_weapon("weapon_battleaxe.glb", 1.18, "Weapon_Battleaxe")
attach_to_bone(axe, char_arms[1], "UpperChest", (-0.13, 0.02, 0.02), (0, -35, 90))

staff = import_weapon("weapon_lantern_staff.glb", 2.02, "Weapon_LanternStaff")
# Planted upright in ground between Char1 and Char2, right beside Char2's right side!
staff.location = (-0.93, 0.92, 1.01)
staff.rotation_euler = (math.radians(2), math.radians(-2), math.radians(-20))

buckler = import_weapon("weapon_buckler_shield.glb", 0.56, "Weapon_BucklerShield")
# Resting right beside Char3's right leg/hip (viewer's right in front view, matching reference!)
buckler.location = (0.83, 1.00, 0.31)
buckler.rotation_euler = (math.radians(8), math.radians(15), math.radians(-25))

dagger = import_weapon("weapon_dagger.glb", 0.44, "Weapon_Dagger")
# Sheathed vertically/slightly angled on Char3's lower back left hip
attach_to_bone(dagger, char_arms[3], "Hips", (-0.11, 0.06, -0.04), (10, 18, 90))

quiver = import_weapon("weapon_quiver.glb", 0.68, "Weapon_Quiver")
# On Char4's upper right back
attach_to_bone(quiver, char_arms[4], "UpperChest", (-0.13, -0.05, 0.06), (5, -24, 90))

bow = import_weapon("weapon_bow.glb", 1.25, "Weapon_Bow")
# Diagonally across Char4's back over his right shoulder
attach_to_bone(bow, char_arms[4], "UpperChest", (-0.15, -0.03, 0.04), (0, -28, 85))

sword = import_weapon("weapon_longsword.glb", 0.94, "Weapon_Longsword")
# Diagonally on Char4's lower back / left hip
attach_to_bone(sword, char_arms[4], "Hips", (-0.11, 0.06, -0.04), (12, 36, 90))

# Lighting: warm roaring campfire point light + lantern point light + subtle cool night rim light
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
fire_l.color = (1.0, 0.42, 0.10)
fire_l.energy = 260.0
fire_l.shadow_soft_size = 0.25
fire_obj = bpy.data.objects.new("FireLight", fire_l)
scene.collection.objects.link(fire_obj)
fire_obj.location = (0.0, 0.0, 0.42)

lant_l = bpy.data.lights.new("LanternLight", type='POINT')
lant_l.color = (1.0, 0.58, 0.18)
lant_l.energy = 35.0
lant_obj = bpy.data.objects.new("LanternLight", lant_l)
scene.collection.objects.link(lant_obj)
lant_obj.location = (-0.98, 0.85, 1.68)

rim_l = bpy.data.lights.new("NightRim", type='AREA')
rim_l.color = (0.28, 0.38, 0.65)
rim_l.energy = 45.0
rim_obj = bpy.data.objects.new("NightRim", rim_l)
scene.collection.objects.link(rim_obj)
rim_obj.location = (0.0, 4.5, 2.8)
rim_obj.rotation_euler = (Vector((0, 0.8, 0.8)) - rim_obj.location).to_track_quat('-Z', 'Y').to_euler()

cam_d = bpy.data.cameras.new("PreviewCam")
cam_d.lens = 35
cam_o = bpy.data.objects.new("PreviewCam", cam_d)
scene.collection.objects.link(cam_o)
scene.camera = cam_o

# Front Menu Camera View
cam_o.location = Vector((0.0, -3.45, 0.92))
cam_o.rotation_euler = (Vector((0.0, 0.9, 0.78)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_front.png")
bpy.ops.render.render(write_still=True)

# Back Check Camera View
cam_o.location = Vector((0.0, 3.85, 1.08))
cam_o.rotation_euler = (Vector((0.0, 0.6, 0.72)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_back.png")
bpy.ops.render.render(write_still=True)

# Also close-up Char2 blink check to verify v4 eyelid shader/tuck
for idx in range(1, 5):
    lid = bpy.data.objects[f"Char{idx}_Eyelids"]
    lid.data.shape_keys.key_blocks["EyeBlink_L"].value = 1.0
    lid.data.shape_keys.key_blocks["EyeBlink_R"].value = 1.0
cam_d.lens = 75
c2_head = char_arms[2].matrix_world @ char_arms[2].data.bones["Head"].head_local
cam_o.location = Vector((c2_head.x - 0.08, c2_head.y - 0.55, c2_head.z + 0.05))
cam_o.rotation_euler = (c2_head + Vector((0, 0, 0.04)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.resolution_x = 512
scene.render.resolution_y = 512
scene.render.filepath = os.path.join(PREVIEWS, "char2_blink_v4.png")
bpy.ops.render.render(write_still=True)
print("Full scene preview renders complete!")
