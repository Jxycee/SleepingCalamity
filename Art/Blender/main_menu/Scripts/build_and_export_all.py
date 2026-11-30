import bpy
import bmesh
import os
import json
import math
import random
from mathutils import Vector, Matrix, Quaternion, Euler

MM_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(MM_ROOT, "..", "..", ".."))
CHARS_DIR = os.path.join(MM_ROOT, "Models", "Characters")
HEADS_DIR = os.path.join(MM_ROOT, "Models", "Heads")
WPNS_DIR = os.path.join(MM_ROOT, "Models", "Weapons")
PREVIEWS = os.path.join(REPO_ROOT, "Reference", "main_menu")
EXPORT_CHARS = os.path.join(REPO_ROOT, "Assets", "SleepingCalamity", "Models", "Characters")
EXPORT_WPNS = os.path.join(REPO_ROOT, "Assets", "SleepingCalamity", "Models", "Weapons")
EXPORT_ENV = os.path.join(REPO_ROOT, "Assets", "SleepingCalamity", "Models", "Environment")
for d in (PREVIEWS, EXPORT_CHARS, EXPORT_WPNS, EXPORT_ENV):
    os.makedirs(d, exist_ok=True)

# Exact measured eye offsets (in 1m unscaled GLB space) & calibrated hip drop so boot soles sit flat at ground Z=0
CHAR_CONFIGS = {
    1: {"height": 1.80, "pos": (-1.38, 0.88, 0.0), "yaw_deg": -20.0, "eye_dz": +0.0005, "hips_drop": -0.195},
    2: {"height": 1.68, "pos": (-0.48, 1.18, 0.0), "yaw_deg": -6.0,  "eye_dz": -0.0010, "hips_drop": -0.200},
    3: {"height": 1.58, "pos": (0.48,  1.20, 0.0), "yaw_deg": 8.0,   "eye_dz": -0.0022, "hips_drop": -0.320},
    4: {"height": 1.75, "pos": (1.32,  0.90, 0.0), "yaw_deg": 22.0,  "eye_dz": -0.0105, "hips_drop": -0.198},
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
    head_path = os.path.join(HEADS_DIR, f"char{char_idx}_head_4k.glb")
    bpy.ops.import_scene.gltf(filepath=head_path)
    head_obj = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    head_obj.name = f"Char{char_idx}_Head4K"
    head_obj.rotation_mode = 'XYZ'

    neck_z = arm_obj.data.bones["Neck"].head_local.z
    head_z = arm_obj.data.bones["Head"].head_local.z
    l_eye_b = arm_obj.data.bones["Left_Eye"].head_local
    r_eye_b = arm_obj.data.bones["Right_Eye"].head_local
    neck_xy = Vector((arm_obj.data.bones["Neck"].head_local.x, arm_obj.data.bones["Neck"].head_local.y))

    body_max_z = max(v.co.z for v in body_mesh.data.vertices)
    temple_z = head_z + 0.015
    body_head_ys = [v.co.y for v in body_mesh.data.vertices if abs(v.co.z - temple_z) < 0.025 and v.co.x > -0.05]
    body_head_w = (max(body_head_ys) - min(body_head_ys)) if body_head_ys else 0.11

    h4_zs = [v.co.z for v in head_obj.data.vertices]
    h4_max_z = max(h4_zs)
    h4_temple_z = h4_max_z - (h4_max_z - min(h4_zs)) * 0.24
    h4_ys = [v.co.y for v in head_obj.data.vertices if abs(v.co.z - h4_temple_z) < 0.04]
    h4_w = (max(h4_ys) - min(h4_ys)) if h4_ys else 0.30
    s_w = body_head_w / max(0.01, h4_w)

    bpy.ops.object.select_all(action='DESELECT')
    head_obj.select_set(True)
    bpy.context.view_layer.objects.active = head_obj
    head_obj.scale = (s_w, s_w, s_w)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    h4_max_z2 = max(v.co.z for v in head_obj.data.vertices)
    dz = body_max_z - h4_max_z2
    body_nose_x = max(v.co.x for v in body_mesh.data.vertices if abs(v.co.z - l_eye_b.z) < 0.025 and abs(v.co.y) < 0.03)
    h4_nose_x2 = max(v.co.x for v in head_obj.data.vertices if v.co.z > (h4_max_z2 - 0.14) and abs(v.co.y) < 0.03)
    dx = body_nose_x - h4_nose_x2
    dy = (l_eye_b.y + r_eye_b.y) * 0.5

    head_obj.location = (dx, dy, dz)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Trim lower bust of Head4K cleanly deep inside collar seam (prune outer shoulder/hoodie flare while keeping full throat)
    bm_h = bmesh.new()
    bm_h.from_mesh(head_obj.data)
    del_verts = []
    for v in bm_h.verts:
        r_neck = math.sqrt((v.co.x - neck_xy.x)**2 + (v.co.y - neck_xy.y)**2)
        if v.co.z < neck_z - 0.055:
            del_verts.append(v)
        elif v.co.z < neck_z - 0.025 and r_neck > 0.088:
            del_verts.append(v)
        elif v.co.z < head_z - 0.025 and r_neck > 0.115:
            del_verts.append(v)
    bmesh.ops.delete(bm_h, geom=del_verts, context='VERTS')
    bm_h.to_mesh(head_obj.data)
    bm_h.free()

    # Delete ALL of old low-res head/chin/face/throat shell from body_mesh (keeping collar seam intact!)
    bm_b = bmesh.new()
    bm_b.from_mesh(body_mesh.data)
    del_b = []
    chin_cut_z = (neck_z - 0.022) if char_idx == 1 else (neck_z + 0.002)
    for v in bm_b.verts:
        r_neck = math.sqrt((v.co.x - neck_xy.x)**2 + (v.co.y - neck_xy.y)**2)
        if v.co.z > head_z - 0.020:
            del_b.append(v)
        elif v.co.z > head_z - 0.032 and r_neck < 0.065:
            del_b.append(v)
        elif char_idx == 1 and v.co.z > neck_z - 0.018 and v.co.x > neck_xy.x + 0.004 and r_neck < 0.082:
            del_b.append(v)
        elif v.co.z > chin_cut_z and v.co.x > neck_xy.x + 0.038 and abs(v.co.y - neck_xy.y) < 0.068:
            del_b.append(v)
    bmesh.ops.delete(bm_b, geom=del_b, context='VERTS')
    bm_b.to_mesh(body_mesh.data)
    bm_b.free()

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

    # Add slimmer recessed throat neck-seal filling only hidden inside collar seam
    eye_l_4k = project_to_face(head_obj, l_eye_b.y, head_z, body_nose_x)
    seal_rgb = sample_skin_near_eye(head_obj, eye_l_4k, max(0.04, abs(l_eye_b.y - r_eye_b.y)))
    bm_seal = bmesh.new()
    segs_s, rings_s = 18, 5
    z_bot_s, z_top_s = neck_z - 0.056, neck_z
    ring_verts = []
    for ri in range(rings_s + 1):
        tf = ri / rings_s
        zz = z_bot_s + (z_top_s - z_bot_s) * tf
        rad = 0.044 * (1.0 - tf) + 0.038 * tf
        row = []
        for si in range(segs_s):
            a = (si / segs_s) * math.tau
            row.append(bm_seal.verts.new((neck_xy.x - 0.014 + math.cos(a) * rad * 0.85, neck_xy.y + math.sin(a) * rad, zz)))
        ring_verts.append(row)
    for ri in range(rings_s):
        for si in range(segs_s):
            sn = (si + 1) % segs_s
            bm_seal.faces.new((ring_verts[ri][si], ring_verts[ri][sn], ring_verts[ri+1][sn], ring_verts[ri+1][si]))
    seal_mesh = bpy.data.meshes.new(f"Char{char_idx}_NeckSeal")
    bm_seal.to_mesh(seal_mesh); bm_seal.free()
    for p in seal_mesh.polygons: p.use_smooth = True
    seal_obj = bpy.data.objects.new(f"Char{char_idx}_NeckSeal", seal_mesh)
    bpy.context.scene.collection.objects.link(seal_obj)
    seal_obj.parent = arm_obj
    m_seal = seal_obj.modifiers.new(name="Armature", type='ARMATURE')
    m_seal.object = arm_obj
    s_vg_neck = seal_obj.vertex_groups.new(name="Neck")
    s_vg_chest = seal_obj.vertex_groups.new(name="UpperChest")
    for vi, v in enumerate(seal_mesh.vertices):
        tw = max(0.0, min(1.0, (v.co.z - (neck_z - 0.05)) / 0.08))
        s_vg_neck.add([vi], tw, 'REPLACE')
        s_vg_chest.add([vi], 1.0 - tw, 'REPLACE')
    seal_mat = bpy.data.materials.new(f"Char{char_idx}_NeckSealMat")
    seal_mat.use_nodes = True
    s_bsdf = seal_mat.node_tree.nodes.get("Principled BSDF")
    s_bsdf.inputs["Base Color"].default_value = (seal_rgb[0]*0.96, seal_rgb[1]*0.92, seal_rgb[2]*0.90, 1.0)
    s_bsdf.inputs["Roughness"].default_value = 0.85
    seal_mesh.materials.append(seal_mat)

    return head_obj, seal_obj

def add_eyelids_on_4k_head(char_idx, head_obj, arm_obj):
    l_bone = arm_obj.data.bones["Left_Eye"].head_local
    r_bone = arm_obj.data.bones["Right_Eye"].head_local
    iod = (l_bone - r_bone).length
    dz = CHAR_CONFIGS[char_idx]["eye_dz"]

    eye_l = project_to_face(head_obj, l_bone.y, l_bone.z + dz, l_bone.x)
    eye_r = project_to_face(head_obj, r_bone.y, r_bone.z + dz, r_bone.x)
    skin_rgb = sample_skin_near_eye(head_obj, eye_l, iod)

    # Pre-index upper-cheek light-skin UV samples on head_obj (filter out hair/shadow dark texels!)
    img_h = find_base_color_image(head_obj)
    pix_h = list(img_h.pixels[:]) if img_h else None
    iw_h, ih_h = img_h.size if img_h else (1, 1)
    head_uv_layer = head_obj.data.uv_layers.active.data if head_obj.data.uv_layers.active else None
    head_vert_uv = {}
    if head_uv_layer:
        for poly in head_obj.data.polygons:
            for li in poly.loop_indices:
                vi = head_obj.data.loops[li].vertex_index
                if vi not in head_vert_uv:
                    head_vert_uv[vi] = head_uv_layer[li].uv.copy()
    head_skin_pts = []
    for v in head_obj.data.vertices:
        if v.index in head_vert_uv and v.co.x > min(eye_l.x, eye_r.x) - iod * 0.25:
            uv_c = head_vert_uv[v.index]
            if pix_h:
                px_i = (int((uv_c.y % 1.0) * (ih_h - 1)) * iw_h + int((uv_c.x % 1.0) * (iw_h - 1))) * 4
                if pix_h[px_i] < 0.25 or pix_h[px_i] < pix_h[px_i + 2] * 1.15:
                    continue
            head_skin_pts.append((v.co.copy(), uv_c))

    def sample_head_skin_uv(pt, eye_c):
        # Sample strictly from clean upper-cheek skin below socket (immune to hair bangs & brow)
        query = Vector((eye_c.x, eye_c.y + (pt.y - eye_c.y) * 0.35, eye_c.z - iod * 0.23))
        best_uv = Vector((0.5, 0.5))
        best_d2 = 1e9
        for p_co, p_uv in head_skin_pts:
            d2 = (p_co - query).length_squared
            if d2 < best_d2:
                best_d2 = d2
                best_uv = p_uv
        return best_uv

    mesh_data = bpy.data.meshes.new(f"Char{char_idx}_Eyelids")
    lid_obj = bpy.data.objects.new(f"Char{char_idx}_Eyelids", mesh_data)
    bpy.context.scene.collection.objects.link(lid_obj)
    lid_obj.parent = arm_obj
    mod = lid_obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj
    vg = lid_obj.vertex_groups.new(name="Head")

    rx = iod * 0.222
    cols = 18
    rows = 8

    def make_lid_grid(center, is_closed):
        pts = []
        # Smooth anatomical orbital sphere base X (clamp against overhanging bangs!)
        base_surf = project_to_face(head_obj, center.y, center.z - iod * 0.14, center.x)
        base_x = min(base_surf.x, center.x + iod * 0.22)
        for r in range(rows + 1):
            v_frac = r / rows
            for c in range(cols + 1):
                u_frac = (c / cols) * 2.0 - 1.0
                corner_taper = max(0.0, 1.0 - (u_frac ** 2))
                arch = math.sqrt(corner_taper)
                y = center.y + u_frac * rx
                z_top = center.z + iod * (0.052 + 0.115 * arch)
                if not is_closed:
                    # Tuck deep behind skull when eyes open
                    z_bot = z_top - iod * 0.008 * arch
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    pts.append(Vector((base_x - iod * 0.26, y, z)))
                else:
                    # Cover full orbital opening including painted open-eye liner so closed lids sit cleanly in socket
                    z_bot = center.z - iod * (0.032 + 0.100 * arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(head_obj, y, z, center.x)
                    sx = min(surf.x, base_x + iod * 0.055)
                    dome = arch * math.sin(min(1.0, max(0.06, v_frac * 0.90 + 0.06)) * math.pi * 0.92)
                    x_out = sx + iod * (0.010 + 0.014 * dome - 0.003 * (1.0 - dome))
                    pts.append(Vector((x_out, y, z)))
        return pts

    verts_open = make_lid_grid(eye_l, False) + make_lid_grid(eye_r, False)
    verts_closed = make_lid_grid(eye_l, True) + make_lid_grid(eye_r, True)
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
                faces.append((v0, v3, v2, v1))
                # Thin natural lash fringe along lower inner margin only (skip extreme outer corners so no hard oval outline!)
                if r == rows - 1 and 2 <= c <= cols - 3:
                    lash_faces.append(fi)

    mesh_data.from_pydata(verts_open, [], faces)
    mesh_data.update()
    for p in mesh_data.polygons:
        p.use_smooth = True
    vg.add(list(range(len(verts_open))), 1.0, 'REPLACE')

    # Transfer real 4K head skin UVs onto closed lid layout so Unity CharLit binds the exact 4K Color/Normal/ORM maps!
    uv_layer = mesh_data.uv_layers.new(name="UVMap")
    uv_data = uv_layer.data
    vert_uvs = []
    for vi, p_closed in enumerate(verts_closed):
        eye_c = eye_l if vi < per_lid else eye_r
        vert_uvs.append(sample_head_skin_uv(p_closed, eye_c))
    for poly in mesh_data.polygons:
        for li in poly.loop_indices:
            vi = mesh_data.loops[li].vertex_index
            uv_data[li].uv = vert_uvs[vi]

    # Reuse Head4K's genuine 4K PBR material (zero flat untextured pale dome mismatch!)
    head_mat = head_obj.data.materials[0].copy() if head_obj.data.materials else None
    if head_mat:
        head_mat.name = f"Char{char_idx}_EyelidSkin_{head_obj.data.materials[0].name}"
    else:
        head_mat = bpy.data.materials.new(f"Char{char_idx}_EyelidSkin")
        head_mat.use_nodes = True
        head_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (skin_rgb[0]*0.92, skin_rgb[1]*0.86, skin_rgb[2]*0.84, 1.0)

    lash_mat = bpy.data.materials.new(f"Char{char_idx}_EyelashCrease")
    lash_mat.use_nodes = True
    bsdf2 = lash_mat.node_tree.nodes.get("Principled BSDF")
    bsdf2.inputs["Base Color"].default_value = (0.24, 0.16, 0.11, 1.0)
    bsdf2.inputs["Roughness"].default_value = 0.92

    mesh_data.materials.append(head_mat)
    mesh_data.materials.append(lash_mat)
    for fi in lash_faces:
        mesh_data.polygons[fi].material_index = 1

    lid_obj.shape_key_add(name="Basis", from_mix=False)
    sk_l = lid_obj.shape_key_add(name="EyeBlink_L", from_mix=False)
    for i in range(per_lid):
        sk_l.data[i].co = verts_closed[i]
    sk_r = lid_obj.shape_key_add(name="EyeBlink_R", from_mix=False)
    for i in range(per_lid):
        sk_r.data[per_lid + i].co = verts_closed[per_lid + i]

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

def curl_hand_fingers(arm_obj, side, finger_deg=45.0, thumb_deg=24.0, finger_spread=4.2):
    """Curls and splays fingers cleanly inward into the palm with individual finger separation."""
    sign = -1.0 if side == "Left" else 1.0
    curl_scales = (0.68, 0.88, 1.06, 1.22)
    for f_idx, finger in enumerate(("Index", "Middle", "Ring", "Pinky")):
        spread = (f_idx - 1.5) * finger_spread * sign
        f_scale = curl_scales[f_idx]
        for s_idx, seg in enumerate(("Proximal", "Intermediate", "Distal")):
            pb = arm_obj.pose.bones.get(f"{side}_{finger}{seg}")
            if not pb:
                continue
            pb.rotation_mode = 'XYZ'
            seg_weight = 0.72 if s_idx == 0 else (0.96 if s_idx == 1 else 0.78)
            deg = finger_deg * f_scale * seg_weight
            pb.rotation_euler = Euler((sign * math.radians(deg), 0.0, math.radians(spread if s_idx == 0 else 0.0)), 'XYZ')
    for s_idx, seg in enumerate(("Proximal", "Intermediate", "Distal")):
        pb = arm_obj.pose.bones.get(f"{side}_Thumb{seg}")
        if not pb:
            continue
        pb.rotation_mode = 'XYZ'
        pb.rotation_euler = Euler((0.0, sign * math.radians(thumb_deg * (0.85 if s_idx == 0 else 0.65)), sign * math.radians(15.0 if s_idx == 0 else 0.0)), 'XYZ')
    bpy.context.view_layer.update()

def pose_character_seated(char_idx, arm_obj, scale_factor=1.0):
    bpy.context.view_layer.objects.active = arm_obj
    bpy.ops.object.mode_set(mode='POSE')
    for pb in arm_obj.pose.bones:
        pb.rotation_mode = 'QUATERNION'
        pb.rotation_quaternion = Quaternion((1, 0, 0, 0))
        pb.location = Vector((0, 0, 0))

    # NOTE: Hips bone local axes are: +X = forward, +Y = UP, +Z = right!
    hips = arm_obj.pose.bones["Hips"]
    drop = CHAR_CONFIGS[char_idx]["hips_drop"] * scale_factor
    hips.location = Vector((-0.03 * scale_factor, drop, 0.0))
    bpy.context.view_layer.update()

    if char_idx == 1:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.96,  0.22, -0.04))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.96, -0.22, -0.04))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.24,  0.04, -0.97))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.24, -0.04, -0.97))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.92,  0.14, -0.35))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.92, -0.14, -0.35))
        aim_pose_bone(arm_obj, "Spine",      (0.36, 0.0, 0.93))
        aim_pose_bone(arm_obj, "Chest",      (0.40, 0.0, 0.92))
        aim_pose_bone(arm_obj, "UpperChest", (0.42, 0.0, 0.91))
        aim_pose_bone(arm_obj, "Head",       (0.95, -0.06, 0.24))
        # Natural staggered wrist-over-wrist clasp resting clearly above thighs with separated gloved fingers
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.58,  0.22, -0.78))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.66, -0.50, -0.52))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.60, -0.22, -0.76))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.68,  0.46, -0.56))
        curl_hand_fingers(arm_obj, "Left", 44.0, 22.0, 4.8)
        curl_hand_fingers(arm_obj, "Right", 52.0, 24.0, 4.8)
        lh = arm_obj.pose.bones.get("Left_Hand")
        rh = arm_obj.pose.bones.get("Right_Hand")
        if lh:
            lh.rotation_mode = 'XYZ'
            lh.rotation_euler = Euler((math.radians(-10.0), math.radians(-22.0), math.radians(-12.0)), 'XYZ')
        if rh:
            rh.rotation_mode = 'XYZ'
            rh.rotation_euler = Euler((math.radians(8.0), math.radians(18.0), math.radians(10.0)), 'XYZ')
    elif char_idx == 2:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.95,  0.12, -0.03))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.95, -0.12, -0.03))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.22,  0.02, -0.98))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.22, -0.02, -0.98))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.94,  0.04, -0.34))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.94, -0.04, -0.34))
        aim_pose_bone(arm_obj, "Spine",      (0.30, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Chest",      (0.32, 0.0, 0.95))
        aim_pose_bone(arm_obj, "UpperChest", (0.30, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Head",       (0.95,  0.08, 0.24))
        # Right forearm resting flat palm-DOWN onto her right thigh
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.46, -0.06, -0.88))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.50,  0.55, -0.66))
        # Left elbow tucked near torso/lap; forearm angles UP and BACK so softly curved fingers touch & support left cheek cleanly!
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.42,  0.22, -0.88))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (-0.24, -0.22,  0.94))
        curl_hand_fingers(arm_obj, "Right", 24.0, 14.0, 4.0)
        curl_hand_fingers(arm_obj, "Left",  38.0, 22.0, 3.8)
        rh = arm_obj.pose.bones.get("Right_Hand")
        if rh:
            rh.rotation_mode = 'XYZ'
            rh.rotation_euler = Euler((0.0, math.radians(-78.0), math.radians(10.0)), 'XYZ')
        lh = arm_obj.pose.bones.get("Left_Hand")
        if lh:
            lh.rotation_mode = 'XYZ'
            lh.rotation_euler = Euler((math.radians(-14.0), math.radians(22.0), math.radians(-18.0)), 'XYZ')
        bpy.context.view_layer.update()
    elif char_idx == 3:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.84,  0.08,  0.34))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.84, -0.08,  0.34))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.18,  0.00, -0.98))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.18,  0.00, -0.98))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.95,  0.05, -0.30))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.95, -0.05, -0.30))
        aim_pose_bone(arm_obj, "Spine",      (0.32, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Chest",      (0.36, 0.0, 0.93))
        aim_pose_bone(arm_obj, "UpperChest", (0.34, 0.0, 0.94))
        aim_pose_bone(arm_obj, "Head",       (0.92,  0.14, 0.36))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.82,  0.02, -0.57))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.16, -0.97, -0.16))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.82, -0.02, -0.57))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.22,  0.96, -0.14))
        curl_hand_fingers(arm_obj, "Left",  34.0, 18.0, 3.6)
        curl_hand_fingers(arm_obj, "Right", 34.0, 18.0, 3.6)
    elif char_idx == 4:
        aim_pose_bone(arm_obj, "Left_UpperLeg",  (0.96,  0.20, -0.04))
        aim_pose_bone(arm_obj, "Right_UpperLeg", (0.96, -0.20, -0.04))
        aim_pose_bone(arm_obj, "Left_LowerLeg",  (0.24,  0.02, -0.97))
        aim_pose_bone(arm_obj, "Right_LowerLeg", (0.24, -0.02, -0.97))
        aim_pose_bone(arm_obj, "Left_Foot",      (0.92,  0.10, -0.35))
        aim_pose_bone(arm_obj, "Right_Foot",     (0.92, -0.10, -0.35))
        aim_pose_bone(arm_obj, "Spine",      (0.32, 0.0, 0.95))
        aim_pose_bone(arm_obj, "Chest",      (0.36, 0.0, 0.93))
        aim_pose_bone(arm_obj, "UpperChest", (0.36, 0.0, 0.93))
        aim_pose_bone(arm_obj, "Head",       (0.93,  0.20, 0.42))
        aim_pose_bone(arm_obj, "Left_UpperArm",  (0.60,  0.20, -0.77))
        aim_pose_bone(arm_obj, "Left_LowerArm",  (0.68, -0.46, -0.56))
        aim_pose_bone(arm_obj, "Right_UpperArm", (0.58, -0.20, -0.78))
        aim_pose_bone(arm_obj, "Right_LowerArm", (0.66,  0.48, -0.58))
        curl_hand_fingers(arm_obj, "Left",  48.0, 22.0, 4.8)
        curl_hand_fingers(arm_obj, "Right", 42.0, 20.0, 4.8)
        lh = arm_obj.pose.bones.get("Left_Hand")
        rh = arm_obj.pose.bones.get("Right_Hand")
        if lh:
            lh.rotation_mode = 'XYZ'
            lh.rotation_euler = Euler((math.radians(-8.0), math.radians(-18.0), math.radians(-10.0)), 'XYZ')
        if rh:
            rh.rotation_mode = 'XYZ'
            rh.rotation_euler = Euler((math.radians(8.0), math.radians(20.0), math.radians(12.0)), 'XYZ')

    # Dynamically snap lowest front boot sole vertex cleanly to Z=0.000m (ignoring back cape hems!)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    body_obj = next((c for c in arm_obj.children if c.type == "MESH" and "_Body" in c.name), None)
    if body_obj:
        ev = body_obj.evaluated_get(deps)
        hips_wx = (arm_obj.matrix_world @ hips.head).x
        boot_zs = [(body_obj.matrix_world @ v.co).z for v in ev.data.vertices
                   if (body_obj.matrix_world @ v.co).x > hips_wx + 0.14]
        if boot_zs:
            min_z = min(boot_zs)
            hips.location.y -= min_z
            bpy.context.view_layer.update()

    # Keyframe SeatedIdle action (2-frame static loop so FBX exports an AnimationClip cleanly)
    if not arm_obj.animation_data:
        arm_obj.animation_data_create()
    act = bpy.data.actions.new(f"Char{char_idx}_SeatedIdle")
    arm_obj.animation_data.action = act
    for pb in arm_obj.pose.bones:
        pb.keyframe_insert(data_path="rotation_quaternion", frame=1)
        pb.keyframe_insert(data_path="rotation_quaternion", frame=30)
        if pb.name == "Hips":
            pb.keyframe_insert(data_path="location", frame=1)
            pb.keyframe_insert(data_path="location", frame=30)

    bpy.ops.object.mode_set(mode='OBJECT')

