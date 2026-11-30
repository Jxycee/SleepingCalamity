import bpy
import os
import numpy as np

MM_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
REPO_ROOT = os.path.abspath(os.path.join(MM_ROOT, "..", "..", ".."))
TEX_ROOT = os.path.join(REPO_ROOT, "Assets", "SleepingCalamity", "Textures")

GLB_MAP = [
    (os.path.join(MM_ROOT, "Models", "Characters", "char1_rigged.glb"), "Char1"),
    (os.path.join(MM_ROOT, "Models", "Heads", "char1_head_4k.glb"), "Char1"),
    (os.path.join(MM_ROOT, "Models", "Characters", "char2_rigged.glb"), "Char2"),
    (os.path.join(MM_ROOT, "Models", "Heads", "char2_head_4k.glb"), "Char2"),
    (os.path.join(MM_ROOT, "Models", "Characters", "char3_rigged.glb"), "Char3"),
    (os.path.join(MM_ROOT, "Models", "Heads", "char3_head_4k.glb"), "Char3"),
    (os.path.join(MM_ROOT, "Models", "Characters", "char4_rigged.glb"), "Char4"),
    (os.path.join(MM_ROOT, "Models", "Heads", "char4_head_4k.glb"), "Char4"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_battleaxe.glb"), "Weapon_Battleaxe"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_lantern_staff.glb"), "Weapon_LanternStaff"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_buckler_shield.glb"), "Weapon_BucklerShield"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_dagger.glb"), "Weapon_Dagger"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_bow.glb"), "Weapon_Bow"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_quiver.glb"), "Weapon_Quiver"),
    (os.path.join(MM_ROOT, "Models", "Weapons", "weapon_longsword.glb"), "Weapon_Longsword"),
    (os.path.join(MM_ROOT, "Models", "Environment", "env_campfire_pit.glb"), "CampfirePit"),
    (os.path.join(MM_ROOT, "Models", "Environment", "env_sitting_log_pelt.glb"), "SittingLogs"),
    (os.path.join(MM_ROOT, "Models", "Environment", "env_camp_crates_props.glb"), "ForegroundProps"),
    (os.path.join(MM_ROOT, "Models", "Environment", "env_forest_trees.glb"), "ForestBackdrop"),
]


def save_rgba_float_to_png(arr_hwc, out_path):
    h, w, _ = arr_hwc.shape
    img = bpy.data.images.new("_tmp_export", width=w, height=h, alpha=True)
    img.colorspace_settings.name = 'Non-Color'
    img.pixels.foreach_set(arr_hwc.ravel().astype(np.float32))
    img.filepath_raw = out_path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)


def extract_orm_from_glb(glb_path, tex_subfolder):
    if not os.path.exists(glb_path):
        print(f"[SKIP] Missing {glb_path}")
        return
    out_dir = os.path.join(TEX_ROOT, tex_subfolder)
    os.makedirs(out_dir, exist_ok=True)

    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.gltf(filepath=glb_path)

    for img in list(bpy.data.images):
        name = img.name
        if not name.startswith("ORM_"):
            continue
        uuid_part = name[len("ORM_"):].split(".")[0]
        w, h = img.size[0], img.size[1]
        if w <= 0 or h <= 0:
            continue

        buf = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(buf)
        orm = buf.reshape((h, w, 4))

        ao = np.clip(orm[:, :, 0], 0.0, 1.0)
        rough = np.clip(orm[:, :, 1], 0.0, 1.0)
        metal = np.clip(orm[:, :, 2], 0.0, 1.0)
        smooth = np.clip(1.0 - rough, 0.04, 0.94)
        if tex_subfolder == "CampfirePit":
            # Dry soot-baked granite/basalt hearthstones: force roughness 0.86-0.96, zero metal
            smooth = np.clip(smooth * 0.28, 0.04, 0.14)
            metal = metal * 0.05
        elif tex_subfolder in ("SittingLogs", "ForestBackdrop"):
            smooth = np.clip(smooth * 0.45, 0.04, 0.16)
            metal = metal * 0.0

        print(
            f"[ORM] {tex_subfolder}/{uuid_part} ({w}x{h}) "
            f"AO=[{ao.min():.2f},{ao.max():.2f}] "
            f"Smooth=[{smooth.min():.2f},{smooth.mean():.2f},{smooth.max():.2f}] "
            f"Metal=[{metal.min():.2f},{metal.mean():.2f},{metal.max():.2f}]"
        )

        # Unity URP _MetallicGlossMap expects: RGB = Metallic, A = Smoothness
        ms = np.empty((h, w, 4), dtype=np.float32)
        ms[:, :, 0] = metal
        ms[:, :, 1] = metal
        ms[:, :, 2] = metal
        ms[:, :, 3] = smooth
        ms_path = os.path.join(out_dir, f"MetallicSmoothness_{uuid_part}.png")
        save_rgba_float_to_png(ms, ms_path)

        # Unity URP _OcclusionMap expects: G = Ambient Occlusion
        occ = np.empty((h, w, 4), dtype=np.float32)
        occ[:, :, 0] = ao
        occ[:, :, 1] = ao
        occ[:, :, 2] = ao
        occ[:, :, 3] = 1.0
        occ_path = os.path.join(out_dir, f"Occlusion_{uuid_part}.png")
        save_rgba_float_to_png(occ, occ_path)


