import bpy
import os
import math
from mathutils import Vector

chars_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Characters"
out_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Refs\eye_checks_v3"
os.makedirs(out_dir, exist_ok=True)

# Per-character fine offsets relative to Left_Eye/Right_Eye bone head (in 1m GLB units), verified from face renders
# Positive Z = up, Positive Y = character's left
EYE_Z_OFFSET = {
    1: -0.0115,
    2: -0.0105,
    3: -0.0105,
    4: -0.0110,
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
        return (0.45, 0.34, 0.29)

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
    # Sample upper cheek / bridge of nose skin near the eye (excluding bright sclera or dark lashes)
    for vi, v in enumerate(mesh_obj.data.vertices):
        p = v.co
        if p.x > eye_c.x - iod * 0.15 and abs(p.y - eye_c.y) < iod * 0.22 and (eye_c.z - iod * 0.32) < p.z < (eye_c.z - iod * 0.14):
            if vi in vert_uv:
                u, vv = vert_uv[vi].x % 1.0, vert_uv[vi].y % 1.0
                idx = (int(vv * (h - 1)) * w + int(u * (w - 1))) * 4
                r, g, b = pix[idx], pix[idx+1], pix[idx+2]
                if 0.20 < r < 0.85 and r >= g >= b * 0.9:
                    samples.append((r, g, b))
    if not samples:
        return (0.48, 0.36, 0.31)
    return (
        sum(c[0] for c in samples) / len(samples),
        sum(c[1] for c in samples) / len(samples),
        sum(c[2] for c in samples) / len(samples),
    )

def project_to_face(mesh_obj, y, z, fallback_x):
    # Raycast from front (+X) toward -X onto the face mesh
    origin = Vector((fallback_x + 0.12, y, z))
    direction = Vector((-1.0, 0.0, 0.0))
    inv = mesh_obj.matrix_world.inverted()
    hit, loc, norm, _ = mesh_obj.ray_cast(inv @ origin, (inv.to_3x3() @ direction).normalized())
    if hit:
        return mesh_obj.matrix_world @ loc
    return Vector((fallback_x, y, z))

def build_eyelid_mesh(char_idx, mesh_obj, arm_obj):
    l_bone = arm_obj.data.bones["Left_Eye"].head_local
    r_bone = arm_obj.data.bones["Right_Eye"].head_local
    iod = (l_bone - r_bone).length
    dz = EYE_Z_OFFSET[char_idx]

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

    rx = iod * 0.185  # half-width of eye
    cols = 12
    rows = 6

    def make_lid_grid(center, is_closed):
        pts = []
        for r in range(rows + 1):
            v_frac = r / rows
            for c in range(cols + 1):
                u_frac = (c / cols) * 2.0 - 1.0  # -1..1
                # Almond envelope: smoothly pinches top & bottom together at corners!
                corner_taper = max(0.0, 1.0 - (u_frac ** 2))
                arch = math.sqrt(corner_taper)
                y = center.y + u_frac * rx
                z_top = center.z + iod * (0.045 + 0.075 * arch)
                if not is_closed:
                    # Tucked cleanly inside upper eyelid crease (0 thickness at corners, tucked behind mesh)
                    z_bot = z_top - iod * 0.015 * arch
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(mesh_obj, y, z, center.x)
                    # Tuck 2.5mm inside head surface so completely hidden when open
                    pts.append(Vector((surf.x - iod * 0.075, y, z)))
                else:
                    # Closed: almond lid sweeps down to lower lash line (-0.085*iod at center, tapering to corners)
                    z_bot = center.z + iod * (0.025 - 0.115 * arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    surf = project_to_face(mesh_obj, y, z, center.x)
                    # Hug surface cleanly (+0.022*iod ~ 0.8mm in front of eyeball surface)
                    pts.append(Vector((surf.x + iod * 0.025, y, z)))
        return pts

    pts_l_open = make_lid_grid(eye_l, False)
    pts_r_open = make_lid_grid(eye_r, False)
    verts = pts_l_open + pts_r_open

    faces = []
    lash_face_indices = []
    stride = cols + 1
    per_lid = (rows + 1) * (cols + 1)
    for lid_offset in (0, per_lid):
        for r in range(rows):
            for c in range(cols):
                v0 = lid_offset + r * stride + c
                v1 = v0 + 1
                v2 = v0 + stride + 1
                v3 = v0 + stride
                f_idx = len(faces)
                faces.append((v0, v1, v2, v3))
                if r == rows - 1:
                    lash_face_indices.append(f_idx)

    mesh_data.from_pydata(verts, [], faces)
    mesh_data.update()
    vg.add(list(range(len(verts))), 1.0, 'REPLACE')

    # Warm shaded eyelid skin (slightly darker than cheek to match socket ambient occlusion)
    skin_mat = bpy.data.materials.new(f"Char{char_idx}_EyelidSkin")
    skin_mat.use_nodes = True
    bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (skin_rgb[0]*0.74, skin_rgb[1]*0.69, skin_rgb[2]*0.66, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78

    lash_mat = bpy.data.materials.new(f"Char{char_idx}_EyelashCrease")
    lash_mat.use_nodes = True
    bsdf2 = lash_mat.node_tree.nodes.get("Principled BSDF")
    bsdf2.inputs["Base Color"].default_value = (0.06, 0.035, 0.025, 1.0)
    bsdf2.inputs["Roughness"].default_value = 0.85

    mesh_data.materials.append(skin_mat)
    mesh_data.materials.append(lash_mat)
    for fi in lash_face_indices:
        mesh_data.polygons[fi].material_index = 1

    lid_obj.shape_key_add(name="Basis", from_mix=False)
    sk_l = lid_obj.shape_key_add(name="EyeBlink_L", from_mix=False)
    for i, p in enumerate(make_lid_grid(eye_l, True)):
        sk_l.data[i].co = p

    sk_r = lid_obj.shape_key_add(name="EyeBlink_R", from_mix=False)
    for i, p in enumerate(make_lid_grid(eye_r, True)):
        sk_r.data[per_lid + i].co = p

    return lid_obj, (eye_l + eye_r) * 0.5

for idx in range(1, 5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(chars_dir, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.name != "Icosphere")
    lid, mid_eye = build_eyelid_mesh(idx, mesh, arm)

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
    light_obj.location = (mid_eye.x + 0.5, mid_eye.y - 0.15, mid_eye.z + 0.2)
    light_obj.rotation_euler = (mid_eye - light_obj.location).to_track_quat('-Z', 'Y').to_euler()

    cam_data = bpy.data.cameras.new("FaceCam")
    cam_data.lens = 85
    cam_obj = bpy.data.objects.new("FaceCam", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = Vector((mid_eye.x + 0.38, mid_eye.y, mid_eye.z))
    cam_obj.rotation_euler = (mid_eye - cam_obj.location).to_track_quat('-Z', 'Y').to_euler()
    scene.camera = cam_obj

    lid.data.shape_keys.key_blocks["EyeBlink_L"].value = 0.0
    lid.data.shape_keys.key_blocks["EyeBlink_R"].value = 0.0
    scene.render.filepath = os.path.join(out_dir, f"char{idx}_open.png")
    bpy.ops.render.render(write_still=True)

    lid.data.shape_keys.key_blocks["EyeBlink_L"].value = 1.0
    lid.data.shape_keys.key_blocks["EyeBlink_R"].value = 1.0
    scene.render.filepath = os.path.join(out_dir, f"char{idx}_blink.png")
    bpy.ops.render.render(write_still=True)
print("v3 eye checks complete!")
