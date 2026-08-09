#!/usr/bin/env python3
"""
Builds "Yepestein Sky" - a Minecraft Java Edition 1.21.11 resource pack.

Everything is generated from the five supplied sky images. The four intact
sources are genuine 3x2 cubemap sheets in the FabricSkyBoxes/Nuit face layout
and are used as-is where possible; nothing is substituted with invented art.

Run:  python3 build_pack.py <src_dir> <out_dir>
"""

import json
import os
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import skylib as S

HERE = os.path.dirname(os.path.abspath(__file__))

SKY_FACE = 1024          # px per cube face for the sky sheets
TEXT_FACE = 1536         # px per cube face for the wordmark layer
PANO = 1024              # px per title-screen panorama face

WORDMARK = "Yepestein"
FONT = os.path.join(HERE, "fonts", "AlexBrush-Regular.ttf")

# Wordmark placement on the sky dome (yaw: 0=S, 90=W, 180=N, 270=E)
TEXT_YAW = 180.0         # centred on north, away from the sunrise/sunset glow
TEXT_HALF_W = 31.0       # degrees; ~62 deg total, fits in one default-FOV view
TEXT_PITCH = 26.0        # degrees above the horizon
TEXT_HALF_H = 10.5       # degrees
TEXT_ARC = 2.4           # degrees the centre bows upwards

SEAM_HEAL = 0.05         # cross-face blend width, in half-face units


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------

def to_png(arr, path, mode="RGB"):
    """Quantise float [0,1] -> 8 bit with triangular dither (kills banding)."""
    a = np.clip(np.asarray(arr, dtype=np.float32), 0.0, 1.0) * 255.0
    rng = np.random.default_rng(0xC0FFEE)
    noise = rng.random(a.shape, dtype=np.float32) - rng.random(a.shape, dtype=np.float32)
    if mode == "RGBA":                     # never dither the alpha channel
        noise[..., 3] = 0.0
    a = np.clip(a + noise * 0.5, 0.0, 255.0)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    Image.fromarray(a.round().astype(np.uint8), mode).save(path, optimize=True)
    return path


def resize_sheet(sheet, face):
    """Resize a 3x2 sheet tile-by-tile so faces never bleed across the atlas."""
    n = sheet.shape[1] // 3
    if n == face:
        return sheet
    out = np.zeros((face * 2, face * 3, sheet.shape[2]), dtype=np.float32)
    for r in range(2):
        for c in range(3):
            tile = sheet[r * n:(r + 1) * n, c * n:(c + 1) * n]
            im = Image.fromarray((np.clip(tile, 0, 1) * 255).round().astype(np.uint8))
            im = im.resize((face, face), Image.LANCZOS)
            out[r * face:(r + 1) * face, c * face:(c + 1) * face] = \
                np.asarray(im).astype(np.float32) / 255.0
    return out


def elevation_map(faces, n):
    """sin(elevation) for every texel of a 3x2 sheet, same layout as the sheet."""
    out = np.zeros((n * 2, n * 3), dtype=np.float32)
    for _name, uv, m in faces:
        c, r = S.grid_slot(uv)
        out[r * n:(r + 1) * n, c * n:(c + 1) * n] = S.face_dirs(m, n)[..., 1]
    return out


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def relayout(sheet, src_faces, dst_faces, face, heal=0.0):
    """Re-emit a sheet under a face layout, optionally healing the cube seams.

    The supplied artwork has small colour steps across some cube edges (up to
    ~18/255); healing blends each face with its neighbours right at the border
    so no seam is visible from inside the cube.
    """
    sampler = S.CubeSampler(sheet, src_faces)
    fn = ((lambda _n, dirs: sampler.sample_healed(dirs, heal)) if heal > 0
          else (lambda _n, dirs: sampler.sample(dirs)))
    return S.build_sheet(dst_faces, face, fn)


# --------------------------------------------------------------------------
# the wordmark
# --------------------------------------------------------------------------

