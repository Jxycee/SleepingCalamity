import bpy, os
from mathutils import Vector

BASE = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu"
CHARS_DIR = os.path.join(BASE, "Models", "Characters")
HEADS_DIR = os.path.join(BASE, "Models", "Heads")

for idx in range(1, 5):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=os.path.join(CHARS_DIR, f"char{idx}_rigged.glb"))
    arm = next(o for o in bpy.data.objects if o.type == "ARMATURE")
    body = next(o for o in arm.children if o.type == "MESH")
    bpy.ops.import_scene.gltf(filepath=os.path.join(HEADS_DIR, f"char{idx}_head_4k.glb"))
    h4 = next(o for o in bpy.context.selected_objects if o.type == "MESH")

    head_z = arm.data.bones["Head"].head_local.z
    l_eye_b = arm.data.bones["Left_Eye"].head_local
    r_eye_b = arm.data.bones["Right_Eye"].head_local
    body_max_z = max(v.co.z for v in body.data.vertices)
    temple_z = head_z + 0.015
    body_head_ys = [v.co.y for v in body.data.vertices if abs(v.co.z - temple_z) < 0.025 and v.co.x > -0.05]
    body_head_w = max(body_head_ys) - min(body_head_ys)

    h4_zs = [v.co.z for v in h4.data.vertices]
    h4_max_z = max(h4_zs)
    h4_temple_z = h4_max_z - (h4_max_z - min(h4_zs)) * 0.24
    h4_ys = [v.co.y for v in h4.data.vertices if abs(v.co.z - h4_temple_z) < 0.04]
    h4_w = max(h4_ys) - min(h4_ys)
    s_w = body_head_w / h4_w

    bpy.ops.object.select_all(action='DESELECT')
    h4.select_set(True)
    bpy.context.view_layer.objects.active = h4
    h4.scale = (s_w, s_w, s_w)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    h4_max_z2 = max(v.co.z for v in h4.data.vertices)
    dz = body_max_z - h4_max_z2
    body_nose_x = max(v.co.x for v in body.data.vertices if abs(v.co.z - l_eye_b.z) < 0.025 and abs(v.co.y) < 0.03)
    h4_nose_x2 = max(v.co.x for v in h4.data.vertices if v.co.z > (h4_max_z2 - 0.14) and abs(v.co.y) < 0.03)
    dx = body_nose_x - h4_nose_x2
    dy = (l_eye_b.y + r_eye_b.y) * 0.5
    h4.location = (dx, dy, dz)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    mat = h4.data.materials[0]
    img = next(n.image for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and any('Base Color' in lk.to_socket.name for o in n.outputs for lk in o.links))
    w, h = img.size
    pix = list(img.pixels[:])
    uv_layer = h4.data.uv_layers.active.data
    vert_uv = {}
    for poly in h4.data.polygons:
        for li in poly.loop_indices:
            vi = h4.data.loops[li].vertex_index
            if vi not in vert_uv:
                vert_uv[vi] = uv_layer[li].uv.copy()

    print(f"CHAR{idx}: body_max_z={body_max_z:.4f} l_eye_b={tuple(round(x,4) for x in l_eye_b)}")
    for side, ey in [("L", l_eye_b.y), ("R", r_eye_b.y)]:
        sclera = []
        for vi, v in enumerate(h4.data.vertices):
            p = v.co
            if p.x > body_nose_x - 0.040 and abs(p.y - ey) < 0.009 and 0.880 < p.z < 0.925:
                uv = vert_uv[vi]
                px = int((uv.x % 1.0)*(w-1)); py = int((uv.y % 1.0)*(h-1))
                r,g,b = pix[(py*w+px)*4:(py*w+px)*4+3]
                lum = 0.3*r + 0.59*g + 0.11*b
                sat = max(r,g,b) - min(r,g,b)
                if lum > 0.50 and sat < 0.15:
                    sclera.append(p)
        if sclera:
            avg = sum(sclera, Vector((0,0,0))) / len(sclera)
            print(f"  Sclera {side}: ({avg.x:.4f}, {avg.y:.4f}, {avg.z:.4f}) n={len(sclera)}")
        else:
            print(f"  Sclera {side}: none")
