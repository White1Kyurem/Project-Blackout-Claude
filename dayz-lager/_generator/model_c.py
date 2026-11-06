"""Model C: Baumstammlager - log bunk rack (stakes on steel bunks on railway sleepers)."""
import math
import numpy as np
from framework import *

# ---- key dimensions (metres) - assumption: DayZ wooden log up to 2.0 m long, 0.30 m diameter
LOG_D = 0.30
LOG_L = 2.00
GAP = 0.03                    # gap between neighbouring logs
EDGE = 0.04                   # gap between outer logs and stakes
STEP = LOG_D + GAP            # centre distance in a layer
NBOT = 3                      # logs in the bottom layer (layers 3-2-3)
T_ST = 0.08                   # stake tube section
SLEEPER = (0.24, 1.50, 0.15)  # x, y, z
BUNK_H, BUNK_W = 0.10, 0.10
STRIP_H = 0.04
X_BUNK = 0.62
LIFT = 0.005                  # proxies float 5 mm above the support
SUPPORT_Z = SLEEPER[2] + BUNK_H + STRIP_H
Y_IN = (NBOT - 1) / 2 * STEP + LOG_D / 2 + EDGE     # stake inner face
Y_ST = Y_IN + T_ST / 2                              # stake centre
DZ = math.sqrt(STEP ** 2 - (STEP / 2) ** 2)         # layer pitch for nested logs
STAKE_TOP = SUPPORT_Z + LIFT + LOG_D / 2 + 2 * DZ + LOG_D / 2 + 0.13


def proxy_slots():
    out = []
    z1 = SUPPORT_Z + LIFT + LOG_D / 2
    layers = [(NBOT, z1), (NBOT - 1, z1 + DZ), (NBOT, z1 + 2 * DZ)]
    for n, z in layers:
        for i in range(n):
            y = (i - (n - 1) / 2) * STEP
            out.append(('log_%02d' % (len(out) + 1), (0.0, round(y, 4), round(z, 4))))
    return out


