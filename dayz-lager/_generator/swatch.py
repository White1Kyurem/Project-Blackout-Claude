"""Render material swatches with simple lighting for visual QA."""
import sys, numpy as np
from PIL import Image
from noise import F


def height_to_normal(hgt, ppm, strength=1.0):
    gy, gx = np.gradient(hgt.astype(np.float64))
    dx = gx * ppm * strength
    dy = -gy * ppm * strength
    n = np.stack([-dx, -dy, np.ones_like(dx)], -1)
    n /= np.linalg.norm(n, axis=-1, keepdims=True)
    return n.astype(F)


def shade(r, ppm):
    n = height_to_normal(r['hgt'], ppm, 1.5)
    L = np.array([-0.45, 0.55, 0.7]); L /= np.linalg.norm(L)
    d = np.clip((n * L).sum(-1), 0, 1)
    V = np.array([0, 0, 1.0]); Hh = (L + V); Hh /= np.linalg.norm(Hh)
    gloss = 1 - r['rough']
    sp = np.clip((n * Hh).sum(-1), 0, 1) ** (2 + gloss * 60) * (0.04 + 0.6 * r['metal']) * gloss * 3
    c = r['col'] ** 2.2
    lit = c * (0.25 + 0.95 * d)[..., None] + sp[..., None]
    return np.clip(lit ** (1 / 2.2), 0, 1)


def sheet(items, path, ppm):
    """items: list of (name, result) ; stacks vertically with lit + albedo side by side"""
    rows = []
    W = max(r['col'].shape[1] for _, r in items)
    for name, r in items:
        a = r['col']
        s = shade(r, ppm)
        row = np.concatenate([a, np.ones((a.shape[0], 6, 3), F), s], 1)
        pad = np.ones((row.shape[0], 2 * W + 6 - row.shape[1], 3), F) if row.shape[1] < 2 * W + 6 else None
        if pad is not None and pad.shape[1] > 0:
            row = np.concatenate([row, pad], 1)
        rows.append(row)
        rows.append(np.ones((6, row.shape[1], 3), F))
    img = np.concatenate(rows, 0)
    Image.fromarray((img * 255).astype(np.uint8)).save(path)