def import_weapon(fname, target_height, name, pivot_bottom=False, radius_scale=1.0):
    bpy.ops.import_scene.gltf(filepath=os.path.join(WPNS_DIR, fname))
    obj = next(o for o in bpy.context.selected_objects if o.type == "MESH")
    obj.name = name
    obj.rotation_mode = 'XYZ'
    zs = [v.co.z for v in obj.data.vertices]
    s = target_height / max(0.001, max(zs) - min(zs))
    obj.scale = (s * radius_scale, s * radius_scale, s)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    if pivot_bottom:
        min_z = min(v.co.z for v in obj.data.vertices)
        for v in obj.data.vertices:
            v.co.z -= min_z
        obj.data.update()
    return obj

def place_weapon_on_bone_world(obj, arm_obj, bone_name, bone_local_offset, weapon_euler_deg_in_bone):
    """Places weapon cleanly relative to posed bone in world space without inheriting armature scale."""
    bpy.context.view_layer.update()
    pb = arm_obj.pose.bones[bone_name]
    bone_world = arm_obj.matrix_world @ pb.matrix
    _, rot, _ = bone_world.decompose()
    bone_center_world = arm_obj.matrix_world @ ((pb.head + pb.tail) * 0.5)
    obj.rotation_mode = 'XYZ'
    obj.location = bone_center_world + (rot @ Vector(bone_local_offset))
    q_local = Euler(tuple(math.radians(a) for a in weapon_euler_deg_in_bone), 'XYZ').to_quaternion()
    obj.rotation_euler = (rot @ q_local).to_euler('XYZ')

