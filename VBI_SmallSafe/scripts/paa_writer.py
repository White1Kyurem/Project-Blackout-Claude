"""
Minimal PAA writer (DXT1 / DXT5) in pure numpy – no external converter needed.

Layout follows the format written by BI's ImageToPAA / armake img2paa:

    ushort  type            0xFF01 = DXT1, 0xFF05 = DXT5
    TAGG    "GGATCGVA"      average colour (BGRA, 4 bytes)
    TAGG    "GGATCXAM"      max colour     (BGRA, 4 bytes)
    TAGG    "GGATGALF"      flags (only for textures with real alpha)
    TAGG    "GGATSFFO"      16 x uint32 offsets of the mipmaps
    ushort  palette length  0
    mipmaps                 ushort w, ushort h, uint24 size, DXT data
                            (largest first, down to 4x4, no LZO)
    uint32  0 + ushort 0    terminator

The DXT encoder is a vectorised range-fit encoder (principal axis per block,
inset endpoints, one least-squares refinement).  Quality is comparable to
stb_dxt "normal" mode, which is what armake uses.

Usage as module:
    from paa_writer import write_paa
    write_paa("x_co.paa", rgba_uint8, fmt="DXT1", srgb_mips=True)

Usage from the command line (needs Pillow):
    python paa_writer.py input.png output.paa [DXT1|DXT5] [--normal] [--srgb]
"""
import struct
import numpy as np

DXT1 = 0xFF01
DXT5 = 0xFF05


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _blocks(img):
    """(H, W, C) -> (H/4 * W/4, 16, C), blocks in row-major order."""
    h, w, c = img.shape
    b = img.reshape(h // 4, 4, w // 4, 4, c).transpose(0, 2, 1, 3, 4)
    return b.reshape(-1, 16, c)


def _to565(rgb):
    """float RGB 0..255 (N,3) -> uint16 565 and the expanded 0..255 colour."""
    r = np.clip(np.rint(rgb[:, 0] * 31.0 / 255.0), 0, 31).astype(np.uint16)
    g = np.clip(np.rint(rgb[:, 1] * 63.0 / 255.0), 0, 63).astype(np.uint16)
    b = np.clip(np.rint(rgb[:, 2] * 31.0 / 255.0), 0, 31).astype(np.uint16)
    packed = (r << 11) | (g << 5) | b
    exp = np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)],
                   axis=1).astype(np.float32)
    return packed, exp


def _palette(e0, e1):
    """4-colour palette (N, 4, 3) from expanded endpoints."""
    return np.stack([e0, e1, (2 * e0 + e1) / 3.0, (e0 + 2 * e1) / 3.0], axis=1)


def _assign(px, pal):
    d = ((px[:, :, None, :] - pal[:, None, :, :]) ** 2).sum(-1)   # (N,16,4)
    idx = d.argmin(-1)
    err = np.take_along_axis(d, idx[..., None], -1)[..., 0].sum(-1)
    return idx, err