def generate_tileable_ground_pbr():
    """Creates a crisp 1024x1024 seamless PBR forest dirt/gravel/ash ground texture set."""
    out_dir = os.path.join(TEX_ROOT, "CampgroundGround")
    os.makedirs(out_dir, exist_ok=True)
    n = 1024
    rng = np.random.default_rng(1337)

    # Multi-octave periodic FFT fBm heightfield for 100% tileable crisp gravel & soil
    ky = np.fft.fftfreq(n)[:, None]
    kx = np.fft.fftfreq(n)[None, :]
    freq = np.sqrt(kx * kx + ky * ky)
    phase = rng.uniform(0.0, 2.0 * np.pi, size=(n, n))
    spectrum = np.exp(1j * phase) / np.maximum(freq, 1.0 / n) ** 1.35
    spectrum[0, 0] = 0.0
    h_macro = np.fft.ifft2(spectrum).real
    h_macro = (h_macro - h_macro.min()) / (h_macro.max() - h_macro.min() + 1e-6)

    # Fine grit & pebbles
    phase2 = rng.uniform(0.0, 2.0 * np.pi, size=(n, n))
    spec2 = np.exp(1j * phase2) / np.maximum(freq, 1.0 / n) ** 0.85
    spec2 *= (freq > 0.02)
    h_micro = np.fft.ifft2(spec2).real
    h_micro = (h_micro - h_micro.min()) / (h_micro.max() - h_micro.min() + 1e-6)

    # Scattered sharper gravel pebbles
    pebbles = np.zeros((n, n), dtype=np.float32)
    yy, xx = np.mgrid[0:n, 0:n]
    for _ in range(550):
        cy = rng.integers(0, n)
        cx = rng.integers(0, n)
        rx = rng.uniform(2.5, 7.5)
        ry = rng.uniform(2.0, 6.0)
        dy = np.minimum(np.abs(yy - cy), n - np.abs(yy - cy))
        dx = np.minimum(np.abs(xx - cx), n - np.abs(xx - cx))
        d2 = (dx / rx) ** 2 + (dy / ry) ** 2
        mask = d2 < 1.0
        pebbles[mask] = np.maximum(pebbles[mask], np.sqrt(1.0 - d2[mask]) * rng.uniform(0.45, 0.95))

    height = np.clip(0.55 * h_macro + 0.30 * h_micro + 0.35 * pebbles, 0.0, 1.0)

    # Albedo: dark rich earth, pine mulch, and light granite pebbles
    col = np.empty((n, n, 4), dtype=np.float32)
    col[:, :, 0] = np.clip(0.065 + 0.08 * h_macro + 0.11 * pebbles + 0.03 * h_micro, 0.0, 1.0)
    col[:, :, 1] = np.clip(0.052 + 0.06 * h_macro + 0.095 * pebbles + 0.025 * h_micro, 0.0, 1.0)
    col[:, :, 2] = np.clip(0.042 + 0.045 * h_macro + 0.085 * pebbles + 0.02 * h_micro, 0.0, 1.0)
    col[:, :, 3] = 1.0
    # Encode as sRGB image properly
    img_c = bpy.data.images.new("_tmp_col", width=n, height=n, alpha=True)
    img_c.colorspace_settings.name = 'sRGB'
    img_c.pixels.foreach_set(col.ravel().astype(np.float32))
    img_c.filepath_raw = os.path.join(out_dir, "Ground_Color.png")
    img_c.file_format = 'PNG'
    img_c.save()
    bpy.data.images.remove(img_c)

    # Sobel / central-difference NormalGL map
    gx = (np.roll(height, -1, axis=1) - np.roll(height, 1, axis=1)) * 4.5
    gy = (np.roll(height, -1, axis=0) - np.roll(height, 1, axis=0)) * 4.5
    nx = -gx
    ny = -gy
    nz = np.ones_like(height)
    inv_len = 1.0 / np.sqrt(nx * nx + ny * ny + nz * nz)
    nrm = np.empty((n, n, 4), dtype=np.float32)
    nrm[:, :, 0] = nx * inv_len * 0.5 + 0.5
    nrm[:, :, 1] = ny * inv_len * 0.5 + 0.5
    nrm[:, :, 2] = nz * inv_len * 0.5 + 0.5
    nrm[:, :, 3] = 1.0
    save_rgba_float_to_png(nrm, os.path.join(out_dir, "Ground_NormalGL.png"))

    # MetallicSmoothness (damp soil/pebbles slightly reflective to firelight)
    ms = np.zeros((n, n, 4), dtype=np.float32)
    ms[:, :, 3] = np.clip(0.14 + 0.26 * pebbles + 0.12 * (1.0 - h_macro), 0.08, 0.52)
    save_rgba_float_to_png(ms, os.path.join(out_dir, "Ground_MetallicSmoothness.png"))

    # AO
    ao = np.clip(0.55 + 0.45 * height, 0.35, 1.0)
    occ = np.empty((n, n, 4), dtype=np.float32)
    occ[:, :, 0] = ao
    occ[:, :, 1] = ao
    occ[:, :, 2] = ao
    occ[:, :, 3] = 1.0
    save_rgba_float_to_png(occ, os.path.join(out_dir, "Ground_Occlusion.png"))
    print("[Ground] Generated 1024x1024 seamless PBR ground textures.")