def export_fbx_clean(objs, out_path, is_armature=False):
    bpy.ops.object.select_all(action='DESELECT')
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.export_scene.fbx(
        filepath=out_path,
        use_selection=True,
        apply_unit_scale=True,
        apply_scale_options='FBX_SCALE_ALL',
        bake_space_transform=False if is_armature else True,
        object_types={'ARMATURE', 'MESH'} if is_armature else {'MESH'},
        use_mesh_modifiers=True,
        add_leaf_bones=False,
        bake_anim=is_armature,
        bake_anim_use_all_actions=False,
        bake_anim_use_nla_strips=False,
        path_mode='COPY',
        embed_textures=True,
        axis_forward='-Z',
        axis_up='Y',
    )

def make_bark_log(name, length, radius, loc, rot_z_deg, add_pelt=False, seed_idx=1):
    random.seed(300 + seed_idx * 17)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=40, radius1=radius*1.04, radius2=radius*0.88, depth=length)
    bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=5, use_grid_fill=True)
    phase_a = random.uniform(0.0, math.tau)
    bow_x = random.uniform(-0.018, 0.018)
    for v in bm.verts:
        ang = math.atan2(v.co.y, v.co.x)
        r_xy = math.sqrt(v.co.x**2 + v.co.y**2)
        t_len = v.co.z / max(0.01, length) # -0.5 .. +0.5
        if r_xy > radius * 0.55:
            # Irregular gnarled bark ridges + knot swell + weathered chiseled ends
            bark = (
                0.015 * math.sin(ang * 11.0 + v.co.z * 2.2 + phase_a)
                + 0.010 * math.cos(ang * 19.0 - v.co.z * 5.1)
                + 0.006 * math.sin(ang * 31.0 + v.co.z * 8.5)
            )
            knot = 0.014 * math.exp(-((v.co.z - length * 0.12)**2 * 38.0 + (ang - 0.8)**2 * 3.5))
            end_chamfer = 1.0 - 0.14 * max(0.0, (abs(t_len) - 0.42) / 0.08) ** 2
            scale_r = (1.0 + (bark + knot) / radius) * end_chamfer
            v.co.x *= scale_r
            v.co.y *= scale_r
        else:
            # Jagged split end-grain instead of smooth flat disk
            v.co.z += math.copysign(0.012 * math.sin(ang * 5.0 + phase_a), t_len)
        v.co.x += bow_x * (1.0 - 4.0 * t_len * t_len)
    # Assign seamless cylindrical UVs so Bark_Color/NormalGL/Occlusion maps crisp wood grain
    uv_layer = bm.loops.layers.uv.verify()
    for face in bm.faces:
        for loop in face.loops:
            co = loop.vert.co
            u = (math.atan2(co.y, co.x) / math.tau) + 0.5
            v = (co.z / length) + 0.5
            loop[uv_layer].uv = (u * 2.0, v * 1.5)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh); bm.free()
    for p in mesh.polygons:
        p.use_smooth = True
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    obj.location = loc
    obj.rotation_euler = (math.radians(90), 0, math.radians(rot_z_deg))
    mat = bpy.data.materials.new(f"{name}_BarkMat")
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (0.075, 0.048, 0.032, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.92
    mesh.materials.append(mat)
    created = [obj]

    if add_pelt:
        bm_p = bmesh.new()
        bmesh.ops.create_grid(bm_p, x_segments=24, y_segments=24, size=radius*1.25)
        for v in bm_p.verts:
            theta = (v.co.x / (radius * 1.10)) * 0.95
            edge_ruffle = 0.004 * math.sin(v.co.y * 28.0) * math.cos(v.co.x * 22.0)
            v.co.x = math.sin(theta) * (radius * 1.04)
            v.co.z = math.cos(theta) * (radius * 1.04) + edge_ruffle
            v.co.y *= 1.15
        uv_p = bm_p.loops.layers.uv.verify()
        for face in bm_p.faces:
            for loop in face.loops:
                co = loop.vert.co
                loop[uv_p].uv = ((co.x / (radius * 2.2)) + 0.5, (co.y / (radius * 2.4)) + 0.5)
        m_p = bpy.data.meshes.new(f"{name}_Pelt")
        bm_p.to_mesh(m_p); bm_p.free()
        for p in m_p.polygons:
            p.use_smooth = True
        p_obj = bpy.data.objects.new(f"{name}_Pelt", m_p)
        bpy.context.scene.collection.objects.link(p_obj)
        p_obj.location = (loc[0], loc[1], loc[2])
        # Match log axis (both length vectors align along Y at rot_z = 0)
        p_obj.rotation_euler = (0, 0, math.radians(rot_z_deg))
        p_mat = bpy.data.materials.new(f"{name}_PeltMat")
        p_mat.use_nodes = True
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.17, 0.11, 0.075, 1.0)
        p_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.96
        m_p.materials.append(p_mat)
        created.append(p_obj)
    return created