def build(seed=37):
    m = Model('bp_baumstammlager', seed)
    RED = dict(paint=(112, 32, 26), primer=(96, 52, 40), wear=0.6, fade=0.18, dirt=0.45)

    def red(share=None, **kw):
        p = dict(RED)
        p.update(kw)
        return skin('painted', 1.0, share=share, end=skin('painted', 1.0, share=('capred', 3), **RED), **p)

    sl = skin('sleeper', 1.0, grain=1, end=skin('endgrain', 1.0, share=('sl_end', 2), tone='dark', weather=0.9))
    # ---- railway sleepers (along y)
    for x in (-X_BUNK, X_BUNK):
        m.box((x, 0, SLEEPER[2] / 2 - 0.01), (SLEEPER[0], SLEEPER[1], SLEEPER[2] + 0.02), sk=sl, skip=('-z',), collide=True)
    # ---- steel bunks (I-profile along y), oak wear strips, stakes
    hw, hh, tf, tw = BUNK_W / 2, BUNK_H / 2, 0.01, 0.007
    ipro = [(-hw, -hh), (hw, -hh), (hw, -hh + tf), (tw, -hh + tf), (tw, hh - tf), (hw, hh - tf), (hw, hh),
            (-hw, hh), (-hw, hh - tf), (-tw, hh - tf), (-tw, -hh + tf), (-hw, -hh + tf)]
    zb = SLEEPER[2] + BUNK_H / 2
    for x in (-X_BUNK, X_BUNK):
        m.profile_member((x, -Y_ST - T_ST / 2 - 0.02, zb), (x, Y_ST + T_ST / 2 + 0.02, zb), ipro, red(share=('bunk', 2)),
                         up=(0, 0, 1), cap_skin=red(share=('capred', 3)))
        m.box((x, 0, SLEEPER[2] + BUNK_H + STRIP_H / 2), (0.085, 2 * Y_IN - 0.004, STRIP_H),
              sk=skin('timber', 1.0, grain=1, tone='aged', weather=0.6, dirt=0.4,
                      end=skin('endgrain', 1.0, share=('oak_end', 2), tone='aged', weather=0.5)))
        m.collision.append(((x, 0, zb + STRIP_H / 2), np.array([BUNK_W, 2 * Y_ST + T_ST + 0.04, BUNK_H + STRIP_H]), np.eye(3)))
        for y in (-Y_ST, Y_ST):
            m.beam((x, y, SLEEPER[2] + BUNK_H), (x, y, STAKE_TOP), T_ST, T_ST, red(share=('stake', 4)),
                   up=(0, -1 if y < 0 else 1, 0), chamfer=0.006, collide=True)
            # stake cap plate + gusset plates at the foot
            m.box((x, y, STAKE_TOP + 0.005), (T_ST + 0.012, T_ST + 0.012, 0.01), sk=red(share=('capplate', 2)))
            sgn = 1 if y > 0 else -1
            for sx in (-1, 1):
                prof = [(y + sgn * T_ST / 2, SLEEPER[2] + BUNK_H), (y + sgn * (T_ST / 2 + 0.07), SLEEPER[2] + BUNK_H),
                        (y + sgn * T_ST / 2, SLEEPER[2] + BUNK_H + 0.16)]
                a = sum(prof[i][0] * prof[(i + 1) % 3][1] - prof[(i + 1) % 3][0] * prof[i][1] for i in range(3))
                prof = prof if a > 0 else prof[::-1]
                m.prism(prof, (x + sx * 0.03 - 0.004, 0, 0), np.eye(3), 0.008, red(share=('gusset', 2)), strip=False)
    # ---- tie angles between the bunks (below log level)
    for y in (-Y_ST, Y_ST):
        m.beam((-X_BUNK + BUNK_W / 2, y, SLEEPER[2] + 0.035), (X_BUNK - BUNK_W / 2, y, SLEEPER[2] + 0.035), 0.05, 0.05,
               red(share=('tie', 2)), chamfer=0.004)
    # ---- chain hanging from the front-left stake (outside the log space)
    chain = skin('rusty', 1.0, share=('chain', 2), leftover=0.2)
    x0, y0 = -X_BUNK, -Y_ST - T_ST / 2 - 0.026
    m.box((x0, -Y_ST - T_ST / 2 - 0.013, STAKE_TOP - 0.06), (0.02, 0.026, 0.05), sk=red(share=('capplate', 2)))
    link_l, link_w, wire = 0.07, 0.035, 0.0055
    z = STAKE_TOP - 0.09
    for k in range(13):
        ang = np.linspace(0, 2 * np.pi, 11)
        rot90 = (k % 2 == 1)
        path = []
        for a in ang:
            dx = math.cos(a) * (link_w / 2 - wire)
            dz = math.sin(a) * (link_l / 2 - wire)
            px, py = (x0 + dx, y0) if not rot90 else (x0, y0 + dx)
            path.append((px, py - (0.0 if not rot90 else 0.0), z + dz))
        tube(m, path, wire, 5, chain, caps=False)
        z -= link_l - 2 * wire - 0.004
    # ---- sign on the front-right stake
    sg = skin('sign', 1.6, base='wood', text='LOGS', paint=(222, 214, 190), ink=(30, 30, 34), border=True)
    m.box((X_BUNK, -Y_ST - T_ST / 2 - 0.011, STAKE_TOP - 0.32), (0.30, 0.022, 0.14),
          skins={'-y': sg, '+y': skin('timber', 1.0, weather=0.6), '+x': skin('timber', 1.0, weather=0.6),
                 '-x': skin('timber', 1.0, weather=0.6), '+z': skin('timber', 1.0, weather=0.6), '-z': skin('timber', 1.0, weather=0.6)})
    for sx in (-0.11, 0.11):
        p0 = np.array([X_BUNK + sx, -Y_ST - T_ST / 2 - 0.022, STAKE_TOP - 0.32 + 0.045])
        m.cylinder(p0, p0 + (0, -0.004, 0), 0.007, 6, skin('galv', 1.0, share=('nail', 1), age=0.8, rust=0.5), smooth=False)
    m.proxies = proxy_slots()
    m.proxy_kind = 'log'
    m.proxy_size = (LOG_L, LOG_D)
    return m


VIEWS = [((-2.6, -3.2, 1.7), (0.0, 0.0, 0.62), 32), ((3.0, -2.0, 1.0), (0.0, 0.0, 0.6), 30)]
VIEW_PROXY = ((-2.7, -3.0, 2.0), (0.0, 0.0, 0.6), 32)