def generate_tileable_bark_and_pelt_pbr():
    """Creates 1024x1024 seamless PBR dark oak bark and weathered fur pelt textures."""
    out_dir = os.path.join(TEX_ROOT, "SittingLogs")
    os.makedirs(out_dir, exist_ok=True)
    n = 1024
    rng = np.random.default_rng(707)

    # Bark: anisotropic vertical fissures along V (height) + fine horizontal flaking
    ky = np.fft.fftfreq(n)[:, None] * 0.25  # stretch along vertical
    kx = np.fft.fftfreq(n)[None, :] * 1.45  # tight ridges around circumference
    freq = np.sqrt(kx * kx + ky * ky)
    phase = rng.uniform(0.0, 2.0 * np.pi, size=(n, n))
    spec = np.exp(1j * phase) / np.maximum(freq, 1.0 / n) ** 1.35
    spec[0, 0] = 0.0
    ridge = np.fft.ifft2(spec).real
    ridge = (ridge - ridge.min()) / (ridge.max() - ridge.min() + 1e-6)
    # Sharp deep bark crevices via ridged multifractal abs fold
    fissure = 1.0 - np.abs(ridge * 2.0 - 1.0)
    fissure = fissure ** 1.45

    ky2 = np.fft.fftfreq(n)[:, None]
    kx2 = np.fft.fftfreq(n)[None, :]
    f2 = np.sqrt(kx2 * kx2 + ky2 * ky2)
    detail = np.fft.ifft2(np.exp(1j * rng.uniform(0, 2*np.pi, (n, n))) / np.maximum(f2, 1.0 / n) ** 0.9).real
    detail = (detail - detail.min()) / (detail.max() - detail.min() + 1e-6)

    bh = np.clip(0.75 * fissure + 0.25 * detail, 0.0, 1.0)
    bcol = np.empty((n, n, 4), dtype=np.float32)
    moss = np.clip((detail - 0.62) * 3.0, 0.0, 1.0) * 0.45
    bcol[:, :, 0] = np.clip(0.045 + 0.095 * bh - 0.02 * moss, 0.0, 1.0)
    bcol[:, :, 1] = np.clip(0.032 + 0.068 * bh + 0.035 * moss, 0.0, 1.0)
    bcol[:, :, 2] = np.clip(0.024 + 0.048 * bh - 0.01 * moss, 0.0, 1.0)
    bcol[:, :, 3] = 1.0
    img_b = bpy.data.images.new("_tmp_bcol", width=n, height=n, alpha=True)
    img_b.colorspace_settings.name = 'sRGB'
    img_b.pixels.foreach_set(bcol.ravel().astype(np.float32))
    img_b.filepath_raw = os.path.join(out_dir, "Bark_Color.png")
    img_b.file_format = 'PNG'
    img_b.save()
    bpy.data.images.remove(img_b)

    gx = (np.roll(bh, -1, axis=1) - np.roll(bh, 1, axis=1)) * 6.5
    gy = (np.roll(bh, -1, axis=0) - np.roll(bh, 1, axis=0)) * 6.5
    inv_len = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    bnrm = np.empty((n, n, 4), dtype=np.float32)
    bnrm[:, :, 0] = (-gx) * inv_len * 0.5 + 0.5
    bnrm[:, :, 1] = (-gy) * inv_len * 0.5 + 0.5
    bnrm[:, :, 2] = inv_len * 0.5 + 0.5
    bnrm[:, :, 3] = 1.0
    save_rgba_float_to_png(bnrm, os.path.join(out_dir, "Bark_NormalGL.png"))

    bms = np.zeros((n, n, 4), dtype=np.float32)
    bms[:, :, 3] = np.clip(0.06 + 0.20 * bh, 0.05, 0.30)
    save_rgba_float_to_png(bms, os.path.join(out_dir, "Bark_MetallicSmoothness.png"))

    bao = np.clip(0.30 + 0.70 * bh, 0.25, 1.0)
    bocc = np.empty((n, n, 4), dtype=np.float32)
    bocc[:, :, 0] = bao; bocc[:, :, 1] = bao; bocc[:, :, 2] = bao; bocc[:, :, 3] = 1.0
    save_rgba_float_to_png(bocc, os.path.join(out_dir, "Bark_Occlusion.png"))

    # Fur Pelt: directional clumped strands
    ky_p = np.fft.fftfreq(n)[:, None] * 0.18
    kx_p = np.fft.fftfreq(n)[None, :] * 2.2
    fp = np.sqrt(kx_p * kx_p + ky_p * ky_p)
    fur = np.fft.ifft2(np.exp(1j * rng.uniform(0, 2*np.pi, (n, n))) / np.maximum(fp, 1.0 / n) ** 1.15).real
    fur = (fur - fur.min()) / (fur.max() - fur.min() + 1e-6)
    pcol = np.empty((n, n, 4), dtype=np.float32)
    pcol[:, :, 0] = np.clip(0.11 + 0.16 * fur, 0.0, 1.0)
    pcol[:, :, 1] = np.clip(0.075 + 0.11 * fur, 0.0, 1.0)
    pcol[:, :, 2] = np.clip(0.050 + 0.075 * fur, 0.0, 1.0)
    pcol[:, :, 3] = 1.0
    img_p = bpy.data.images.new("_tmp_pcol", width=n, height=n, alpha=True)
    img_p.colorspace_settings.name = 'sRGB'
    img_p.pixels.foreach_set(pcol.ravel().astype(np.float32))
    img_p.filepath_raw = os.path.join(out_dir, "Pelt_Color.png")
    img_p.file_format = 'PNG'
    img_p.save()
    bpy.data.images.remove(img_p)

    pgx = (np.roll(fur, -1, axis=1) - np.roll(fur, 1, axis=1)) * 5.0
    pgy = (np.roll(fur, -1, axis=0) - np.roll(fur, 1, axis=0)) * 5.0
    pinv = 1.0 / np.sqrt(pgx * pgx + pgy * pgy + 1.0)
    pnrm = np.empty((n, n, 4), dtype=np.float32)
    pnrm[:, :, 0] = (-pgx) * pinv * 0.5 + 0.5
    pnrm[:, :, 1] = (-pgy) * pinv * 0.5 + 0.5
    pnrm[:, :, 2] = pinv * 0.5 + 0.5
    pnrm[:, :, 3] = 1.0
    save_rgba_float_to_png(pnrm, os.path.join(out_dir, "Pelt_NormalGL.png"))
    print("[Logs] Generated 1024x1024 seamless PBR bark & fur pelt textures.")