def build_campfire_pit():
    """Imports the Tripo HD photogrammetry campfire pit, embeds stones in dirt, and adds cracked charred logs."""
    pit_glb = os.path.join(BASE, "Models", "Environment", "env_campfire_pit.glb")
    objs = []
    if os.path.exists(pit_glb):
        bpy.ops.import_scene.gltf(filepath=pit_glb)
        pit = next(o for o in bpy.context.selected_objects if o.type == "MESH")
        pit.name = "CampfirePit_Tripo"
        dec = pit.modifiers.new(name="Decimate", type='DECIMATE')
        dec.ratio = 0.14
        bpy.context.view_layer.objects.active = pit
        bpy.ops.object.modifier_apply(modifier="Decimate")

        xs = [v.co.x for v in pit.data.vertices]
        ys = [v.co.y for v in pit.data.vertices]
        diam = max(max(xs) - min(xs), max(ys) - min(ys))
        s = 1.52 / max(0.01, diam)
        pit.scale = (s, s, s)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        min_z = min(v.co.z for v in pit.data.vertices)
        cx = 0.5 * (min(v.co.x for v in pit.data.vertices) + max(v.co.x for v in pit.data.vertices))
        cy = 0.5 * (min(v.co.y for v in pit.data.vertices) + max(v.co.y for v in pit.data.vertices))
        for v in pit.data.vertices:
            v.co.x -= cx
            v.co.y -= cy
            v.co.z -= min_z + 0.038 # Embed rocks deeply into soil so zero floating gap
            if (v.co.x * v.co.x + v.co.y * v.co.y) < 0.28 * 0.28 and v.co.z > 0.16:
                v.co.z = 0.16 + (v.co.z - 0.16) * 0.35 # Settle stray interior wood tips into ember bed
        pit.data.update()
        objs.append(pit)

        # Add 7 organic split-firewood logs cradling glowing coal center
        char_mat = bpy.data.materials.new("CharredFirewoodMat")
        char_mat.use_nodes = True
        bsdf = char_mat.node_tree.nodes.get("Principled BSDF")
        bsdf.inputs["Base Color"].default_value = (0.045, 0.026, 0.016, 1.0)
        bsdf.inputs["Roughness"].default_value = 0.94
        if "Emission Color" in bsdf.inputs:
            bsdf.inputs["Emission Color"].default_value = (1.0, 0.28, 0.02, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 1.15

        random.seed(177)
        for i in range(7):
            ang = (i / 7.0) * math.tau + 0.18
            bm = bmesh.new()
            # Natural tapered split firewood billet angled lower & wider so flames lick upward cleanly around embers
            r_base = random.uniform(0.044, 0.062)
            r_tip = r_base * random.uniform(0.54, 0.76)
            L_log = random.uniform(0.46, 0.58)
            bmesh.ops.create_cone(bm, cap_ends=True, segments=14, radius1=r_base, radius2=r_tip, depth=L_log)
            bmesh.ops.subdivide_edges(bm, edges=bm.edges[:], cuts=4, use_grid_fill=True)
            twist = random.uniform(-0.45, 0.45)
            for v in bm.verts:
                if v.co.x > r_base * 0.35:
                    v.co.x *= 0.62
                a2 = math.atan2(v.co.y, v.co.x)
                crack = -0.005 * max(0.0, math.sin(a2 * 7.0 + v.co.z * 14.0)) ** 3
                warp = 0.009 * math.sin(v.co.z * 5.2 + i * 1.9) + 0.005 * math.cos(a2 * 3.0 + v.co.z * twist) + crack
                v.co.x += warp
                v.co.y += 0.007 * math.cos(v.co.z * 4.6 + i)
            uv_l = bm.loops.layers.uv.verify()
            for face in bm.faces:
                for loop in face.loops:
                    co = loop.vert.co
                    loop[uv_l].uv = ((math.atan2(co.y, co.x) / math.tau) + 0.5, (co.z / L_log) + 0.5)
            m = bpy.data.meshes.new(f"CharredFireLog_{i}")
            bm.to_mesh(m); bm.free()
            for p in m.polygons:
                p.use_smooth = True
            m.materials.append(char_mat)
            lo = bpy.data.objects.new(f"CharredFireLog_{i}", m)
            bpy.context.scene.collection.objects.link(lo)
            lo.location = (math.cos(ang) * 0.19, math.sin(ang) * 0.19, 0.095)
            lo.rotation_euler = (math.radians(48 + (i % 3) * 5), 0, ang + math.pi/2)
            objs.append(lo)
    return objs

def build_foreground_props():
    """Imports Tripo weathered crate & tin mug props + duplicates for left/right camp framing."""
    crates_glb = os.path.join(BASE, "Models", "Environment", "env_camp_crates_props.glb")
    objs = []
    if os.path.exists(crates_glb):
        bpy.ops.import_scene.gltf(filepath=crates_glb)
        base_prop = next(o for o in bpy.context.selected_objects if o.type == "MESH")
        base_prop.name = "CampCrateProps_L"
        dec = base_prop.modifiers.new(name="Decimate", type='DECIMATE')
        dec.ratio = 0.10
        bpy.context.view_layer.objects.active = base_prop
        bpy.ops.object.modifier_apply(modifier="Decimate")

        zs = [v.co.z for v in base_prop.data.vertices]
        s = 0.48 / max(0.01, max(zs) - min(zs))
        base_prop.scale = (s, s, s)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        min_z = min(v.co.z for v in base_prop.data.vertices)
        for v in base_prop.data.vertices:
            v.co.z -= min_z
        base_prop.data.update()
        base_prop.location = (-1.62, 1.95, 0.0)
        base_prop.rotation_euler = (0, 0, math.radians(18))
        objs.append(base_prop)

        dup = base_prop.copy()
        dup.data = base_prop.data.copy()
        dup.name = "CampCrateProps_R"
        bpy.context.scene.collection.objects.link(dup)
        dup.location = (1.58, 2.02, 0.0)
        dup.rotation_euler = (0, 0, math.radians(-125))
        objs.append(dup)
    return objs

def build_forest_backdrop():
    """Places 360-degree woodland trees sunk slightly so natural roots blend into the forest floor."""
    trees_glb = os.path.join(BASE, "Models", "Environment", "env_forest_trees.glb")
    objs = []
    if os.path.exists(trees_glb):
        bpy.ops.import_scene.gltf(filepath=trees_glb)
        base_tree = next(o for o in bpy.context.selected_objects if o.type == "MESH")
        base_tree.name = "ForestTree_1"
        dec = base_tree.modifiers.new(name="Decimate", type='DECIMATE')
        dec.ratio = 0.075
        bpy.context.view_layer.objects.active = base_tree
        bpy.ops.object.modifier_apply(modifier="Decimate")

        zs = [v.co.z for v in base_tree.data.vertices]
        s = 5.2 / max(0.01, max(zs) - min(zs))
        base_tree.scale = (s, s, s)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        min_z = min(v.co.z for v in base_tree.data.vertices)
        for v in base_tree.data.vertices:
            v.co.z -= min_z + 0.42 # Sink rounded green berm base cleanly below dirt floor!
        base_tree.data.update()

        # 360-degree multi-depth ring around clearing (leaving camera sightline behind -Y open)
        placements = [
            ((-4.6,  3.8, 0.0), 1.05,  15.0),
            ((-2.8,  5.6, 0.0), 1.22,  95.0),
            (( 0.2,  6.8, 0.0), 1.30,  38.0),
            (( 3.0,  5.5, 0.0), 1.18, -45.0),
            (( 4.8,  3.6, 0.0), 1.00, 155.0),
            ((-5.8,  0.8, 0.0), 1.15,  62.0),
            (( 5.8,  0.6, 0.0), 1.10, -110.0),
            ((-5.4, -2.6, 0.0), 1.05, -25.0),
            (( 5.5, -2.8, 0.0), 1.08,  125.0),
            ((-3.6, -5.8, 0.0), 1.20,  75.0),
            (( 3.8, -5.8, 0.0), 1.20, -85.0),
            ((-6.8,  4.8, 0.0), 1.35, -140.0),
            (( 6.8,  4.6, 0.0), 1.35,  42.0),
            (( 0.0, -7.2, 0.0), 1.25, 180.0),
        ]
        base_tree.location = placements[0][0]
        base_tree.rotation_euler = (0, 0, math.radians(placements[0][2]))
        objs.append(base_tree)
        for k, (loc, sc, rz) in enumerate(placements[1:], start=2):
            dup = base_tree.copy()
            dup.data = base_tree.data.copy()
            dup.name = f"ForestTree_{k}"
            bpy.context.scene.collection.objects.link(dup)
            dup.location = loc
            dup.scale = (sc, sc, sc)
            dup.rotation_euler = (0, 0, math.radians(rz))
            objs.append(dup)
    return objs

def scatter_ground_debris():
    """Scatters small 3D pebbles, fallen twigs, and dirt clods around camp clearing for rim-light texture."""
    random.seed(77)
    peb_mat = bpy.data.materials.new("DebrisPebbleMat")
    peb_mat.use_nodes = True
    peb_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.07, 0.06, 0.055, 1.0)
    peb_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.90

    twig_mat = bpy.data.materials.new("DebrisTwigMat")
    twig_mat.use_nodes = True
    twig_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.05, 0.035, 0.025, 1.0)
    twig_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.94

    bm_pebs = bmesh.new()
    for i in range(260):
        r = random.uniform(0.82, 2.85)
        ang = random.uniform(0, math.tau)
        px, py = math.cos(ang) * r, math.sin(ang) * r
        # Keep clear of seated characters & main bench strip
        if 0.65 < py < 1.55 and abs(px) < 1.85:
            continue
        rad = random.uniform(0.014, 0.048)
        res = bmesh.ops.create_icosphere(bm_pebs, subdivisions=1, radius=rad)
        for v in res['verts']:
            v.co.z *= random.uniform(0.32, 0.58)
            v.co.x *= random.uniform(0.8, 1.35)
            v.co += Vector((px, py, rad * 0.22))
    m_pebs = bpy.data.meshes.new("ScatteredPebbles")
    bm_pebs.to_mesh(m_pebs); bm_pebs.free()
    m_pebs.materials.append(peb_mat)
    o_pebs = bpy.data.objects.new("ScatteredPebbles", m_pebs)
    bpy.context.scene.collection.objects.link(o_pebs)

    bm_twigs = bmesh.new()
    for i in range(88):
        r = random.uniform(0.85, 3.4)
        ang = random.uniform(0, math.tau)
        px, py = math.cos(ang) * r, math.sin(ang) * r
        if 0.65 < py < 1.55 and abs(px) < 1.85:
            continue
        length = random.uniform(0.10, 0.28)
        rad = random.uniform(0.005, 0.012)
        rot = Euler((math.radians(90), 0, random.uniform(0, math.tau)), 'XYZ').to_matrix().to_4x4()
        rot.translation = Vector((px, py, rad * 0.6))
        bmesh.ops.create_cone(bm_twigs, cap_ends=True, segments=6, radius1=rad, radius2=rad*0.65, depth=length, matrix=rot)
    m_twigs = bpy.data.meshes.new("ScatteredTwigs")
    bm_twigs.to_mesh(m_twigs); bm_twigs.free()
    m_twigs.materials.append(twig_mat)
    o_twigs = bpy.data.objects.new("ScatteredTwigs", m_twigs)
    bpy.context.scene.collection.objects.link(o_twigs)

    # Fallen forest leaves, bark chips & ash ring clumps breaking up smooth foreground floor
    leaf_mat = bpy.data.materials.new("DebrisLeafMat")
    leaf_mat.use_nodes = True
    leaf_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.095, 0.055, 0.030, 1.0)
    leaf_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.88
    bm_leaves = bmesh.new()
    for i in range(180):
        r = random.uniform(0.75, 3.6)
        ang = random.uniform(0, math.tau)
        px, py = math.cos(ang) * r, math.sin(ang) * r
        if 0.65 < py < 1.55 and abs(px) < 1.85:
            continue
        rad = random.uniform(0.018, 0.042)
        rot = Euler((random.uniform(-0.12, 0.12), random.uniform(-0.12, 0.12), random.uniform(0, math.tau)), 'XYZ').to_matrix().to_4x4()
        rot.translation = Vector((px, py, 0.004))
        res = bmesh.ops.create_grid(bm_leaves, x_segments=1, y_segments=1, size=rad, matrix=rot)
    m_leaves = bpy.data.meshes.new("ScatteredLeaves")
    bm_leaves.to_mesh(m_leaves); bm_leaves.free()
    m_leaves.materials.append(leaf_mat)
    o_leaves = bpy.data.objects.new("ScatteredLeaves", m_leaves)
    bpy.context.scene.collection.objects.link(o_leaves)
    return [o_pebs, o_twigs, o_leaves]

