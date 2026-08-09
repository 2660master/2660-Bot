"""
Cubemap geometry for Minecraft skybox engines.

Implements, numerically, the exact vertex/UV maths used by:
  * Nuit / FabricSkyBoxes  -- me.flashyreese.mods.nuit.util.Utils
  * Skyboxify / OptiFine   -- btw.lowercase.skyboxify.skybox.SkyPart

Both draw a cube of six quads. The base quad (before the per-face rotation
matrix) is the plane y = -100 with

    (x=-100, z=-100) -> (minU, minV)
    (x=-100, z=+100) -> (minU, maxV)
    (x=+100, z=+100) -> (maxU, maxV)
    (x=+100, z=-100) -> (maxU, minV)

so u grows with x and v grows with z, and the world direction of a texel is
M_face . (x, -100, z).

Minecraft axes: +X east, +Z south, +Y up.
"""

import numpy as np

D2R = np.pi / 180.0


def rx(a):
    c, s = np.cos(a * D2R), np.sin(a * D2R)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]], dtype=np.float64)


def ry(a):
    c, s = np.cos(a * D2R), np.sin(a * D2R)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]], dtype=np.float64)


def rz(a):
    c, s = np.cos(a * D2R), np.sin(a * D2R)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]], dtype=np.float64)


# --- Nuit / FabricSkyBoxes -------------------------------------------------
# Utils.TEXTURE_FACES + MATRIX4F_ROTATED_FACE
# order: 0 bottom, 1 north, 2 south, 3 top, 4 east, 5 west
T3, H = 1.0 / 3.0, 0.5
NUIT_FACES = [
    ("bottom", (0.0, 0.0, T3, H), np.eye(3)),
    ("north", (T3, H, 2 * T3, 1.0), rx(90)),
    ("south", (2 * T3, 0.0, 1.0, H), rx(-90) @ ry(180)),
    ("top", (T3, 0.0, 2 * T3, H), rx(180)),
    ("east", (2 * T3, H, 1.0, 1.0), rz(90) @ ry(-90)),
    ("west", (0.0, H, T3, 1.0), rz(-90) @ ry(90)),
]

# --- Skyboxify / OptiFine --------------------------------------------------
# SkyPart enum: name(rotationMatrix, UV(minU, minV, maxU, maxV))
OPTIFINE_FACES = [
    ("bottom", (0.0, 0.0, T3, H), ry(90)),
    ("top", (T3, 0.0, 2 * T3, H), rx(180) @ ry(-90)),
    ("east", (2 * T3, 0.0, 1.0, H), rx(90) @ rz(90)),
    ("south", (0.0, H, T3, 1.0), rx(90) @ rz(180)),
    ("west", (T3, H, 2 * T3, 1.0), rx(90) @ rz(-90)),
    ("north", (2 * T3, H, 1.0, 1.0), rx(90)),
]


def grid_slot(uv):
    """(col, row) of a UV range in the 3x2 sheet."""
    return int(round(uv[0] * 3)), int(round(uv[1] * 2))


def load_sheet(path, face=None):
    """Load a 3x2 skybox sheet as float RGB in [0,1], normalised to exact 3:2.

    Each grid cell is resampled from its own sub-pixel box, so no face ever
    bleeds into its neighbour in the atlas (a whole-image resize would).
    """
    from PIL import Image

    im = Image.open(path).convert("RGB")
    w, h = im.size
    if face is None:
        face = int(round(min(w / 3.0, h / 2.0)))
    out = Image.new("RGB", (face * 3, face * 2))
    for r in range(2):
        for c in range(3):
            box = (c * w / 3.0, r * h / 2.0, (c + 1) * w / 3.0, (r + 1) * h / 2.0)
            out.paste(im.resize((face, face), Image.LANCZOS, box=box), (c * face, r * face))
    return np.asarray(out).astype(np.float32) / 255.0


def face_dirs(matrix, n):
    """Unit direction of every texel centre of one n x n face."""
    t = (np.arange(n) + 0.5) / n            # texel centres
    x = -100.0 + 200.0 * t                  # u axis
    z = -100.0 + 200.0 * t                  # v axis
    zz, xx = np.meshgrid(z, x, indexing="ij")   # row -> v -> z, col -> u -> x
    base = np.stack([xx, np.full_like(xx, -100.0), zz], axis=-1)
    d = base @ matrix.T
    return d / np.linalg.norm(d, axis=-1, keepdims=True)