def wordmark_billboard(width=4400, ss=3):
    """Render 'Yepestein' as a glowing plate: (h, w, 4) float RGBA."""
    pad = int(width * 0.09)
    target = width - 2 * pad
    probe = ImageDraw.Draw(Image.new("L", (8, 8)))

    # fit the glyph size directly at supersampled resolution
    size = 400 * ss
    for _ in range(60):
        f = ImageFont.truetype(FONT, size)
        bb = probe.textbbox((0, 0), WORDMARK, font=f)
        w = (bb[2] - bb[0]) / ss
        if abs(w - target) < 4:
            break
        size = max(8, int(round(size * target / max(w, 1e-6))))
    f = ImageFont.truetype(FONT, size)
    bb = probe.textbbox((0, 0), WORDMARK, font=f)
    th = int(round((bb[3] - bb[1]) / ss))
    height = th + 2 * pad

    mask = Image.new("L", (width * ss, height * ss), 0)
    ImageDraw.Draw(mask).text((pad * ss - bb[0], pad * ss - bb[1]),
                              WORDMARK, font=f, fill=255)
    mask = mask.resize((width, height), Image.LANCZOS)
    core = np.asarray(mask).astype(np.float32) / 255.0

    # layered bloom
    glow = np.zeros_like(core)
    for radius, weight in ((width * 0.004, 0.55), (width * 0.011, 0.40),
                           (width * 0.030, 0.26), (width * 0.070, 0.14)):
        g = mask.filter(ImageFilter.GaussianBlur(radius))
        glow += np.asarray(g).astype(np.float32) / 255.0 * weight
    glow = np.clip(glow, 0.0, 1.6)

    core_col = np.array([1.00, 0.975, 0.905], dtype=np.float32)   # warm white
    glow_col = np.array([1.00, 0.760, 0.420], dtype=np.float32)   # golden halo

    rgb = core[..., None] * core_col + glow[..., None] * glow_col * 0.42
    rgb = np.clip(rgb, 0.0, 1.0)
    alpha = np.clip(core + glow * 0.42, 0.0, 1.0)
    return np.dstack([rgb, alpha]).astype(np.float32)


def project_wordmark(faces, face, plate):
    """Paint the plate onto the sky dome by yaw/pitch, so it wraps with the sky.

    The half-height follows from the plate's own aspect ratio, with a cos(pitch)
    term for the yaw->angle foreshortening, so the letters keep their shape.
    """
    ph, pw = plate.shape[:2]
    half_h = TEXT_HALF_W * np.cos(np.radians(TEXT_PITCH)) * ph / pw

    def render(_name, dirs):
        d = dirs.reshape(-1, 3)
        yaw = np.degrees(np.arctan2(-d[:, 0], d[:, 2])) % 360.0
        pitch = np.degrees(np.arcsin(np.clip(d[:, 1], -1, 1)))
        dyaw = (yaw - TEXT_YAW + 180.0) % 360.0 - 180.0
        # cos(pitch) keeps letter proportions honest away from the horizon
        u = dyaw / TEXT_HALF_W
        centre = TEXT_PITCH + TEXT_ARC * (1.0 - np.clip(u, -1, 1) ** 2)
        v = (centre - pitch) / half_h
        px = (u * 0.5 + 0.5) * (pw - 1)
        py = (v * 0.5 + 0.5) * (ph - 1)
        inside = (px >= 0) & (px <= pw - 1) & (py >= 0) & (py <= ph - 1)
        out = np.zeros((d.shape[0], 4), dtype=np.float32)
        if inside.any():
            out[inside] = _bilinear2(plate, px[inside], py[inside])
        return out.reshape(face, face, 4)

    return S.build_sheet(faces, face, render)


def _bilinear2(img, x, y):
    h, w = img.shape[:2]
    x0 = np.floor(x).astype(np.int64)
    y0 = np.floor(y).astype(np.int64)
    x1 = np.minimum(x0 + 1, w - 1)
    y1 = np.minimum(y0 + 1, h - 1)
    fx = (x - x0)[:, None]
    fy = (y - y0)[:, None]
    return (img[y0, x0] * (1 - fx) * (1 - fy) + img[y0, x1] * fx * (1 - fy)
            + img[y1, x0] * (1 - fx) * fy + img[y1, x1] * fx * fy)


