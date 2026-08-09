# Yepestein Sky — build notes

Minecraft Java Edition **1.21.11** resource pack, generated from the five sky
images in `source-images/`. `README.txt` is the player-facing readme that ships
inside the ZIP; this file covers how it is made.

## Rebuild

```bash
cd tools
python3 build_pack.py ../source-images ../build      # needs numpy + pillow
python3 preview.py                                   # verification renders
cd ../build && zip -r -9 -X ../Yepestein_Sky_1.21.11.zip .
```

## Why the sky is not pure vanilla

A cubemap sky is impossible in vanilla 1.21.11. The overworld sky is drawn by
`assets/minecraft/shaders/core/sky.fsh`, which declares **no texture sampler at
all** — it only outputs `apply_fog(ColorModulator, …)`. Nothing a resource pack
can write will put an image there. 1.21.11's new `environment_attribute`
registry (`visual/sky_color`, `visual/fog_color`, `visual/sunrise_sunset_color`,
…) is datapack-side and only sets colours, not textures.

So the pack ships two things at once: a vanilla layer that works with no mods
(sun, all 8 moon phases, End sky, title panorama) and a full time-of-day
cubemap sky for **Skyboxify** or **Nuit**, via formats both read.

## Face layouts differ between the two engines

Both use a 3×2 sheet, but they do not agree on where the side faces go. Taken
from source — `Utils.TEXTURE_FACES` in Nuit, `SkyPart` in Skyboxify:

| grid slot | Nuit / FabricSkyBoxes | OptiFine / Skyboxify |
|-----------|----------------------|----------------------|
| col 0, row 0 | bottom | bottom |
| col 1, row 0 | top    | top    |
| col 2, row 0 | south  | east   |
| col 0, row 1 | west   | south  |
| col 1, row 1 | north  | west   |
| col 2, row 1 | east   | north  |

`skylib.py` implements both engines' rotation matrices and UV ranges
numerically, so every sheet is re-emitted by sampling world directions rather
than by shuffling tiles. `preview.py` checks the two layouts agree
(≤1.7/255 over the whole sphere).

## Source images

The four intact uploads are already valid Nuit-layout cubemap sheets, with the
sun landing exactly on a cardinal direction:

| file | role | sun |
|------|------|-----|
| `img3.webp` | day | east (yaw 270) |
| `img2.webp` | day | west (yaw 90) |
| `img5.webp` | night | east |
| `img4.webp` | night | west |
| `img1.png` | **arrived as a 3×2 pixel thumbnail** (all ≈`#000001`) | — |

Because the sun is already on the cardinals, the day skies are used unrotated.
`img1` survived only as a colour and is used as the night black point.

Derived layers:
- **night_\*** = dark sheet + 30% of the matching day sheet above the horizon,
  so the zenith is deep navy instead of the dead black the source has there.
- **midnight** = per-pixel minimum of the two night sheets. Each one's horizon
  glow sits where the other is dark, so combining them removes the glow and
  midnight stops looking like a permanent false sunrise.

## Seam healing

The supplied cubemaps have real colour steps across some cube edges (worst
≈18/255 in `img5`). `CubeSampler.sample_healed` projects a direction onto every
face, clamps to each face's border, and weights them so the two faces meeting at
an edge contribute equally there. Both sides then return the same colour.
Measured worst seam step after healing: **1.00/255** — one quantisation step.

Upscaling uses triangular dither to keep the gradients from banding.

## Wordmark

Alex Brush (SIL OFL 1.1, `tools/fonts/OFL.txt`), rendered at 3× supersampling
into a glow plate, then projected onto the sky dome through yaw/pitch — not
pasted flat onto one face. Centred on north, 62° wide × ~22° tall at ~26°
elevation: fits in one default-FOV view, so it is never clipped, and it crosses
face boundaries correctly because it goes through the same direction sampler.
It is a separate additive layer, so the supplied artwork is left untouched.