# === BUILD FULL SCENE ===
bpy.ops.wm.read_factory_settings(use_empty=True)

bm_g = bmesh.new()
bmesh.ops.create_grid(bm_g, x_segments=80, y_segments=80, size=14.0)
for v in bm_g.verts:
    r = math.sqrt(v.co.x**2 + v.co.y**2)
    if r > 2.2:
        t = min(1.0, (r - 2.2) / 6.0)
        v.co.z = t * (0.16 * math.sin(v.co.x * 0.55) * math.cos(v.co.y * 0.45) + 0.09 * math.sin(v.co.x * 1.3 + v.co.y * 1.1))
    elif r > 0.7:
        v.co.z = 0.008 * math.sin(v.co.x * 4.5) * math.cos(v.co.y * 4.5)
uv_g = bm_g.loops.layers.uv.verify()
for face in bm_g.faces:
    for loop in face.loops:
        co = loop.vert.co
        loop[uv_g].uv = (co.x * 0.45 + 0.5, co.y * 0.45 + 0.5)
m_g = bpy.data.meshes.new("Ground")
bm_g.to_mesh(m_g); bm_g.free()
for p in m_g.polygons:
    p.use_smooth = True
gnd = bpy.data.objects.new("Ground", m_g)
bpy.context.scene.collection.objects.link(gnd)
g_mat = bpy.data.materials.new("GroundMat")
g_mat.use_nodes = True
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Base Color"].default_value = (0.04, 0.032, 0.026, 1.0)
g_mat.node_tree.nodes.get("Principled BSDF").inputs["Roughness"].default_value = 0.96
gnd.data.materials.append(g_mat)
debris_objs = scatter_ground_debris()
export_fbx_clean([gnd] + debris_objs, os.path.join(EXPORT_ENV, "CampgroundGround.fbx"), is_armature=False)

