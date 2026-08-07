# 2660 Legendary Totem

An animated, aura-wrapped **Totem of Undying** for **Minecraft: Java Edition 1.21.11**.

Vanilla-safe: no mods, no OptiFine, no shaders. Drop the zip in and it works.

![Totem with its aura](preview/hero.png)

| | |
|---|---|
| **Download** | [`dist/2660-Legendary-Totem-v1.0.0-MC1.21.11.zip`](dist/2660-Legendary-Totem-v1.0.0-MC1.21.11.zip) |
| **Game version** | Java Edition 1.21.11 (`pack_format` 75) |
| **Sprite** | 64×64 per frame — 4× vanilla resolution |
| **Animation** | 48 frames at `frametime: 1` → a seamless 2.4 s loop at 20 fps |
| **Size** | ~540 KB |

## Install

1. Minecraft → **Options → Resource Packs → Open Pack Folder**
2. Drop the `.zip` in — **do not unzip it**
3. Move it to the right-hand column and press **Done**

## What it does

Everything is baked into the animation frames, so every player sees the same
effect with no client mods:

- **Energy that flows across the surface** — a travelling light/shade field plus
  a narrow crest that sweeps over the totem, so different areas brighten and
  darken as the loop runs
- **Four emerald energy ribbons** wrapping around the totem, dimming as they
  pass behind it to sell the 3D wrap
- **Glowing edges** — a rim light just inside the silhouette and a tight halo
  hugging it from outside, both riding the same flow
- **Sparks** that crackle in the negative space and along the silhouette itself
- **Floating energy fragments** with fading light trails
- **Tiny drifting leaves** and subtle motes of dust
- **Pinned highlights** on the eyes, crown, chest, hands and base tip, pulsing
  with a four-point sparkle at their peak
- **Soft bloom** over the whole frame
- **Custom sparkle particles** for the burst when the totem saves you

## Design notes

Some decisions worth knowing if you want to tweak it:

- **The aura is emerald/teal on purpose.** A gold aura on a gold totem gives no
  contrast. Cool light against the warm gold body is what makes it pop.
- **Vanilla's `#85400F` does double duty** as both the silhouette border and
  interior shadow. The generator splits the two so the border can go near-black
  for contrast without punching holes through the middle of the totem.
- **The negative space stays dark.** An earlier pass had a wide, hazy halo that
  turned the sprite into a blurry blob. The wide component is deliberately weak;
  the tight rim does the work.
- **The glow is composited premultiplied and un-premultiplied against clamped
  coverage.** Faint glow keeps its true hue at low alpha; only genuinely
  overlapping light saturates to a white-hot core.
- **It still reads at 16×16.** The totem occupies almost the entire vanilla
  sprite, so the aura lives in the free columns either side, in the notches, and
  on the totem itself. Check `preview/gui16_*.png` before changing anything.

## Rebuilding

No dependencies — the generator ships its own PNG encoder.

```bash
python3 tools/build_pack.py    # writes pack/ and dist/*.zip
python3 tools/preview.py       # writes preview/ review sheets
```

| File | Purpose |
|---|---|
| `tools/build_pack.py` | Generates every texture and assembles the zip |
| `tools/pnglib.py` | Minimal dependency-free RGBA8 PNG writer |
| `tools/preview.py` | Renders review sheets over Minecraft-like backdrops |
| `pack/` | The generated pack tree (browsable; regenerated on every build) |
| `dist/` | The installable zip |

Tuning knobs live at the top of `build_pack.py`: `SCALE`, `FRAMES`, `BLOOM_W`,
`PALETTE`, `EMISSIVITY`, `AURA_STOPS`, `RIBBONS` and `GEMS`.

### Keeping the loop seamless

Every animated component must return to its exact starting state after one
cycle, or the wrap from the last frame to the first visibly jumps:

- Particle drift travels a **whole number** of sprite heights per loop
- Sway and fade use **integer** frequencies
- Spark periods **divide** `FRAMES`
- Edge sparks complete a whole number of laps around the silhouette

To verify after a change, compare the wrap-around frame delta against the normal
frame-to-frame range — it must sit inside it:

```bash
python3 - <<'PY'
import sys; sys.path.insert(0, 'tools')
from preview import read_rgba
w, h, px = read_rgba('pack/assets/minecraft/textures/item/totem_of_undying.png')
n = h // w; fsz = w * w * 4
d = lambda a, b: sum(abs(px[a*fsz+i] - px[b*fsz+i]) for i in range(fsz)) / fsz
seq = [d(i, (i+1) % n) for i in range(n)]
print('normal max %.2f | wrap %.2f' % (max(seq[:-1]), seq[-1]))
PY
```

## What the pack touches

```
assets/minecraft/textures/item/totem_of_undying.png (+ .mcmeta)
assets/minecraft/textures/particle/totem_aura_0-7.png
assets/minecraft/particles/totem_of_undying.json
```

Nothing else in the game is changed. The particle override only affects the
totem's own save-you burst — it does not touch the shared `glitter_*` sprites
other particles use.

`pack.mcmeta` declares `pack_format: 75` plus `min_format` / `max_format`
(75–88), so the same zip also loads on later releases without the "made for an
older version" warning.
