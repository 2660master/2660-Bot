#!/usr/bin/env python3
"""Verification renders: what the player actually sees, plus layout checks."""
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import skylib as S

PACK = "packbuild"
SKY = f"{PACK}/assets/yepestein/textures/sky"
OF = f"{PACK}/assets/minecraft/optifine/sky/world0"
F = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 22)

LAYERS = [
    ("sky_day_east", None),
    ("sky_day_west", {5000: 0.0, 7000: 1.0, 22200: 1.0, 23400: 0.0}),
    ("sky_night_west", {12000: 0.0, 13600: 1.0, 22200: 1.0, 23400: 0.0}),
    ("sky_midnight", {14200: 0.0, 16000: 1.0, 22200: 1.0, 23400: 0.0}),
    ("sky_night_east", {19500: 0.0, 21000: 1.0, 22200: 1.0, 23400: 0.0}),
]
TEXT_FADE = {0: 1.0, 12000: 1.0, 14000: 0.82, 22000: 0.82}


def alpha_at(kf, t, duration=24000):
    """Mirror of Nuit's Utils.findClosestKeyframes + calculateInterpolatedAlpha."""
    if not kf:
        return 1.0
    keys = sorted(kf)
    lo = max([k for k in keys if k <= t], default=None)
    hi = min([k for k in keys if k > t], default=None)
    if lo is None or hi is None:
        lo, hi = keys[-1], keys[0]
    if kf[lo] == kf[hi] or lo == hi:
        return kf[hi]
    if lo > hi:
        span = duration - lo + hi
        passed = duration - lo + t if t < hi else t - lo
    else:
        span = hi - lo
        passed = t - lo
    return kf[lo] + (passed / span) * (kf[hi] - kf[lo])


def load(path, alpha=False):
    im = Image.open(path)
    im = im.convert("RGBA" if alpha else "RGB")
    return np.asarray(im).astype(np.float32) / 255.0


def composite(samplers, text_sampler, dirs, t):
    out = np.zeros(dirs.shape[:-1] + (3,), dtype=np.float32)
    for (name, kf), smp in zip(LAYERS, samplers):
        a = alpha_at(kf, t)
        if a <= 0.001:
            continue
        out = out * (1 - a) + smp.sample(dirs) * a
    tx = text_sampler.sample(dirs)
    out = np.clip(out + tx[..., :3] * tx[..., 3:4] * alpha_at(TEXT_FADE, t), 0, 1)
    return out


def view_dirs(yaw, pitch, w, h, fov=70.0):
    """Perspective view built from an explicit camera basis.

    yaw matches skylib: 0 = south, 90 = west, 180 = north, 270 = east.
    fov is the vertical field of view, as in Minecraft.
    """
    fwd = S.dir_from_yaw_pitch(np.array(yaw, float), np.array(pitch, float))
    world_up = np.array([0.0, 1.0, 0.0])
    right = np.cross(fwd, world_up)
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)
    t = np.tan(np.radians(fov) / 2)
    sy, sx = np.meshgrid(((np.arange(h) + 0.5) / h * 2 - 1) * -t,
                         ((np.arange(w) + 0.5) / w * 2 - 1) * t * (w / h), indexing="ij")
    d = fwd + right * sx[..., None] + up * sy[..., None]
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


def main():
    samplers = [S.CubeSampler(load(f"{SKY}/{n}.png"), S.NUIT_FACES) for n, _ in LAYERS]
    text = S.CubeSampler(load(f"{SKY}/sky_wordmark.png", True), S.NUIT_FACES)

    # --- 1. Nuit vs OptiFine layout equivalence ---------------------------
    print("Nuit vs OptiFine sheet equivalence (mean abs diff over the sphere):")
    for i, (name, _kf) in enumerate(LAYERS):
        a = S.CubeSampler(load(f"{SKY}/{name}.png"), S.NUIT_FACES)
        b = S.CubeSampler(load(f"{OF}/sky{i + 1}.png"), S.OPTIFINE_FACES)
        ea, eb = S.equirect(a, 900, 450), S.equirect(b, 900, 450)
        print(f"   {name:16s} {np.abs(ea - eb).mean() * 255:.3f}/255  max {np.abs(ea-eb).max()*255:.2f}")
    ta = S.CubeSampler(load(f"{SKY}/sky_wordmark.png", True), S.NUIT_FACES)
    tb = S.CubeSampler(load(f"{OF}/sky6.png", True), S.OPTIFINE_FACES)
    d = np.abs(S.equirect(ta, 900, 450) - S.equirect(tb, 900, 450))
    print(f"   {'wordmark':16s} {d.mean() * 255:.3f}/255  max {d.max()*255:.2f}")

    # --- 2. darkness / black-area audit -----------------------------------
    print("\nSky brightness audit (above-horizon only, 0-255):")
    yy, pp = np.meshgrid(np.arange(0, 360, 3.0), np.arange(2, 88, 3.0))
    up = S.dir_from_yaw_pitch(yy, pp)
    for t, label in [(1000, "morning"), (6000, "noon"), (12000, "sunset"),
                     (15000, "night"), (18000, "midnight"), (22500, "pre-dawn")]:
        c = composite(samplers, text, up, t)
        lum = c.mean(axis=-1) * 255
        print(f"   t={t:5d} {label:9s} min={lum.min():6.2f} mean={lum.mean():6.2f} "
              f"max={lum.max():6.2f}  pure-black texels={(lum < 0.5).mean() * 100:.2f}%")

    # --- 3. player views ---------------------------------------------------
    shots = [(1000, 270, 12, "06:40 sunrise, looking east"),
             (6000, 180, 20, "12:00 noon, looking north"),
             (11800, 90, 10, "17:48 sunset, looking west"),
             (13500, 180, 22, "19:30 dusk, looking north"),
             (18000, 270, 12, "00:00 midnight, looking east"),
             (23000, 180, 24, "05:00 pre-dawn, looking north")]
    W, H = 620, 380
    sheet = Image.new("RGB", (W * 3 + 40, (H + 34) * 2 + 10), (14, 14, 18))
    for i, (t, yaw, pitch, label) in enumerate(shots):
        d = view_dirs(yaw, pitch, W, H)
        img = Image.fromarray((composite(samplers, text, d, t) * 255).astype(np.uint8))
        x, y = (i % 3) * (W + 10) + 10, (i // 3) * (H + 34) + 34
        sheet.paste(img, (x, y))
        ImageDraw.Draw(sheet).text((x, y - 27), label, font=F, fill=(235, 225, 200))
    sheet.save("preview_views.png")
    print("\nwrote preview_views.png", sheet.size)


if __name__ == "__main__":
    sys.exit(main())