fire_objs = build_campfire_pit()
export_fbx_clean(fire_objs, os.path.join(EXPORT_ENV, "CampfirePit.fbx"), is_armature=False)

log_objs = []
# 4 distinct, weathered oak logs sunk naturally into soil (varied lengths/radii/rotations)
log_objs += make_bark_log("Log_1", 0.90, 0.195, (-1.38, 0.96, 0.172), 114, add_pelt=False, seed_idx=1)
log_objs += make_bark_log("Log_2", 0.80, 0.185, (-0.48, 1.18, 0.168), 97,  add_pelt=False, seed_idx=2)
log_objs += make_bark_log("Log_3", 0.82, 0.185, (0.48,  1.20, 0.168), 81,  add_pelt=True,  seed_idx=3)
log_objs += make_bark_log("Log_4", 0.88, 0.195, (1.34,  0.96, 0.172), 66,  add_pelt=True,  seed_idx=4)
export_fbx_clean(log_objs, os.path.join(EXPORT_ENV, "SittingLogs.fbx"), is_armature=False)

fg_objs = build_foreground_props()
export_fbx_clean(fg_objs, os.path.join(EXPORT_ENV, "ForegroundProps.fbx"), is_armature=False)

tree_objs = build_forest_backdrop()
if tree_objs:
    export_fbx_clean(tree_objs, os.path.join(EXPORT_ENV, "ForestBackdrop.fbx"), is_armature=False)