def _encode_color_blocks(px):
    """px: (N,16,3) float32 0..255 -> (N, 8) uint8 DXT colour blocks (4-colour mode)."""
    n = px.shape[0]
    mean = px.mean(1)
    c = px - mean[:, None, :]
    cov = np.einsum('nki,nkj->nij', c, c)
    axis = np.ones((n, 3), np.float32) / np.sqrt(3.0)
    for _ in range(8):                                   # power iteration
        axis = np.einsum('nij,nj->ni', cov, axis)
        nrm = np.linalg.norm(axis, axis=1, keepdims=True)
        axis = np.where(nrm > 1e-8, axis / np.maximum(nrm, 1e-8), 1.0 / np.sqrt(3.0))
    t = np.einsum('nki,ni->nk', c, axis)
    tmin, tmax = t.min(1), t.max(1)
    inset = (tmax - tmin) / 16.0
    tmin, tmax = tmin + inset, tmax - inset
    e0 = np.clip(mean + axis * tmax[:, None], 0, 255)
    e1 = np.clip(mean + axis * tmin[:, None], 0, 255)

    q0, x0 = _to565(e0)
    q1, x1 = _to565(e1)
    idx, err = _assign(px, _palette(x0, x1))

    # one least-squares refinement of the endpoints for the chosen indices
    wtab = np.array([1.0, 0.0, 2.0 / 3.0, 1.0 / 3.0], np.float32)
    a = wtab[idx]                 # weight of e0
    b = 1.0 - a                   # weight of e1
    aa, bb, ab = (a * a).sum(1), (b * b).sum(1), (a * b).sum(1)
    ax = (a[..., None] * px).sum(1)
    bx = (b[..., None] * px).sum(1)
    det = aa * bb - ab * ab
    ok = np.abs(det) > 1e-6
    sdet = np.where(ok, det, 1.0)
    r0 = np.clip((ax * bb[:, None] - bx * ab[:, None]) / sdet[:, None], 0, 255)
    r1 = np.clip((bx * aa[:, None] - ax * ab[:, None]) / sdet[:, None], 0, 255)
    rq0, rx0 = _to565(r0)
    rq1, rx1 = _to565(r1)
    ridx, rerr = _assign(px, _palette(rx0, rx1))
    better = ok & (rerr < err)
    q0 = np.where(better, rq0, q0)
    q1 = np.where(better, rq1, q1)
    idx = np.where(better[:, None], ridx, idx)

    # 4-colour mode requires c0 > c1
    swap = q0 < q1
    q0, q1 = np.where(swap, q1, q0), np.where(swap, q0, q1)
    remap = np.array([1, 0, 3, 2])
    idx = np.where(swap[:, None], remap[idx], idx)
    idx = np.where((q0 == q1)[:, None], 0, idx)

    bits = (idx.astype(np.uint32) << (2 * np.arange(16, dtype=np.uint32))).sum(1).astype(np.uint32)
    out = np.zeros((n, 8), np.uint8)
    out[:, 0:2] = q0.astype('<u2').view(np.uint8).reshape(n, 2)
    out[:, 2:4] = q1.astype('<u2').view(np.uint8).reshape(n, 2)
    out[:, 4:8] = bits.astype('<u4').view(np.uint8).reshape(n, 4)
    return out


def _encode_alpha_blocks(al):
    """al: (N,16) float 0..255 -> (N, 8) uint8 DXT5 alpha blocks (8-value mode)."""
    n = al.shape[0]
    a0 = np.clip(np.rint(al.max(1)), 0, 255).astype(np.int32)
    a1 = np.clip(np.rint(al.min(1)), 0, 255).astype(np.int32)
    pal = np.stack([a0, a1] + [((8 - i) * a0 + (i - 1) * a1) / 7.0 for i in range(2, 8)], 1)
    idx = np.abs(al[:, :, None] - pal[:, None, :]).argmin(-1)
    idx = np.where((a0 == a1)[:, None], 0, idx)
    bits = (idx.astype(np.uint64) << (3 * np.arange(16, dtype=np.uint64))).sum(1)
    out = np.zeros((n, 8), np.uint8)
    out[:, 0] = a0
    out[:, 1] = a1
    for k in range(6):
        out[:, 2 + k] = ((bits >> np.uint64(8 * k)) & np.uint64(0xFF)).astype(np.uint8)
    return out


def encode_dxt(rgba, fmt):
    """rgba (H,W,4) uint8 -> bytes of DXT1 / DXT5 data."""
    px = _blocks(rgba.astype(np.float32))
    col = _encode_color_blocks(px[:, :, :3])
    if fmt == DXT1:
        return col.tobytes()
    alp = _encode_alpha_blocks(px[:, :, 3])
    return np.concatenate([alp, col], axis=1).tobytes()


# --------------------------------------------------------------------------
# mipmaps
# --------------------------------------------------------------------------
def _srgb_to_lin(x):
    return np.where(x <= 0.04045, x / 12.92, ((x + 0.055) / 1.055) ** 2.4)


def _lin_to_srgb(x):
    x = np.clip(x, 0, 1)
    return np.where(x <= 0.0031308, x * 12.92, 1.055 * np.power(x, 1 / 2.4) - 0.055)


