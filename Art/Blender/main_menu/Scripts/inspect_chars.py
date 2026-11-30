import bpy
import os

models_dir = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Models\Characters"
for fname in ["char2_rigged.glb", "char3_rigged.glb", "char4_rigged.glb"]:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    path = os.path.join(models_dir, fname)
    bpy.ops.import_scene.gltf(filepath=path)
    print(f"=== {fname} ===")
    for obj in bpy.data.objects:
        if obj.type == "ARMATURE":
            print(f"  Armature: {obj.name}, bones={len(obj.data.bones)}, loc={tuple(round(x,3) for x in obj.location)}, scale={tuple(round(x,3) for x in obj.scale)}")
            for b in obj.data.bones:
                p = b.parent.name if b.parent else None
                print(f"    Bone: {b.name} (parent={p}) head={tuple(round(x,3) for x in b.head_local)} tail={tuple(round(x,3) for x in b.tail_local)}")
        elif obj.type == "MESH":
            vcount = len(obj.data.vertices)
            fcount = len(obj.data.polygons)
            mats = [m.name for m in obj.data.materials if m]
            xs = [v.co.x for v in obj.data.vertices]
            ys = [v.co.y for v in obj.data.vertices]
            zs = [v.co.z for v in obj.data.vertices]
            print(f"  Mesh: {obj.name}, verts={vcount}, faces={fcount}, mats={mats}")
            print(f"    Bounds X:[{min(xs):.3f},{max(xs):.3f}] Y:[{min(ys):.3f},{max(ys):.3f}] Z:[{min(zs):.3f},{max(zs):.3f}]")
            if obj.data.shape_keys:
                print(f"    ShapeKeys: {[k.name for k in obj.data.shape_keys.key_blocks]}")
            print(f"    UV layers: {[u.name for u in obj.data.uv_layers]}")