# --------------------------------------------------------------------------
# vanilla celestial art
# --------------------------------------------------------------------------

def radial(n):
    t = (np.arange(n) + 0.5) / n * 2.0 - 1.0
    yy, xx = np.meshgrid(t, t, indexing="ij")
    return np.sqrt(xx * xx + yy * yy), xx, yy


def make_sun(n=256):
    r, _x, _y = radial(n)
    disc = smoothstep(0.30, 0.245, r)
    corona = np.exp(-((r / 0.46) ** 2.1)) * 0.85
    rays = (0.06 * np.exp(-((r / 0.85) ** 2))
            * (0.5 + 0.5 * np.cos(8 * np.arctan2(_y, _x))))
    inner = np.array([1.0, 0.985, 0.93], dtype=np.float32)
    outer = np.array([1.0, 0.70, 0.30], dtype=np.float32)
    rgb = disc[..., None] * inner + (corona + rays)[..., None] * outer
    a = np.clip(disc + corona * 0.95 + rays, 0, 1)
    return np.dstack([np.clip(rgb, 0, 1), a])


def make_moon(n=128, phase=1.0, waning=False):
    """phase: 0 = new, 1 = full. Lit limb flips between waxing and waning."""
    r, x, y = radial(n)
    disc = smoothstep(0.40, 0.335, r)
    # terminator: an ellipse sweeping across the disc
    k = 1.0 - 2.0 * phase                       # +1 new .. -1 full
    if waning:
        lit = (x * (-1.0)) >= k * np.sqrt(np.maximum(0.0, 0.36 - y * y))
    else:
        lit = x >= k * np.sqrt(np.maximum(0.0, 0.36 - y * y))
    lit = lit.astype(np.float32)
    lit = np.asarray(Image.fromarray((lit * 255).astype(np.uint8))
                     .filter(ImageFilter.GaussianBlur(n * 0.012))).astype(np.float32) / 255.0
    body = disc * lit
    maria = (0.93 + 0.07 * np.cos(6.1 * x + 2.0) * np.cos(5.3 * y - 1.0))
    col = np.array([0.96, 0.965, 1.0], dtype=np.float32)
    rgb = (body * maria)[..., None] * col
    halo = np.exp(-((r / 0.58) ** 2.4)) * 0.30 * max(phase, 0.12)
    rgb = np.clip(rgb + halo[..., None] * np.array([0.62, 0.72, 1.0], dtype=np.float32), 0, 1)
    a = np.clip(body + halo, 0, 1)
    return np.dstack([rgb, a])


