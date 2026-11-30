import bpy
import os
import math
from mathutils import Vector, Euler, Matrix

chars_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Characters"
out_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Refs\eye_checks_v2"
os.makedirs(out_dir, exist_ok=True)

def sample_texture_pixel(img, u, v):
    w, h = img.size
    px = int(max(0, min(w - 1, (u % 1.0) * w)))
    py = int(max(0, min(h - 1, (v % 1.0) * h)))
    idx = (py * w + px) * 4
    return (img.pixels[idx], img.pixels[idx+1], img.pixels[idx+2])

def find_eye_centers(mesh_obj, arm_obj):
    # Find albedo texture
    mat = mesh_obj.data.materials[0]
    img = None
    if mat and mat.use_nodes:
        for n in mat.node_tree.nodes:
            if n.type == 'TEX_IMAGE' and n.image:
                # Prefer base color connected image
                for out in n.outputs:
                    for link in out.links:
                        if 'Base Color' in link.to_socket.name or 'Color' in link.to_socket.name:
                            img = n.image
                            break
                if img:
                    break
        if not img:
            for n in mat.node_tree.nodes:
                if n.type == 'TEX_IMAGE' and n.image:
                    img = n.image
                    break

    # Load pixels once into memory for fast lookup
    w, h = img.size if img else (0, 0)
    pix = list(img.pixels[:]) if img else []

    def get_rgb(u, v):
        if not pix:
            return (0.5, 0.5, 0.5)
        px = int(max(0, min(w - 1, (u % 1.0) * w)))
        py = int(max(0, min(h - 1, (v % 1.0) * h)))
        idx = (py * w + px) * 4
        return (pix[idx], pix[idx+1], pix[idx+2])

    # Search around Head bone + eye bones
    l_bone = arm_obj.data.bones["Left_Eye"].head_local
    r_bone = arm_obj.data.bones["Right_Eye"].head_local
    head_bone = arm_obj.data.bones["Head"].head_local
    iod = (l_bone - r_bone).length

    # Compute vertex UVs
    uv_layer = mesh_obj.data.uv_layers.active.data
    vert_uv = {}
    for poly in mesh_obj.data.polygons:
        for li in poly.loop_indices:
            vi = mesh_obj.data.loops[li].vertex_index
            if vi not in vert_uv:
                vert_uv[vi] = uv_layer[li].uv.copy()

    # Sample cheek skin color just below eye
    skin_samples = []
    for vi, v in enumerate(mesh_obj.data.vertices):
        p = v.co
        if p.x > head_bone.x + iod * 0.6 and abs(p.y - l_bone.y) < iod * 0.25 and (l_bone.z - iod * 0.45) < p.z < (l_bone.z - iod * 0.25):
            if vi in vert_uv:
                r, g, b = get_rgb(vert_uv[vi].x, vert_uv[vi].y)
                if r > 0.25 and r > b:
                    skin_samples.append((r, g, b))
    if skin_samples:
        skin_rgb = (
            sum(c[0] for c in skin_samples)/len(skin_samples),
            sum(c[1] for c in skin_samples)/len(skin_samples),
            sum(c[2] for c in skin_samples)/len(skin_samples),
        )
    else:
        skin_rgb = (0.68, 0.52, 0.44)

    # Also find exact dark pupil / bright sclera centroid near each eye bone
    # Note: bone might be above eye by ~0.01..0.025 in 1m units, so search z in [bone.z - 0.035, bone.z + 0.01]
    centers = {}
    for side, bone_p in [("L", l_bone), ("R", r_bone)]:
        best_pts = []
        for vi, v in enumerate(mesh_obj.data.vertices):
            p = v.co
            if p.x > bone_p.x - iod * 0.35 and abs(p.y - bone_p.y) < iod * 0.28 and (bone_p.z - iod * 0.75) < p.z < (bone_p.z + iod * 0.15):
                if vi in vert_uv:
                    r, g, b = get_rgb(vert_uv[vi].x, vert_uv[vi].y)
                    lum = 0.299*r + 0.587*g + 0.114*b
                    sat = max(r,g,b) - min(r,g,b)
                    # Sclera is bright & low saturation; iris/pupil is very dark near center
                    if (lum > 0.58 and sat < 0.12) or (lum < 0.22 and abs(p.y - bone_p.y) < iod * 0.14):
                        best_pts.append((p, lum))
        if best_pts:
            # Find median/center of frontmost eye surface points
            avg = sum((pt[0] for pt in best_pts), Vector((0,0,0))) / len(best_pts)
            # Snap X to frontmost surface near avg.y, avg.z
            front_x = max(
                (v.co.x for v in mesh_obj.data.vertices if abs(v.co.y - avg.y) < iod*0.08 and abs(v.co.z - avg.z) < iod*0.08 and v.co.x > bone_p.x - iod*0.3),
                default=avg.x
            )
            centers[side] = Vector((front_x, avg.y, avg.z))
        else:
            centers[side] = Vector((bone_p.x, bone_p.y, bone_p.z - iod * 0.25))
    return centers["L"], centers["R"], iod, skin_rgb

