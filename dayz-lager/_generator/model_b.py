"""Model B: Blechlager - pallet-sized steel vertical sheet rack (slot dividers on a steel skid base)."""
import numpy as np
from framework import *


def ccw(prof):
    a = sum(prof[i][0] * prof[(i + 1) % len(prof)][1] - prof[(i + 1) % len(prof)][0] * prof[i][1] for i in range(len(prof)))
    return prof if a > 0 else prof[::-1]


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

    XF = (-0.6, -0.3, 0.0, 0.3, 0.6)
    YL = 0.36       # leg line
    T = 0.04        # tube section
    # ---- feet
    for x in (-0.6, 0.0, 0.6):
        for y in (-0.38, 0.38):
            m.box((x, y, 0.025), (0.11, 0.11, 0.05), sk=grey(share=('foot', 4)), skip=('-z',))
    # ---- base frame
    for y in (-0.38, 0.38):
        m.beam((-0.67, y, 0.08), (0.67, y, 0.08), 0.06, 0.06, grey(), chamfer=0.005)
    for x in XF:
        m.beam((x, -0.35, 0.08), (x, 0.35, 0.08), 0.05, 0.05, grey(share=('cross', 3)), chamfer=0.004)
    m.collision.append(((0, 0, 0.0725), np.array([1.34, 0.87, 0.145]), np.eye(3)))
    # ---- timber battens on the base (protect the sheets)
    for y in (-0.22, 0.0, 0.22):
        m.box((0, y, 0.105 + 0.0175), (1.30, 0.08, 0.035),
              sk=skin('pallet', 1.0, grain=0, nail_x=[0.03, 0.33, 0.63, 0.93, 1.27], weather=0.45,
                      end=skin('endgrain', 1.0, share=('wend', 3), tone='pallet', weather=0.4)))
    # ---- divider frames
    for x in XF:
        for y in (-YL, YL):
            if abs(x) > 0.5 and y < 0:
                m.beam((x, y, 0.11), (x, y, 0.42), T, T, skin('hazard', 1.0, grain=0, up='E',
                       end=skin('painted', 1.0, share=('capblue', 4), **BLUE)), up=(0, -1, 0), chamfer=0.003)
                m.beam((x, y, 0.42), (x, y, 1.16), T, T, blue(), up=(0, -1, 0), chamfer=0.003)
            else:
                m.beam((x, y, 0.11), (x, y, 1.16), T, T, blue(share=('leg', 6)), up=(0, -1, 0), chamfer=0.003)
        m.beam((x, -YL - T / 2, 1.18), (x, YL + T / 2, 1.18), T, T, blue(share=('topbar', 4)), chamfer=0.003)
        m.beam((x, -YL + T / 2, 0.64), (x, YL - T / 2, 0.64), T * 0.8, T * 0.8, blue(share=('midbar', 4)), chamfer=0.003)
        # gussets in the upper corners
        for sgn in (-1, 1):
            yc = sgn * (YL - T / 2)
            prof = ccw([(yc, 1.16), (yc - sgn * 0.11, 1.16), (yc, 1.05)])
            m.prism(prof, (x - 0.003, 0, 0), np.eye(3), 0.006, blue(share=('gusset', 3)), strip=False)
        m.collision.append(((x, 0, 0.66), np.array([T, 2 * YL + T, 1.1]), np.eye(3)))
    # ---- top longitudinal rails
    for y in (-YL, YL):
        m.beam((-0.65, y, 1.22), (0.65, y, 1.22), T, T, blue(), chamfer=0.003, collide=True)
    # ---- lifting eyes (galvanised rings) welded on the top rails
    for x in (-0.48, 0.48):
        for y in (-YL, YL):
            ang = np.linspace(0, 2 * np.pi, 13)
            path = [(x + 0.028 * np.cos(a), y, 1.24 + 0.034 + 0.028 * np.sin(a)) for a in ang]
            tube(m, path, 0.0065, 6, skin('galv', 1.0, share=('eye', 2), age=0.6, rust=0.3), caps=False)
            m.box((x, y, 1.24 + 0.006), (0.05, 0.016, 0.012), sk=blue(share=('eyebase', 2)))
    # ---- anchor bolts in the feet
    for x in (-0.6, 0.0, 0.6):
        for y in (-0.38, 0.38):
            for dx in (-0.035, 0.035):
                p0 = np.array([x + dx, y + (-0.042 if y < 0 else 0.042), 0.05])
                m.cylinder(p0, p0 + (0, 0, 0.008), 0.011, 6, skin('galv', 1.0, share=('bolt', 2), age=0.8, rust=0.5), smooth=False)
                m.cylinder(p0 + (0, 0, 0.008), p0 + (0, 0, 0.02), 0.006, 6, skin('galv', 1.0, share=('bolt', 2), age=0.8, rust=0.5), smooth=False)
    # ---- sign plate on the front top rail
    sg = skin('sign', 1.6, base='steel', text='METAL SHEETS', paint=(226, 224, 214), ink=(28, 54, 108))
    m.box((0, -YL - T / 2 - 0.003, 1.175), (0.46, 0.004, 0.12), skins={'-y': sg, '+y': blue(), '+x': blue(),
          '-x': blue(), '+z': blue(), '-z': blue()})
    for sx in (-0.2, 0.2):  # bolt heads
        m.cylinder((sx, -YL - T / 2 - 0.005, 1.215), (sx, -YL - T / 2 - 0.011, 1.215), 0.008, 6,
                   skin('galv', 1.0, share=('bolt', 1), age=0.7, rust=0.4), smooth=False)
    return m


VIEWS = [((-1.7, -2.6, 1.3), (0.0, 0.0, 0.6), 34), ((2.2, -1.5, 0.85), (0.0, 0.05, 0.6), 30)]