def clean_cloak_skinning(arm_obj, body_mesh, char_idx=0):
    """Strips stray Tripo voxel-skinning arm & leg pulls from Char 2 & Char 4 cloak skirts cleanly."""
    if char_idx not in (2, 4):
        return
    def seg_min_dist(p, segs):
        md = 999.0
        for a, b in segs:
            ab = b - a
            t = max(0.0, min(1.0, (p - a).dot(ab) / max(1e-8, ab.length_squared)))
            md = min(md, (p - (a + ab * t)).length)
        return md

    vgs = {vg.name: vg for vg in body_mesh.vertex_groups}
    vg_hips = vgs.get("Hips")
    vg_spine = vgs.get("Spine")
    if not vg_hips or not vg_spine:
        return

    hips_z = arm_obj.data.bones["Hips"].head_local.z
    hips_x = arm_obj.data.bones["Hips"].head_local.x

    # 1. Strip arm pulls on Char 2 cloak shoulders/sides
    if char_idx == 2:
        for side in ("Left", "Right"):
            arm_names = [b.name for b in arm_obj.data.bones if b.name.startswith(side + "_") and any(k in b.name for k in ("UpperArm", "LowerArm", "Hand", "Thumb", "Index", "Middle", "Ring", "Pinky"))]
            arm_segs = [(arm_obj.data.bones[bn].head_local.copy(), arm_obj.data.bones[bn].tail_local.copy()) for bn in arm_names]
            arm_vg_indices = {vgs[bn].index for bn in arm_names if bn in vgs}
            for v in body_mesh.data.vertices:
                w_arm = sum(g.weight for g in v.groups if g.group in arm_vg_indices)
                if w_arm > 0.02 and seg_min_dist(v.co, arm_segs) > 0.095:
                    for g in list(v.groups):
                        if g.group in arm_vg_indices:
                            vgs[body_mesh.vertex_groups[g.group].name].remove([v.index])
                    t_blend = max(0.0, min(1.0, (v.co.z - hips_z) / 0.22))
                    if t_blend > 0.001:
                        vg_spine.add([v.index], w_arm * t_blend, 'ADD')
                    if t_blend < 0.999:
                        vg_hips.add([v.index], w_arm * (1.0 - t_blend), 'ADD')

    # 2. Strip leg/thigh pulls on rear/outer cloak hems (fixes Char 2 horizontal side wings & Char 4 under-thigh spikes)
    leg_names = [b.name for b in arm_obj.data.bones if any(k in b.name for k in ("UpperLeg", "LowerLeg", "Foot", "Toes"))]
    leg_segs = [(arm_obj.data.bones[bn].head_local.copy(), arm_obj.data.bones[bn].tail_local.copy()) for bn in leg_names]
    leg_vg_indices = {vgs[bn].index for bn in leg_names if bn in vgs}
    for v in body_mesh.data.vertices:
        w_leg = sum(g.weight for g in v.groups if g.group in leg_vg_indices)
        if w_leg <= 0.02:
            continue
        d_leg = seg_min_dist(v.co, leg_segs)
        is_cloak_back = (v.co.x < hips_x - 0.105 and v.co.z > 0.35)
        is_cloak_outer = (d_leg > 0.120 and v.co.x < hips_x + 0.015 and v.co.z > 0.28)
        if is_cloak_back or is_cloak_outer:
            blend = 1.0 if is_cloak_back else max(0.0, min(1.0, (d_leg - 0.115) / 0.025))
            move_w = w_leg * blend
            if move_w > 0.01:
                for g in list(v.groups):
                    if g.group in leg_vg_indices:
                        rem = g.weight * blend
                        new_w = g.weight - rem
                        if new_w <= 0.002:
                            vgs[body_mesh.vertex_groups[g.group].name].remove([v.index])
                        else:
                            vgs[body_mesh.vertex_groups[g.group].name].add([v.index], new_w, 'REPLACE')
                vg_hips.add([v.index], move_w, 'ADD')

    # 3. Sculpt organic asymmetric folds, irregular worn hem & taper outer cape wings neatly behind Log_2 on Char 2
    if char_idx == 2:
        cloak_vs = [v for v in body_mesh.data.vertices if v.co.x < hips_x - 0.045 and v.co.z < hips_z + 0.16]
        if cloak_vs:
            min_cz = min(v.co.z for v in cloak_vs)
            for v in cloak_vs:
                z_rel = max(0.0, 1.0 - (v.co.z - min_cz) / 0.36)
                asym = math.sin(v.co.y * 19.0 + 0.7) * 0.014 + math.cos(v.co.y * 31.0 - v.co.z * 9.0) * 0.008
                v.co.x += asym * z_rel
                if abs(v.co.y) > 0.17:
                    tuck = min(1.0, (abs(v.co.y) - 0.17) / 0.22) * z_rel
                    v.co.y -= math.copysign(0.085 * tuck, v.co.y)
                if v.co.z < min_cz + 0.06:
                    hem_t = 1.0 - (v.co.z - min_cz) / 0.06
                    v.co.z += (0.012 * math.sin(v.co.y * 43.0) + 0.007 * math.cos(v.co.y * 71.0)) * hem_t
            body_mesh.data.update()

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

    head4k, neck_seal = graft_4k_head(idx, arm, body_mesh)
    lids = add_eyelids_on_4k_head(idx, head4k, arm)

    # Apply real-world scale directly to Armature + Meshes so Armature scale is (1,1,1) for clean FBX export!
    zs = [v.co.z for v in body_mesh.data.vertices] + [v.co.z for v in head4k.data.vertices]
    s = cfg["height"] / max(0.01, max(zs) - min(zs))
    bpy.ops.object.select_all(action='DESELECT')
    arm.select_set(True)
    body_mesh.select_set(True)
    head4k.select_set(True)
    neck_seal.select_set(True)
    lids.select_set(True)
    bpy.context.view_layer.objects.active = arm
    arm.scale = (s, s, s)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    bpy.context.view_layer.update()

    # Clean stray arm voxel skinning and drape wide A-pose cloak skirts in real-world meter space
    clean_cloak_skinning(arm, body_mesh, idx)

    # Pose seated & bake SeatedIdle action!
    pose_character_seated(idx, arm, scale_factor=s)

    # Export each character FBX in clean origin pose (at 0,0,0, facing -Y in Blender -> +Z forward in Unity? Wait: export at identity then place in Unity!)
    arm.location = (0, 0, 0)
    arm.rotation_euler = (0, 0, math.radians(-90.0))
    bpy.context.view_layer.update()
    export_fbx_clean([arm, body_mesh, head4k, neck_seal, lids], os.path.join(EXPORT_CHARS, f"Char{idx}.fbx"), is_armature=True)

    # Position in scene for Blender preview verification
    arm.location = cfg["pos"]
    arm.rotation_euler = (0.0, 0.0, math.radians(-90.0 + cfg["yaw_deg"]))
    bpy.context.view_layer.update()
    char_arms[idx] = arm