class CubeSampler:
    """Samples a 3x2 sheet by world direction, for a given face convention."""

    def __init__(self, sheet, faces):
        h, w = sheet.shape[:2]
        assert w * 2 == h * 3, f"sheet must be 3:2, got {w}x{h}"
        self.n = w // 3
        self.faces = faces
        self.planes = []
        for _name, uv, m in faces:
            c, r = grid_slot(uv)
            tile = sheet[r * self.n:(r + 1) * self.n, c * self.n:(c + 1) * self.n]
            self.planes.append((m, np.ascontiguousarray(tile.astype(np.float32))))

    def sample_healed(self, dirs, margin=0.05):
        """Seam-free sampling.

        Every face is projected for the direction and clamped to its own border;
        weights fall off across `margin` (in half-face units) so that on a shared
        edge the two adjoining faces contribute equally. Both sides therefore
        return the same colour and the seam disappears, without introducing a new
        discontinuity further in. Corners average the three meeting faces.
        """
        shape = dirs.shape[:-1]
        d = dirs.reshape(-1, 3)
        chan = self.planes[0][1].shape[2]
        acc = np.zeros((d.shape[0], chan), dtype=np.float32)
        wsum = np.zeros(d.shape[0], dtype=np.float32)
        for m, tile in self.planes:
            b = d @ m
            with np.errstate(divide="ignore", invalid="ignore"):
                scale = -100.0 / b[:, 1]
            live = (b[:, 1] < -1e-12) & np.isfinite(scale)
            if not live.any():
                continue
            idx = np.flatnonzero(live)
            x = b[idx, 0] * scale[idx]
            z = b[idx, 2] * scale[idx]
            reach = np.maximum(np.abs(x), np.abs(z)) / 100.0
            w = np.clip((1.0 + margin - reach) / (2.0 * margin), 0.0, 1.0)
            hot = w > 0.0
            if not hot.any():
                continue
            idx, x, z, w = idx[hot], x[hot], z[hot], w[hot]
            u = np.clip((np.clip(x, -100, 100) + 100.0) / 200.0 * self.n - 0.5, 0, self.n - 1)
            v = np.clip((np.clip(z, -100, 100) + 100.0) / 200.0 * self.n - 0.5, 0, self.n - 1)
            acc[idx] += _bilinear(tile, u, v) * w[:, None]
            wsum[idx] += w
        out = acc / np.maximum(wsum, 1e-6)[:, None]
        return out.reshape(*shape, chan)

    def sample(self, dirs):
        """dirs: (..., 3) unit vectors -> (..., C) bilinearly sampled colour."""
        shape = dirs.shape[:-1]
        d = dirs.reshape(-1, 3)
        chan = self.planes[0][1].shape[2]
        out = np.zeros((d.shape[0], chan), dtype=np.float32)
        filled = np.zeros(d.shape[0], dtype=bool)
        for m, tile in self.planes:
            b = d @ m                       # inverse rotation = m^T applied on the right
            with np.errstate(divide="ignore", invalid="ignore"):
                scale = -100.0 / b[:, 1]
            hit = (b[:, 1] < -1e-12) & np.isfinite(scale)
            if not hit.any():
                continue
            x = b[hit, 0] * scale[hit]
            z = b[hit, 2] * scale[hit]
            inside = (np.abs(x) <= 100.0 + 1e-6) & (np.abs(z) <= 100.0 + 1e-6)
            idx = np.flatnonzero(hit)[inside]
            idx = idx[~filled[idx]]
            if idx.size == 0:
                continue
            sel = np.isin(np.flatnonzero(hit), idx)
            xs, zs = x[sel], z[sel]
            # texel-centre coordinates
            u = np.clip((xs + 100.0) / 200.0 * self.n - 0.5, 0, self.n - 1)
            v = np.clip((zs + 100.0) / 200.0 * self.n - 0.5, 0, self.n - 1)
            out[idx] = _bilinear(tile, u, v)
            filled[idx] = True
        return out.reshape(*shape, chan)


def _bilinear(tile, u, v):
    n = tile.shape[0]
    u0 = np.floor(u).astype(np.int64)
    v0 = np.floor(v).astype(np.int64)
    u1 = np.minimum(u0 + 1, n - 1)
    v1 = np.minimum(v0 + 1, n - 1)
    fu = (u - u0)[:, None]
    fv = (v - v0)[:, None]
    return (tile[v0, u0] * (1 - fu) * (1 - fv) + tile[v0, u1] * fu * (1 - fv)
            + tile[v1, u0] * (1 - fu) * fv + tile[v1, u1] * fu * fv)


def build_sheet(faces, n, render):
    """render(name, dirs) -> (n, n, C) array; assembles the 3x2 sheet."""
    chan = None
    tiles = {}
    for name, uv, m in faces:
        tile = render(name, face_dirs(m, n))
        chan = tile.shape[2]
        tiles[grid_slot(uv)] = tile
    sheet = np.zeros((n * 2, n * 3, chan), dtype=np.float32)
    for (c, r), tile in tiles.items():
        sheet[r * n:(r + 1) * n, c * n:(c + 1) * n] = tile
    return sheet


def equirect(sampler, w=1600, h=800, yaw_offset=0.0):
    """Equirectangular projection, for visual seam/coverage checks."""
    lon = (np.arange(w) + 0.5) / w * 2 * np.pi - np.pi + yaw_offset
    lat = np.pi / 2 - (np.arange(h) + 0.5) / h * np.pi
    lo, la = np.meshgrid(lon, lat)
    # lon 0 = south (+Z), increasing towards west
    d = np.stack([-np.sin(lo) * np.cos(la), np.sin(la), np.cos(lo) * np.cos(la)], axis=-1)
    return sampler.sample(d)


def dir_from_yaw_pitch(yaw_deg, pitch_deg):
    """yaw: 0 = south(+Z), 90 = west(-X), 180 = north(-Z), 270 = east(+X)."""
    y = np.asarray(yaw_deg, dtype=np.float64) * D2R
    p = np.asarray(pitch_deg, dtype=np.float64) * D2R
    return np.stack([-np.sin(y) * np.cos(p), np.sin(p), np.cos(y) * np.cos(p)], axis=-1)
