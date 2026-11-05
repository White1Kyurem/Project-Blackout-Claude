"""Model B: Blechlager - steel vertical sheet rack sized for 1.1 x 1.1 m corrugated sheets (stored upright)."""
import numpy as np
from framework import *

# ---- key dimensions (metres)
SHEET = 1.10          # sheet size (square)
SHEET_T = 0.03        # assumed corrugation envelope (peak to peak)
T = 0.04              # tube section
SLOT = 0.30           # clear slot width
NSLOT = 4
CLEAR_Y = 1.24        # clear depth between front and back legs
SUPPORT_Z = 0.145     # top of the timber battens (sheets stand on these)
LEG_TOP = 1.34        # underside of the top bars -> clear height 1.195
PER_SLOT = 5          # proxy positions per slot
PROXY_STEP = 0.05

PITCH = SLOT + T
XF = [(-NSLOT / 2 + i) * PITCH for i in range(NSLOT + 1)]   # divider centres
YL = CLEAR_Y / 2 + T / 2                                   # leg centre line


def ccw(prof):
    a = sum(prof[i][0] * prof[(i + 1) % len(prof)][1] - prof[(i + 1) % len(prof)][0] * prof[i][1] for i in range(len(prof)))
    return prof if a > 0 else prof[::-1]


def proxy_slots():
    """Centres of the sheet positions (sheet plane = Y/Z, normal along X)."""
    out = []
    zc = SUPPORT_Z + 0.005 + SHEET / 2
    for s in range(NSLOT):
        xc = (XF[s] + XF[s + 1]) / 2
        for k in range(PER_SLOT):
            off = (k - (PER_SLOT - 1) / 2) * PROXY_STEP
            out.append(('sheet_%02d' % (len(out) + 1), (round(xc + off, 4), 0.0, round(zc, 4))))
    return out