# Import & export all 7 weapons at 1:1 scale, then place in preview scene!
# In bone_world space (UpperChest/Hips): +X=forward, -X=back, +Y=up, +Z=right, -Z=left.
# Weapon GLBs have +Z along shaft/blade height; rotating X by -90 maps weapon +Z -> bone +Y (UP).
axe = import_weapon("weapon_battleaxe.glb", 0.98, "Weapon_Battleaxe")
export_fbx_clean([axe], os.path.join(EXPORT_WPNS, "Weapon_Battleaxe.fbx"))
# Mounted diagonally on Char1's back (-X), blade pointing up-right-back clear of shoulder/head!
place_weapon_on_bone_world(axe, char_arms[1], "UpperChest", (-0.19, 0.02, 0.04), (-102, 34, 180))

staff = import_weapon("weapon_lantern_staff.glb", 1.98, "Weapon_LanternStaff", pivot_bottom=True, radius_scale=0.62)
# Split recessed lantern glass window faces into an emissive amber sub-material while keeping outer forged iron cage dark
lant_verts = [v.co for v in staff.data.vertices if 1.565 <= v.co.z <= 1.675]
if lant_verts:
    l_cx = sum(c.x for c in lant_verts) / len(lant_verts)
    l_cy = sum(c.y for c in lant_verts) / len(lant_verts)
    glow_mat = bpy.data.materials.new("LanternGlassEmissive")
    glow_mat.use_nodes = True
    g_bsdf = glow_mat.node_tree.nodes.get("Principled BSDF")
    g_bsdf.inputs["Base Color"].default_value = (1.0, 0.72, 0.22, 1.0)
    g_bsdf.inputs["Emission Color"].default_value = (1.0, 0.58, 0.14, 1.0)
    g_bsdf.inputs["Emission Strength"].default_value = 4.5
    g_bsdf.inputs["Roughness"].default_value = 0.28
    staff.data.materials.append(glow_mat)
    glow_slot = len(staff.data.materials) - 1
    for poly in staff.data.polygons:
        c = sum((staff.data.vertices[vi].co for vi in poly.vertices), Vector((0.0, 0.0, 0.0))) / len(poly.vertices)
        if 1.568 <= c.z <= 1.672 and math.hypot(c.x - l_cx, c.y - l_cy) < 0.054:
            poly.material_index = glow_slot
export_fbx_clean([staff], os.path.join(EXPORT_WPNS, "Weapon_LanternStaff.fbx"))
staff.location = (-0.93, 1.06, 0.0)
staff.rotation_euler = (math.radians(2), math.radians(-2), math.radians(-18))

buckler = import_weapon("weapon_buckler_shield.glb", 0.54, "Weapon_BucklerShield", pivot_bottom=True)
export_fbx_clean([buckler], os.path.join(EXPORT_WPNS, "Weapon_BucklerShield.fbx"))
buckler.location = (0.86, 1.02, 0.0)
buckler.rotation_euler = (math.radians(-12), math.radians(16), math.radians(-30))

dagger = import_weapon("weapon_dagger.glb", 0.42, "Weapon_Dagger")
export_fbx_clean([dagger], os.path.join(EXPORT_WPNS, "Weapon_Dagger.fbx"))
# Sheathed upright/slightly angled at Char3's lower back left hip (-X, -Z)
place_weapon_on_bone_world(dagger, char_arms[3], "Hips", (-0.15, -0.02, -0.09), (-95, -18, 90))

quiver = import_weapon("weapon_quiver.glb", 0.62, "Weapon_Quiver")
export_fbx_clean([quiver], os.path.join(EXPORT_WPNS, "Weapon_Quiver.fbx"))
place_weapon_on_bone_world(quiver, char_arms[4], "UpperChest", (-0.18, 0.05, 0.07), (-104, 22, 90))

bow = import_weapon("weapon_bow.glb", 1.18, "Weapon_Bow")
export_fbx_clean([bow], os.path.join(EXPORT_WPNS, "Weapon_Bow.fbx"))
# Tilted slightly backward (-106 X) behind Char4's right shoulder so bow tip sits behind head
place_weapon_on_bone_world(bow, char_arms[4], "UpperChest", (-0.21, 0.03, 0.05), (-108, 28, 75))

sword = import_weapon("weapon_longsword.glb", 0.90, "Weapon_Longsword")
export_fbx_clean([sword], os.path.join(EXPORT_WPNS, "Weapon_Longsword.fbx"))
place_weapon_on_bone_world(sword, char_arms[4], "Hips", (-0.16, -0.03, -0.08), (-100, 36, 90))

# Save exact bone-relative offsets in JSON for Unity scene builder!
def mat_to_unity_pos(v):
    # Blender (x, y, z) -> Unity (-x, z, -y) or standard FBX axis_forward=-Z, axis_up=Y
    return [round(v.x, 4), round(v.y, 4), round(v.z, 4)]

# Lighting & Renders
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
fire_l.color = (1.0, 0.44, 0.12); fire_l.energy = 260.0; fire_l.shadow_soft_size = 0.25
fire_obj = bpy.data.objects.new("FireLight", fire_l)
scene.collection.objects.link(fire_obj)
fire_obj.location = (0.0, 0.0, 0.42)

lant_l = bpy.data.lights.new("LanternLight", type='POINT')
lant_l.color = (1.0, 0.60, 0.18); lant_l.energy = 42.0
lant_obj = bpy.data.objects.new("LanternLight", lant_l)
scene.collection.objects.link(lant_obj)
lant_obj.location = (-1.00, 1.02, 1.66)

rim_l = bpy.data.lights.new("NightRim", type='AREA')
rim_l.color = (0.30, 0.42, 0.72); rim_l.energy = 55.0; rim_l.size = 3.0
rim_obj = bpy.data.objects.new("NightRim", rim_l)
scene.collection.objects.link(rim_obj)
rim_obj.location = (0.0, 4.5, 2.8)
rim_obj.rotation_euler = (Vector((0, 0.8, 0.8)) - rim_obj.location).to_track_quat('-Z', 'Y').to_euler()

cam_d = bpy.data.cameras.new("PreviewCam")
cam_d.lens = 32
cam_o = bpy.data.objects.new("PreviewCam", cam_d)
scene.collection.objects.link(cam_o)
scene.camera = cam_o

# Front Menu View
cam_o.location = Vector((0.0, -3.55, 0.88))
cam_o.rotation_euler = (Vector((0.0, 0.9, 0.72)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_front_v3.png")
bpy.ops.render.render(write_still=True)

# Back View
cam_o.location = Vector((0.0, 3.85, 1.08))
cam_o.rotation_euler = (Vector((0.0, 0.7, 0.70)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
scene.render.filepath = os.path.join(PREVIEWS, "scene_back_v3.png")
bpy.ops.render.render(write_still=True)

# Close-up of Char1 & Char2 open + blink to verify zero artifacts & exact iris coverage!
cam_d.lens = 75
scene.render.resolution_x = 512; scene.render.resolution_y = 512
for idx in (1, 2):
    ch = char_arms[idx].matrix_world @ char_arms[idx].pose.bones["Head"].head
    cam_o.location = Vector((ch.x - 0.04, ch.y - 0.62, ch.z + 0.05))
    cam_o.rotation_euler = (ch + Vector((0, 0, 0.04)) - cam_o.location).to_track_quat('-Z', 'Y').to_euler()
    lids = bpy.data.objects[f"Char{idx}_Eyelids"]
    lids.data.shape_keys.key_blocks["EyeBlink_L"].value = 0.0
    lids.data.shape_keys.key_blocks["EyeBlink_R"].value = 0.0
    scene.render.filepath = os.path.join(PREVIEWS, f"char{idx}_open_v3.png")
    bpy.ops.render.render(write_still=True)
    lids.data.shape_keys.key_blocks["EyeBlink_L"].value = 1.0
    lids.data.shape_keys.key_blocks["EyeBlink_R"].value = 1.0
    scene.render.filepath = os.path.join(PREVIEWS, f"char{idx}_blink_v3.png")
    bpy.ops.render.render(write_still=True)

print("v3 export and previews complete!")