def build_eyelid_mesh(char_idx, arm_obj, eye_l, eye_r, iod, skin_rgb):
    # Create curved upper eyelid shells for L and R eyes with ShapeKeys: Basis (open/tucked) and EyeBlink_L / EyeBlink_R (closed)
    mesh_data = bpy.data.meshes.new(f"Char{char_idx}_Eyelids")
    lid_obj = bpy.data.objects.new(f"Char{char_idx}_Eyelids", mesh_data)
    bpy.context.scene.collection.objects.link(lid_obj)
    lid_obj.parent = arm_obj
    mod = lid_obj.modifiers.new(name="Armature", type='ARMATURE')
    mod.object = arm_obj

    vg = lid_obj.vertex_groups.new(name="Head")

    # Geometry parameters relative to IOD
    # Eye radius horizontally ~ 0.19 * IOD, vertically ~ 0.11 * IOD
    rx = iod * 0.195  # half-width along Y
    rz_open = iod * 0.085
    depth = iod * 0.095  # curvature depth along X

    cols = 10  # across width
    rows = 5   # top-to-bottom of eyelid

    verts = []
    faces = []
    lash_face_indices = []

    def make_lid_grid(center, is_closed):
        pts = []
        for r in range(rows + 1):
            v_frac = r / rows  # 0 = top hinge, 1 = bottom lash margin
            for c in range(cols + 1):
                u_frac = (c / cols) * 2.0 - 1.0  # -1 .. +1
                # Arch envelope: corners taper down
                arch = math.sqrt(max(0.0, 1.0 - u_frac * u_frac * 0.85))
                y = center.y + u_frac * rx
                if not is_closed:
                    # Open: tucked high and slightly recessed behind upper socket so invisible
                    z_top = center.z + iod * 0.115
                    z_bot = center.z + iod * 0.065 * arch + iod * 0.045 * (1.0 - arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    x_bulge = math.cos(u_frac * math.pi * 0.45) * depth * 0.25
                    x = center.x - iod * 0.06 + x_bulge - v_frac * iod * 0.02
                else:
                    # Closed: sweeps down smoothly over the eyeball curvature
                    z_top = center.z + iod * 0.115
                    z_bot = center.z - iod * 0.075 * arch - iod * 0.01 * (1.0 - arch)
                    z = z_top * (1.0 - v_frac) + z_bot * v_frac
                    # Curved forward over cornea
                    sphere_x = math.sqrt(max(0.0, 1.0 - min(0.99, (u_frac*0.75)**2 + ((v_frac-0.45)*0.75)**2)))
                    x = center.x - iod * 0.045 + sphere_x * iod * 0.065
                pts.append(Vector((x, y, z)))
        return pts

    # Build basis (open)
    pts_l_open = make_lid_grid(eye_l, False)
    pts_r_open = make_lid_grid(eye_r, False)
    verts = pts_l_open + pts_r_open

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

    # Materials: Skin + Dark Lash Rim
    skin_mat = bpy.data.materials.new(f"Char{char_idx}_EyelidSkin")
    skin_mat.use_nodes = True
    bsdf = skin_mat.node_tree.nodes.get("Principled BSDF")
    bsdf.inputs["Base Color"].default_value = (skin_rgb[0]*0.94, skin_rgb[1]*0.90, skin_rgb[2]*0.88, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.65

    lash_mat = bpy.data.materials.new(f"Char{char_idx}_EyelashCrease")
    lash_mat.use_nodes = True
    bsdf2 = lash_mat.node_tree.nodes.get("Principled BSDF")
    bsdf2.inputs["Base Color"].default_value = (0.08, 0.05, 0.04, 1.0)
    bsdf2.inputs["Roughness"].default_value = 0.8

    mesh_data.materials.append(skin_mat)
    mesh_data.materials.append(lash_mat)
    for fi in lash_face_indices:
        mesh_data.polygons[fi].material_index = 1

    # Shape Keys
    lid_obj.shape_key_add(name="Basis", from_mix=False)
    sk_l = lid_obj.shape_key_add(name="EyeBlink_L", from_mix=False)
    pts_l_closed = make_lid_grid(eye_l, True)
    for i, p in enumerate(pts_l_closed):
        sk_l.data[i].co = p

    sk_r = lid_obj.shape_key_add(name="EyeBlink_R", from_mix=False)
    pts_r_closed = make_lid_grid(eye_r, True)
    for i, p in enumerate(pts_r_closed):
        sk_r.data[per_lid + i].co = p

    return lid_obj

for idx in range(1, 5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(chars_dir, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    mesh = next(o for o in bpy.data.objects if o.type == "MESH" and o.name != "Icosphere")
    eye_l, eye_r, iod, skin_rgb = find_eye_centers(mesh, arm)
    print(f"CHAR{idx}: eye_L={tuple(round(x,4) for x in eye_l)} eye_R={tuple(round(x,4) for x in eye_r)} iod={iod:.4f} skin={tuple(round(c,3) for c in skin_rgb)}")
    lid = build_eyelid_mesh(idx, arm, eye_l, eye_r, iod, skin_rgb)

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
    mid_eye = (eye_l + eye_r) * 0.5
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