def generate_vfx_and_detail_maps():
    """Generates feathered 4x4 flame tongue flipbook, soft bokeh ember sprite, and character micro-detail normal."""
    vfx_dir = os.path.join(TEX_ROOT, "VFX")
    os.makedirs(vfx_dir, exist_ok=True)
    char_tex_dir = os.path.join(TEX_ROOT, "Characters")
    os.makedirs(char_tex_dir, exist_ok=True)

    # 1. FlameFlipbook_4x4.png (1024x1024, 4x4 grid of 256x256 organic flickering flame tongues)
    grid = 4
    tile = 256
    atlas_sz = grid * tile
    atlas = np.zeros((atlas_sz, atlas_sz, 4), dtype=np.float32)

    rng = np.random.default_rng(404)
    ky = np.fft.fftfreq(tile)[:, None]
    kx = np.fft.fftfreq(tile)[None, :]
    freq = np.sqrt((kx * 1.45) ** 2 + (ky * 0.52) ** 2)

    yy, xx = np.mgrid[0:tile, 0:tile].astype(np.float32)
    u = (xx + 0.5) / tile  # 0..1 across width
    v = (yy + 0.5) / tile  # 0..1 bottom->top (Blender image row 0 is bottom)
    dx = (u - 0.5) * 2.0   # -1..1

    for idx in range(grid * grid):
        row = idx // grid
        col = idx % grid
        # Multi-frequency vertical flame noise scrolled by frame index
        phase = rng.uniform(0.0, 2.0 * np.pi, size=(tile, tile))
        shift = (idx / float(grid * grid)) * 2.0 * np.pi
        spec = np.exp(1j * (phase - ky * 18.0 * shift)) / np.maximum(freq, 1.0 / tile) ** 1.45
        spec[0, 0] = 0.0
        turb = np.fft.ifft2(spec).real
        turb = (turb - turb.min()) / (turb.max() - turb.min() + 1e-6)

        # Fine wispy detail
        phase2 = rng.uniform(0.0, 2.0 * np.pi, size=(tile, tile))
        spec2 = np.exp(1j * (phase2 - ky * 36.0 * shift)) / np.maximum(freq, 1.0 / tile) ** 1.05
        spec2 *= (freq > 0.025)
        wisp = np.fft.ifft2(spec2).real
        wisp = (wisp - wisp.min()) / (wisp.max() - wisp.min() + 1e-6)

        # Flame silhouette: broad hot base at v~0.20, tapering ragged licking tongues toward v~0.88
        sway = (turb - 0.5) * (0.28 + 0.45 * v) + (wisp - 0.5) * 0.16
        half_w = np.clip(0.56 * (1.0 - v * 0.78) * np.sqrt(np.clip(v / 0.14, 0.0, 1.0)), 0.04, 0.58)
        dist_x = np.abs(dx - sway) / np.maximum(half_w, 0.05)

        # Strict soft border envelope so alpha is identically 0.0 at every edge of the 256x256 tile
        edge_x = np.clip(1.0 - (np.abs(dx) / 0.88) ** 4.0, 0.0, 1.0)
        edge_bot = np.clip((v - 0.04) / 0.13, 0.0, 1.0)
        edge_top = np.clip((0.92 - v) / 0.28, 0.0, 1.0)
        envelope = edge_x * edge_bot * edge_top

        body = np.clip(1.0 - dist_x ** 1.85, 0.0, 1.0)
        carve = np.clip(body * (0.65 + 0.75 * turb) + (wisp - 0.35) * 0.28 * v, 0.0, 1.0)
        alpha = np.clip((carve - 0.16) / 0.68, 0.0, 1.0) ** 1.35 * envelope

        # Temperature ramp: intense white-gold incandescent core at base -> rich amber-orange mid -> deep crimson tip
        heat = np.clip(alpha * (1.28 - 0.56 * v) + 0.35 * (1.0 - dist_x) * (1.0 - v * 0.85), 0.0, 1.0)
        r = np.clip(0.98 + 0.60 * heat, 0.0, 1.0)
        g = np.clip(0.28 + 0.72 * (heat ** 1.25), 0.0, 1.0)
        b = np.clip(0.06 + 0.76 * (heat ** 2.4), 0.0, 1.0)

        y0 = row * tile
        x0 = col * tile
        atlas[y0:y0 + tile, x0:x0 + tile, 0] = r
        atlas[y0:y0 + tile, x0:x0 + tile, 1] = g
        atlas[y0:y0 + tile, x0:x0 + tile, 2] = b
        atlas[y0:y0 + tile, x0:x0 + tile, 3] = alpha

    img_f = bpy.data.images.new("_tmp_flame", width=atlas_sz, height=atlas_sz, alpha=True)
    img_f.colorspace_settings.name = 'sRGB'
    img_f.pixels.foreach_set(atlas.ravel().astype(np.float32))
    img_f.filepath_raw = os.path.join(vfx_dir, "FlameFlipbook_4x4.png")
    img_f.file_format = 'PNG'
    img_f.save()
    bpy.data.images.remove(img_f)

    # 2. SoftBokehEmber.png (64x64 circular crisp glowing spark orb)
    es = 64
    ey, ex = np.mgrid[0:es, 0:es].astype(np.float32)
    r_eb = np.sqrt(((ex + 0.5) / es - 0.5) ** 2 + ((ey + 0.5) / es - 0.5) ** 2) * 2.0
    halo = np.clip(1.0 - r_eb / 0.94, 0.0, 1.0) ** 2.4
    core = np.clip(1.0 - r_eb / 0.42, 0.0, 1.0) ** 1.6
    eb = np.zeros((es, es, 4), dtype=np.float32)
    eb[:, :, 0] = 1.0
    eb[:, :, 1] = np.clip(0.45 + 0.55 * core, 0.0, 1.0)
    eb[:, :, 2] = np.clip(0.10 + 0.72 * (core ** 2.0), 0.0, 1.0)
    eb[:, :, 3] = np.clip(halo * 0.72 + core * 0.90, 0.0, 1.0)
    eb[r_eb >= 0.94, 3] = 0.0

    img_e = bpy.data.images.new("_tmp_ember", width=es, height=es, alpha=True)
    img_e.colorspace_settings.name = 'sRGB'
    img_e.pixels.foreach_set(eb.ravel().astype(np.float32))
    img_e.filepath_raw = os.path.join(vfx_dir, "SoftBokehEmber.png")
    img_e.file_format = 'PNG'
    img_e.save()
    bpy.data.images.remove(img_e)

    # 3. MicroDetail_NormalGL.png (512x512 seamless fine skin-pore / cloth micro-normal)
    mn = 512
    ky_m = np.fft.fftfreq(mn)[:, None]
    kx_m = np.fft.fftfreq(mn)[None, :]
    fm = np.sqrt(kx_m * kx_m + ky_m * ky_m)
    rng_m = np.random.default_rng(909)
    spec_m = np.exp(1j * rng_m.uniform(0.0, 2.0 * np.pi, (mn, mn))) / np.maximum(fm, 1.0 / mn) ** 0.78
    spec_m *= (fm > 0.015) & (fm < 0.36)
    mh = np.fft.ifft2(spec_m).real
    mh = (mh - mh.min()) / (mh.max() - mh.min() + 1e-6)
    mgx = (np.roll(mh, -1, axis=1) - np.roll(mh, 1, axis=1)) * 2.2
    mgy = (np.roll(mh, -1, axis=0) - np.roll(mh, 1, axis=0)) * 2.2
    minv = 1.0 / np.sqrt(mgx * mgx + mgy * mgy + 1.0)
    mnrm = np.empty((mn, mn, 4), dtype=np.float32)
    mnrm[:, :, 0] = (-mgx) * minv * 0.5 + 0.5
    mnrm[:, :, 1] = (-mgy) * minv * 0.5 + 0.5
    mnrm[:, :, 2] = minv * 0.5 + 0.5
    mnrm[:, :, 3] = 1.0
    save_rgba_float_to_png(mnrm, os.path.join(char_tex_dir, "MicroDetail_NormalGL.png"))

    # 4. FracturedRock_DetailNormalGL.png (512x512 crisp angular granite fracture micro-normal for dry hearthstones)
    pit_dir = os.path.join(TEX_ROOT, "CampfirePit")
    os.makedirs(pit_dir, exist_ok=True)
    rn = 512
    ky_r = np.fft.fftfreq(rn)[:, None]
    kx_r = np.fft.fftfreq(rn)[None, :]
    fr = np.sqrt(kx_r * kx_r + ky_r * ky_r)
    rng_r = np.random.default_rng(707)
    spec_r = np.exp(1j * rng_r.uniform(0.0, 2.0 * np.pi, (rn, rn))) / np.maximum(fr, 1.0 / rn) ** 1.05
    spec_r *= (fr > 0.008) & (fr < 0.42)
    rh = np.fft.ifft2(spec_r).real
    rh = (rh - rh.min()) / (rh.max() - rh.min() + 1e-6)
    # Sharpen ridge crevices & flat stone cleavage facets
    yy_r, xx_r = np.mgrid[0:rn, 0:rn].astype(np.float32)
    pts_x = rng_r.uniform(0, rn, 48)
    pts_y = rng_r.uniform(0, rn, 48)
    min_d = np.full((rn, rn), 1e9, dtype=np.float32)
    sec_d = np.full((rn, rn), 1e9, dtype=np.float32)
    for px, py in zip(pts_x, pts_y):
        dx_r = np.minimum(np.abs(xx_r - px), rn - np.abs(xx_r - px))
        dy_r = np.minimum(np.abs(yy_r - py), rn - np.abs(yy_r - py))
        d_r = np.sqrt(dx_r * dx_r + dy_r * dy_r)
        sec_d = np.minimum(sec_d, np.maximum(min_d, d_r))
        min_d = np.minimum(min_d, d_r)
    crack_val = np.clip((sec_d - min_d) / 14.0, 0.0, 1.0)
    rock_h = rh * 0.58 + np.sqrt(crack_val) * 0.42
    rgx = (np.roll(rock_h, -1, axis=1) - np.roll(rock_h, 1, axis=1)) * 4.8
    rgy = (np.roll(rock_h, -1, axis=0) - np.roll(rock_h, 1, axis=0)) * 4.8
    rinv = 1.0 / np.sqrt(rgx * rgx + rgy * rgy + 1.0)
    rnrm = np.empty((rn, rn, 4), dtype=np.float32)
    rnrm[:, :, 0] = (-rgx) * rinv * 0.5 + 0.5
    rnrm[:, :, 1] = (-rgy) * rinv * 0.5 + 0.5
    rnrm[:, :, 2] = rinv * 0.5 + 0.5
    rnrm[:, :, 3] = 1.0
    save_rgba_float_to_png(rnrm, os.path.join(pit_dir, "FracturedRock_DetailNormalGL.png"))
    print("[VFX/Detail] Generated FlameFlipbook_4x4.png, SoftBokehEmber.png, MicroDetail_NormalGL.png, FracturedRock_DetailNormalGL.png.")


for glb, sub in GLB_MAP:
    extract_orm_from_glb(glb, sub)

generate_tileable_ground_pbr()
generate_tileable_bark_and_pelt_pbr()
generate_vfx_and_detail_maps()
print("PBR extraction complete!")