def make_loading_logo():
    """Replacement for gui/title/mojangstudios.png (the startup loading screen).

    The vanilla file is a 512x512 white alpha mask holding the wordmark cut in
    two: the top 512x256 is the LEFT half of the logo and the bottom 512x256 the
    RIGHT half; the game blits them side by side into one 1024x256 image.
    Verified by reassembling the vanilla texture, which reads "MOJANG STUDIOS".
    So the art is drawn at 1024x256 and then split the same way.

    Kept white, like vanilla, because the loading overlay tints this texture -
    a coloured version would not survive the tint.
    """
    W, H, ss = 1024, 256, 3
    probe = ImageDraw.Draw(Image.new("L", (8, 8)))
    size = 200 * ss
    for _ in range(60):
        f = ImageFont.truetype(FONT, size)
        bb = probe.textbbox((0, 0), WORDMARK, font=f)
        if abs((bb[2] - bb[0]) / ss - 880) < 4:
            break
        size = max(8, int(round(size * 880 / max((bb[2] - bb[0]) / ss, 1e-6))))
    f = ImageFont.truetype(FONT, size)
    bb = probe.textbbox((0, 0), WORDMARK, font=f)

    mask = Image.new("L", (W * ss, H * ss), 0)
    ImageDraw.Draw(mask).text(
        ((W * ss - (bb[2] - bb[0])) // 2 - bb[0],
         (H * ss - (bb[3] - bb[1])) // 2 - bb[1]), WORDMARK, font=f, fill=255)
    mask = mask.resize((W, H), Image.LANCZOS)

    core = np.asarray(mask).astype(np.float32) / 255.0
    halo = np.asarray(mask.filter(ImageFilter.GaussianBlur(9))).astype(np.float32) / 255.0
    alpha = np.clip(core + halo * 0.30, 0.0, 1.0)
    flat = np.ones((H, W, 3), dtype=np.float32)

    logo = np.dstack([flat, alpha])
    out = np.zeros((512, 512, 4), dtype=np.float32)
    out[0:256, :, :] = logo[:, 0:512]      # top    = left half
    out[256:512, :, :] = logo[:, 512:1024]  # bottom = right half
    return out


def make_end_sky(n=128, tint=(0.30, 0.42, 0.72)):
    rng = np.random.default_rng(7)
    base = np.zeros((n, n), dtype=np.float32)
    for _ in range(190):
        cy, cx = rng.integers(0, n, 2)
        base[cy, cx] = max(base[cy, cx], rng.random() ** 1.6)
    img = Image.fromarray((base * 255).astype(np.uint8))
    stars = np.asarray(img.filter(ImageFilter.GaussianBlur(0.62))).astype(np.float32) / 255.0
    stars = np.clip(stars * 2.6, 0, 1)
    rgb = np.dstack([stars * 0.95, stars * 0.95, stars]) * np.array([1.0, 0.96, 0.92])
    deep = np.array(tint, dtype=np.float32) * 0.11
    return np.clip(rgb + deep, 0, 1)


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(src_dir, out_dir):
    print("== loading sources ==")
    # img1 arrived as a 3x2 pixel thumbnail; its colour is all that survived and
    # it is used as the black point of the night composites.
    night_base = np.asarray(Image.open(os.path.join(src_dir, "img1.png"))
                            .convert("RGB")).astype(np.float32).reshape(-1, 3).mean(0) / 255.0
    print(f"   img1 night base colour: {tuple(np.round(night_base * 255).astype(int))}")

    bright_e = S.load_sheet(os.path.join(src_dir, "img3.webp"))   # sun in the east
    bright_w = S.load_sheet(os.path.join(src_dir, "img2.webp"))   # sun in the west
    dark_e = S.load_sheet(os.path.join(src_dir, "img5.webp"))
    dark_w = S.load_sheet(os.path.join(src_dir, "img4.webp"))
    n0 = bright_e.shape[1] // 3
    print(f"   four cubemap sheets, {n0}px faces")

    print("== composing night skies (no dead-black zenith) ==")
    sinel = elevation_map(S.NUIT_FACES, n0)[..., None]
    above = smoothstep(-0.12, 0.18, sinel)          # 1 above the horizon
    below = 1.0 - 0.30 * smoothstep(0.02, -0.30, sinel)   # calm the bright floor

    def night(dark, bright):
        out = dark * below + 0.30 * bright * above
        return np.clip(np.maximum(out, night_base), 0.0, 1.0)

    night_e = night(dark_e, bright_e)
    night_w = night(dark_w, bright_w)
    # Deep night: the darker of the two night skies at every texel. Each one's
    # horizon glow sits on the side the other keeps dark, so combining them
    # leaves an even, glow-free midnight instead of a permanent false sunrise.
    midnight = np.minimum(night_e, night_w)
    midnight *= 1.0 - 0.45 * smoothstep(0.02, -0.30, sinel)

    layers = [
        ("sky_day_east", bright_e),
        ("sky_day_west", bright_w),
        ("sky_night_west", night_w),
        ("sky_midnight", midnight),
        ("sky_night_east", night_e),
    ]

    print("== rendering the Yepestein wordmark ==")
    plate = wordmark_billboard()
    text_nuit = project_wordmark(S.NUIT_FACES, TEXT_FACE, plate)
    text_of = project_wordmark(S.OPTIFINE_FACES, TEXT_FACE, plate)

    A = os.path.join(out_dir, "assets")
    sky_dir = os.path.join(A, "yepestein", "textures", "sky")
    of_dir = os.path.join(A, "minecraft", "optifine", "sky", "world0")

    print("== writing skybox textures ==")
    os.makedirs(of_dir, exist_ok=True)
    for i, (name, sheet) in enumerate(layers):
        # Heal the cube seams while re-emitting each layout from directions.
        nuit = relayout(sheet, S.NUIT_FACES, S.NUIT_FACES, SKY_FACE, heal=SEAM_HEAL)
        to_png(nuit, os.path.join(sky_dir, f"{name}.png"))
        # OptiFine/Skyboxify order their four side faces differently.
        of = relayout(sheet, S.NUIT_FACES, S.OPTIFINE_FACES, SKY_FACE, heal=SEAM_HEAL)
        to_png(of, os.path.join(of_dir, f"sky{i + 1}.png"))
        print(f"   {name}  ->  nuit + optifine sky{i + 1}")
    to_png(text_nuit, os.path.join(sky_dir, "sky_wordmark.png"), "RGBA")
    to_png(text_of, os.path.join(of_dir, f"sky{len(layers) + 1}.png"), "RGBA")

    # ---- Nuit / FabricSkyBoxes successor -----------------------------------
    print("== writing Nuit skybox definitions ==")
    # Minecraft ticks: 0 sunrise, 6000 noon, 12000 sunset, 18000 midnight.
    # Layer 0 stays fully on as the base, so the stack never thins out and lets
    # the vanilla sky show through; the layers above it fade in and out over it.
    fades = {
        "sky_day_east": None,                                      # always-on base
        "sky_day_west": {5000: 0.0, 7000: 1.0, 22200: 1.0, 23400: 0.0},
        "sky_night_west": {12000: 0.0, 13600: 1.0, 22200: 1.0, 23400: 0.0},
        "sky_midnight": {14200: 0.0, 16000: 1.0, 22200: 1.0, 23400: 0.0},
        "sky_night_east": {19500: 0.0, 21000: 1.0, 22200: 1.0, 23400: 0.0},
    }
    nuit_dir = os.path.join(A, "nuit", "sky")
    os.makedirs(nuit_dir, exist_ok=True)
    overworld = {"dimensions": {"entries": ["minecraft:overworld"]}}
    for i, (name, _sheet) in enumerate(layers):
        props = {"layer": i}
        if fades[name]:
            props["fade"] = {"duration": 24000,
                             "keyFrames": {str(k): v for k, v in sorted(fades[name].items())}}
        doc = {
            "schemaVersion": 1,
            "type": "square-textured",
            "properties": props,
            "conditions": overworld,
            "blend": {"type": "normal"},
            "texture": f"yepestein:textures/sky/{name}.png",
        }
        with open(os.path.join(nuit_dir, f"{i}_{name}.json"), "w") as fh:
            json.dump(doc, fh, indent=2)
    doc = {
        "schemaVersion": 1,
        "type": "square-textured",
        "properties": {
            "layer": 10,
            "fade": {"duration": 24000,
                     "keyFrames": {"0": 1.0, "12000": 1.0, "14000": 0.82, "22000": 0.82}},
        },
        "conditions": overworld,
        "blend": {"type": "add"},
        "texture": "yepestein:textures/sky/sky_wordmark.png",
    }
    with open(os.path.join(nuit_dir, "10_wordmark.json"), "w") as fh:
        json.dump(doc, fh, indent=2)

    # ---- OptiFine / Skyboxify ---------------------------------------------
    # "source=" is MANDATORY, not optional. OptiFine falls back to the sibling
    # skyN.png when it is absent, but Skyboxify's SkyboxParser.parseSourceTexture
    # returns null on a missing source and the whole layer is then discarded --
    # silently, leaving a vanilla sky. "./skyN.png" is the relative form that
    # both engines accept.
    # Clock: 06:00 = tick 0 (sunrise), 12:00 = 6000, 18:00 = 12000, 00:00 = 18000.
    print("== writing OptiFine/Skyboxify sky layers ==")
    of_props = [
        ("sky1", "day, sun in the east", "replace", None),
        ("sky2", "day, sun in the west", "alpha", ("11:00", "13:00", "05:24")),
        ("sky3", "dusk and early night", "alpha", ("18:00", "19:36", "05:24")),
        ("sky4", "deep night", "alpha", ("20:12", "22:00", "05:24")),
        ("sky5", "pre-dawn, glow in the east", "alpha", ("01:30", "03:00", "05:24")),
        ("sky6", "Yepestein wordmark", "add", None),
    ]
    for fname, note, blend, fade in of_props:
        lines = [
            f"# Yepestein Sky - {note}",
            f"source=./{fname}.png",
            f"blend={blend}",
            "rotate=false",
            "speed=0.0",
            "weather=clear rain thunder",
        ]
        if fade:
            lines += [f"startFadeIn={fade[0]}", f"endFadeIn={fade[1]}", f"endFadeOut={fade[2]}"]
        with open(os.path.join(of_dir, f"{fname}.properties"), "w") as fh:
            fh.write("\n".join(lines) + "\n")

    # ---- vanilla celestial bodies -----------------------------------------
    print("== writing vanilla sun / moon / end sky ==")
    env = os.path.join(A, "minecraft", "textures", "environment")
    to_png(make_sun(), os.path.join(env, "celestial", "sun.png"), "RGBA")
    phases = [("full_moon", 1.00, False), ("waning_gibbous", 0.78, True),
              ("third_quarter", 0.50, True), ("waning_crescent", 0.24, True),
              ("new_moon", 0.04, True), ("waxing_crescent", 0.24, False),
              ("first_quarter", 0.50, False), ("waxing_gibbous", 0.78, False)]
    for nm, ph, wan in phases:
        to_png(make_moon(128, ph, wan),
               os.path.join(env, "celestial", "moon", f"{nm}.png"), "RGBA")
    to_png(make_end_sky(), os.path.join(env, "end_sky.png"))
    to_png(make_loading_logo(),
           os.path.join(A, "minecraft", "textures", "gui", "title", "mojangstudios.png"),
           "RGBA")

    # ---- title-screen panorama (pure vanilla, no mods needed) --------------
    print("== rendering title-screen panorama ==")
    pano_sky = S.CubeSampler(resize_sheet(bright_w, SKY_FACE), S.NUIT_FACES)
    pano_txt = S.CubeSampler(text_nuit, S.NUIT_FACES)
    t = (np.arange(PANO) + 0.5) / PANO * 2.0 - 1.0
    vv, uu = np.meshgrid(t, t, indexing="ij")
    one = np.ones_like(uu)
    pano_dirs = [
        np.stack([uu, -vv, -one], -1),   # 0 north
        np.stack([one, -vv, uu], -1),    # 1 east
        np.stack([-uu, -vv, one], -1),   # 2 south
        np.stack([-one, -vv, -uu], -1),  # 3 west
        np.stack([uu, one, -vv], -1),    # 4 up
        np.stack([uu, -one, vv], -1),    # 5 down
    ]
    pano_root = os.path.join(A, "minecraft", "textures", "gui", "title", "background")
    for i, d in enumerate(pano_dirs):
        d = d / np.linalg.norm(d, axis=-1, keepdims=True)
        rgb = pano_sky.sample(d)
        txt = pano_txt.sample(d)
        rgb = np.clip(rgb + txt[..., :3] * txt[..., 3:4] * 0.95, 0, 1)
        to_png(rgb, os.path.join(pano_root, f"panorama_{i}.png"))

    # ---- pack icon: the sunset, looking west --------------------------------
    yaw = np.linspace(90 - 26, 90 + 26, 128)
    pitch = np.linspace(24, -22, 128)
    yy, pp = np.meshgrid(yaw, pitch)
    icon = pano_sky.sample(S.dir_from_yaw_pitch(yy, pp))
    txt = pano_txt.sample(S.dir_from_yaw_pitch(yy, pp))
    icon = np.clip(icon + txt[..., :3] * txt[..., 3:4] * 0.95, 0, 1)
    to_png(icon, os.path.join(out_dir, "pack.png"))

    print("== done ==")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