def _half(img, mode):
    """2x2 box downsample of a float image 0..1, (H,W,4)."""
    if mode == 'srgb':
        lin = img.copy()
        lin[..., :3] = _srgb_to_lin(lin[..., :3])
        h = 0.25 * (lin[0::2, 0::2] + lin[1::2, 0::2] + lin[0::2, 1::2] + lin[1::2, 1::2])
        h[..., :3] = _lin_to_srgb(h[..., :3])
        return h
    h = 0.25 * (img[0::2, 0::2] + img[1::2, 0::2] + img[0::2, 1::2] + img[1::2, 1::2])
    if mode == 'normal':
        v = h[..., :3] * 2 - 1
        v /= np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-6)
        h[..., :3] = v * 0.5 + 0.5
    return h


def build_mips(rgba, mode='linear', min_size=4):
    img = rgba.astype(np.float32) / 255.0
    mips = [rgba]
    while min(img.shape[0], img.shape[1]) // 2 >= min_size:
        img = _half(img, mode)
        mips.append(np.clip(np.rint(img * 255.0), 0, 255).astype(np.uint8))
    return mips


# --------------------------------------------------------------------------
# file
# --------------------------------------------------------------------------
def _tagg(name, payload):
    # names are stored reversed, e.g. "AVGC" -> "CGVA"
    return b"GGAT" + name[::-1].encode('ascii') + struct.pack('<I', len(payload)) + payload


def write_paa(path, rgba, fmt="DXT1", mip_mode="linear"):
    """
    rgba     : (H, W, 4) uint8, H and W powers of two >= 4
    fmt      : "DXT1" or "DXT5"
    mip_mode : "linear" | "srgb" (colour textures) | "normal" (renormalised normals)
    """
    ftype = DXT1 if fmt.upper() == "DXT1" else DXT5
    rgba = np.ascontiguousarray(rgba, dtype=np.uint8)
    h, w = rgba.shape[:2]
    assert h % 4 == 0 and w % 4 == 0, "dimensions must be multiples of 4"
    if ftype == DXT1:
        rgba = rgba.copy()
        rgba[..., 3] = 255

    mips = build_mips(rgba, mip_mode)
    avg = rgba.reshape(-1, 4).mean(0).round().astype(np.uint8)
    mx = rgba.reshape(-1, 4).max(0).astype(np.uint8)
    bgra = lambda c: bytes([c[2], c[1], c[0], c[3]])

    head = struct.pack('<H', ftype)
    head += _tagg("AVGC", bgra(avg))
    head += _tagg("MAXC", bgra(mx))
    if ftype == DXT5 and rgba[..., 3].min() < 255:
        head += _tagg("FLAG", struct.pack('<I', 1))      # 1 = interpolated alpha
    offs_pos = len(head) + 12
    head += _tagg("OFFS", bytes(64))
    head += struct.pack('<H', 0)                          # no palette

    body = bytearray()
    offsets = []
    for m in mips:
        data = encode_dxt(m, ftype)
        offsets.append(len(head) + len(body))
        body += struct.pack('<HH', m.shape[1], m.shape[0])
        body += struct.pack('<I', len(data))[:3]
        body += data
    body += b"\x00\x00\x00\x00" + b"\x00\x00"

    head = bytearray(head)
    offs = offsets + [0] * (16 - len(offsets))
    head[offs_pos:offs_pos + 64] = struct.pack('<16I', *offs[:16])
    with open(path, 'wb') as f:
        f.write(head)
        f.write(body)
    return len(head) + len(body), len(mips)


if __name__ == "__main__":
    import sys
    from PIL import Image
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    src, dst = sys.argv[1], sys.argv[2]
    fmt = sys.argv[3] if len(sys.argv) > 3 and not sys.argv[3].startswith('--') else "DXT1"
    mode = "normal" if "--normal" in sys.argv else ("srgb" if "--srgb" in sys.argv else "linear")
    im = np.asarray(Image.open(src).convert("RGBA"))
    size, n = write_paa(dst, im, fmt, mode)
    print(f"{dst}: {fmt}, {im.shape[1]}x{im.shape[0]}, {n} mipmaps, {size} bytes")
