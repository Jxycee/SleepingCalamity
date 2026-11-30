import bpy
import os
import sys
sys.path.append(r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu\Scripts")

# Check Char2_Head4K eye pixel Z in grafted local space
BASE = r"C:\Users\jayce\.gemini\antigravity\scratch\sleeping-calamity-menu"
CHARS_DIR = os.path.join(BASE, "Models", "Characters")
HEADS_DIR = os.path.join(BASE, "Models", "Heads")

import prepare_4k_characters as p4k

for i in range(1, 5):
    lids = bpy.data.objects[f"Char{i}_Eyelids"]
    basis = lids.data.shape_keys.key_blocks["Basis"]
    skl = lids.data.shape_keys.key_blocks["EyeBlink_L"]
    skr = lids.data.shape_keys.key_blocks["EyeBlink_R"]
    print(f"CHAR{i}: Basis Z=[{min(d.co.z for d in basis.data):.4f},{max(d.co.z for d in basis.data):.4f}] val={basis.value}")
    print(f"  BlinkL Z=[{min(d.co.z for d in skl.data):.4f},{max(d.co.z for d in skl.data):.4f}] val={skl.value}")
    print(f"  BlinkR Z=[{min(d.co.z for d in skr.data):.4f},{max(d.co.z for d in skr.data):.4f}] val={skr.value}")
    # Also check how many verts remain on Body above neck_z
    arm = bpy.data.objects[f"Char{i}_Armature"]
    body = bpy.data.objects[f"Char{i}_Body"]
    head_z = arm.data.bones["Head"].head_local.z
    neck_z = arm.data.bones["Neck"].head_local.z
    print(f"  Body max Z={max(v.co.z for v in body.data.vertices):.4f}, HeadZ={head_z:.4f}, NeckZ={neck_z:.4f}")