def build(seed=23):
    m = Model('bp_blechlager', seed)
    BLUE = dict(paint=(30, 58, 98), wear=0.45, fade=0.15, dirt=0.4)
    GREY = dict(paint=(62, 66, 70), primer=(110, 56, 40), wear=0.6, fade=0.2)

    def blue(share=None, **kw):
        p = dict(BLUE)
        p.update(kw)
        return skin('painted', 1.0, share=share, end=skin('painted', 1.0, share=('capblue', 4), **BLUE), **p)

    def grey(share=None, **kw):
        p = dict(GREY)
        p.update(kw)
        return skin('painted', 1.0, share=share, end=skin('painted', 1.0, share=('capgrey', 4), **GREY), **p)

    X0, X1 = XF[0] - 0.07, XF[-1] + 0.07
    YR = YL + 0.02          # base rail centre (legs stand on the rails)
    # ---- feet
    for x in (XF[0], 0.0, XF[-1]):
        for y in (-YR, YR):
            m.box((x, y, 0.025), (0.11, 0.11, 0.05), sk=grey(share=('foot', 4)), skip=('-z',))
    # ---- base frame
    for y in (-YR, YR):
        m.beam((X0, y, 0.08), (X1, y, 0.08), 0.06, 0.06, grey(), chamfer=0.005)
    for x in XF:
        m.beam((x, -YR + 0.03, 0.08), (x, YR - 0.03, 0.08), 0.05, 0.05, grey(share=('cross', 3)), chamfer=0.004)
    m.collision.append(((0, 0, SUPPORT_Z / 2), np.array([X1 - X0, 2 * YR + 0.11, SUPPORT_Z]), np.eye(3)))
    # ---- timber battens on the base (sheets stand on these)
    for y in (-0.45, -0.15, 0.15, 0.45):
        m.box((0, y, 0.105 + 0.02), (X1 - X0 - 0.04, 0.08, 0.04),
              sk=skin('pallet', 1.0, grain=0, nail_x=[0.04] + [0.07 + i * PITCH for i in range(1, NSLOT)] + [X1 - X0 - 0.08], weather=0.45,
                      end=skin('endgrain', 1.0, share=('wend', 3), tone='pallet', weather=0.4)))
    # ---- divider frames
    for x in XF:
        for y in (-YL, YL):
            if abs(x) > XF[-1] - 0.01 and y < 0:
                m.beam((x, y, 0.11), (x, y, 0.45), T, T, skin('hazard', 1.0, grain=0, up='E',
                       end=skin('painted', 1.0, share=('capblue', 4), **BLUE)), up=(0, -1, 0), chamfer=0.003)
                m.beam((x, y, 0.45), (x, y, LEG_TOP), T, T, blue(), up=(0, -1, 0), chamfer=0.003)
            else:
                m.beam((x, y, 0.11), (x, y, LEG_TOP), T, T, blue(share=('leg', 6)), up=(0, -1, 0), chamfer=0.003)
        m.beam((x, -YL - T / 2, LEG_TOP + T / 2), (x, YL + T / 2, LEG_TOP + T / 2), T, T, blue(share=('topbar', 4)), chamfer=0.003)
        m.beam((x, -YL + T / 2, 0.72), (x, YL - T / 2, 0.72), T * 0.8, T * 0.8, blue(share=('midbar', 4)), chamfer=0.003)
        # gussets in the upper corners (in the divider plane, outside the slots)
        for sgn in (-1, 1):
            yc = sgn * (YL - T / 2)
            prof = ccw([(yc, LEG_TOP), (yc - sgn * 0.12, LEG_TOP), (yc, LEG_TOP - 0.12)])
            m.prism(prof, (x - 0.003, 0, 0), np.eye(3), 0.006, blue(share=('gusset', 3)), strip=False)
        m.collision.append(((x, 0, (0.11 + LEG_TOP + T) / 2), np.array([T, 2 * YL + T, LEG_TOP + T - 0.11]), np.eye(3)))
    # ---- top longitudinal rails
    ZR = LEG_TOP + T + T / 2
    for y in (-YL, YL):
        m.beam((XF[0] - 0.05, y, ZR), (XF[-1] + 0.05, y, ZR), T, T, blue(), chamfer=0.003, collide=True)
    # ---- lifting eyes (galvanised rings) welded on the top rails
    for x in (XF[0] + 0.12, XF[-1] - 0.12):
        for y in (-YL, YL):
            ang = np.linspace(0, 2 * np.pi, 13)
            path = [(x + 0.028 * np.cos(a), y, ZR + T / 2 + 0.034 + 0.028 * np.sin(a)) for a in ang]
            tube(m, path, 0.0065, 6, skin('galv', 1.0, share=('eye', 2), age=0.6, rust=0.3), caps=False)
            m.box((x, y, ZR + T / 2 + 0.006), (0.05, 0.016, 0.012), sk=blue(share=('eyebase', 2)))
    # ---- anchor bolts in the feet
    for x in (XF[0], 0.0, XF[-1]):
        for y in (-YR, YR):
            for dx in (-0.035, 0.035):
                p0 = np.array([x + dx, y + (-0.042 if y < 0 else 0.042), 0.05])
                bs = skin('galv', 1.0, share=('bolt', 2), age=0.8, rust=0.5)
                m.cylinder(p0, p0 + (0, 0, 0.008), 0.011, 6, bs, smooth=False)
                m.cylinder(p0 + (0, 0, 0.008), p0 + (0, 0, 0.02), 0.006, 6, bs, smooth=False)
    # ---- sign plate on the front top rail (in front of the leg line, outside the slots)
    sg = skin('sign', 1.6, base='steel', text='METAL SHEETS', paint=(226, 224, 214), ink=(28, 54, 108))
    ys = -YL - T / 2 - 0.003
    zs = ZR - 0.04
    m.box((0, ys, zs), (0.46, 0.004, 0.12), skins={'-y': sg, '+y': blue(), '+x': blue(),
          '-x': blue(), '+z': blue(), '-z': blue()})
    for sx in (-0.2, 0.2):  # bolt heads
        m.cylinder((sx, ys - 0.002, ZR), (sx, ys - 0.008, ZR), 0.008, 6,
                   skin('galv', 1.0, share=('bolt', 2), age=0.7, rust=0.4), smooth=False)
    m.proxies = proxy_slots()
    m.proxy_size = (SHEET_T, SHEET, SHEET)
    return m


def check_clearance(m):
    """Verify that no sheet volume intersects any rack vertex/box (simple AABB test against all faces)."""
    V = np.array(m.verts)
    hx, hy, hz = SHEET_T / 2, SHEET / 2, SHEET / 2
    worst = 1e9
    for name, c in m.proxies:
        c = np.array(c)
        lo, hi = c - (hx, hy, hz), c + (hx, hy, hz)
        inside = np.all((V > lo) & (V < hi), axis=1)
        if inside.any():
            return False, name
        # distance from sheet box to nearest rack vertex
        d = np.maximum(np.maximum(lo - V, V - hi), 0)
        worst = min(worst, np.sqrt((d ** 2).sum(1)).min())
    return True, worst


VIEWS = [((-2.0, -3.0, 1.5), (0.0, 0.0, 0.7), 34), ((2.5, -1.8, 1.0), (0.0, 0.05, 0.68), 30)]

VIEW_PROXY = ((-2.3, -2.6, 1.9), (0.0, 0.0, 0.65), 32)
