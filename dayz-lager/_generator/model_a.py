"""Model A: Bretterlager - pallet-sized timber cantilever rack for planks, mini corrugated roof."""
import numpy as np
from framework import *


def build(seed=11):
    m = Model('bp_bretterlager', seed)

    def tim(share=None, density=1.0, **kw):
        p = dict(weather=0.5, dirt=0.3, tone='aged')
        p.update(kw)
        return skin('timber', density, grain=0, share=share,
                    end=skin('endgrain', 1.0, share=('endcap', 6), tone='grey', weather=0.65), **p)

    XS = (-0.72, 0.0, 0.72)
    UPY = 0.36            # upright centre (y)
    US = 0.08             # upright section
    TOP = 1.28
    # ---- base bearers (along y) + front/back stringer boards
    for x in XS:
        m.beam((x, -0.47, 0.045), (x, 0.60, 0.045), 0.09, 0.09, tim(tone='grey', weather=0.8, lichen=0.5),
               chamfer=0.006, collide=False)
    for y in (-0.485, 0.615):
        m.box((0, y, 0.048), (1.62, 0.022, 0.096), sk=tim(weather=0.75), skip=())
    m.collision.append(((0, 0.065, 0.048), np.array([1.62, 1.12, 0.096]), np.eye(3)))
    # ---- uprights
    for x in XS:
        m.beam((x, UPY, 0.09), (x, UPY, TOP), US, US, tim(), up=(0, -1, 0), chamfer=0.006)
    m.collision.append(((0, UPY, (0.09 + TOP) / 2), np.array([1.52, US, TOP - 0.09]), np.eye(3)))
    # ---- back rails + diagonal brace
    for z in (0.30, 0.76, 1.18):
        m.box((0, UPY + US / 2 + 0.012, z), (1.66, 0.024, 0.10), sk=tim(weather=0.7))
    a = np.array([-0.70, UPY + US / 2 + 0.024 + 0.011, 0.16])
    b = np.array([0.70, UPY + US / 2 + 0.024 + 0.011, 1.16])
    m.beam(a, b, 0.022, 0.09, tim(weather=0.75), up=(0, 1, 0), roll=0)
    # ---- back knee braces (upright -> bearer tail)
    for x in XS:
        m.beam((x, UPY + US / 2 + 0.02, 0.42), (x, 0.56, 0.09), 0.05, 0.06, tim(share=('kneeb', 3)), up=(1, 0, 0))
    # ---- cantilever arms (2 levels) with end stops and braces
    y_front = -0.44
    for zl in (0.52, 0.94):
        for x in XS:
            m.beam((x, UPY - US / 2, zl - 0.04), (x, y_front, zl - 0.04), 0.08, 0.08, tim(share=('arm', 4)),
                   chamfer=0.005)
            m.box((x, y_front + 0.03, zl + 0.028), (0.08, 0.06, 0.056), sk=tim(share=('stop', 3)), skip=('-z',))
            m.beam((x, UPY - US / 2 - 0.005, zl - 0.08 - 0.26), (x, UPY - US / 2 - 0.27, zl - 0.08 - 0.004),
                   0.045, 0.05, tim(share=('armbrace', 3)), up=(1, 0, 0))
        m.collision.append(((0, (UPY - US / 2 + y_front) / 2, zl - 0.04), np.array([1.52, UPY - US / 2 - y_front, 0.08]), np.eye(3)))
    # ---- roof: rafters, knee braces, battens, corrugated sheets, fascia sign
    yf, yb = -0.56, 0.56
    zf, zb = 1.40, 1.26           # rafter underside at the ends
    def rz(y):
        return zf + (y - yf) / (yb - yf) * (zb - zf)
    sdir = unit((0, yb - yf, zb - zf))
    nrm = unit(np.cross((1, 0, 0), sdir))
    if nrm[2] < 0:
        nrm = -nrm
    RH = 0.08
    for x in XS:
        a = np.array([x, yf, rz(yf)]) + nrm * RH / 2
        b = np.array([x, yb, rz(yb)]) + nrm * RH / 2
        m.beam(a, b, 0.05, RH, tim(), up=nrm, chamfer=0.004)
        m.beam((x, UPY - US / 2 - 0.004, TOP - 0.30), (x, -0.08, rz(-0.08) + 0.003), 0.045, 0.05,
               tim(share=('kneer', 3)), up=(1, 0, 0))
    for yy in (yf + 0.05, 0.0, yb - 0.06):
        p = np.array([0, yy, rz(yy)]) + nrm * (RH + 0.015)
        m.beam(p + (-0.86, 0, 0), p + (0.86, 0, 0), 0.045, 0.03, tim(weather=0.5), up=nrm)
    Lr = (yb - yf) / np.dot(sdir, (0, 1, 0)) + 0.06
    top = skin('galv', 1.0, up='W', age=0.6, rust=0.05, dirt=0.4, scratch=10)
    bot = skin('galv', 0.8, up='W', age=0.35, rust=0.015, dirt=0.2, scratch=4)
    for k, (x0, w) in enumerate(((-0.90, 0.95), (-0.02, 0.92))):
        o = np.array([0, yf - 0.04, rz(yf - 0.04)]) + nrm * (RH + 0.03 + 0.0095 + 0.004 * k) + (x0, 0, 0)
        corrugated(m, o, sdir, (1, 0, 0), nrm, Lr, w, 0.076, 0.019, 6, top, bot, phase=0.25)
    m.collision.append(((0, 0, rz(0) + RH + 0.04), np.array([1.82, Lr, 0.04]),
                        np.stack([np.array([1.0, 0, 0]), sdir, nrm], 1)))
    sg = skin('sign', 1.6, base='wood', text='PLANKS', paint=(220, 214, 196), ink=(26, 28, 32), border=False)
    fz = rz(yf) + RH / 2
    m.box((0, yf - 0.012, fz), (1.78, 0.022, 0.12),
          skins={'-y': sg, '+y': tim(), '+x': tim(), '-x': tim(), '+z': tim(), '-z': tim()})
    # ---- galvanised nail plates + bolts joining arms to uprights (both sides)
    plate = skin('galv', 1.0, share=('plate', 3), age=0.55, rust=0.2)
    bolt = skin('galv', 1.0, share=('bolt', 2), age=0.8, rust=0.45)
    for x in XS:
        for zl in (0.52, 0.94):
            for s in (-1, 1):
                xa = x + s * (US / 2 + 0.001)
                m.box((xa, UPY - US / 2, zl - 0.04), (0.002, 0.15, 0.10), sk=plate)
                for (dy, dz) in ((-0.045, 0.025), (-0.045, -0.025), (0.035, 0.025), (0.035, -0.025)):
                    p0 = np.array([xa + s * 0.001, UPY - US / 2 + dy, zl - 0.04 + dz])
                    m.cylinder(p0, p0 + (s * 0.005, 0, 0), 0.0085, 6, bolt, smooth=False)
    # ---- roofing screws with washers on the corrugation crests over the battens
    scr = skin('galv', 1.0, share=('screw', 2), age=0.5, rust=0.35)
    for yy in (yf + 0.05, 0.0, yb - 0.06):
        base = np.array([0, yy, rz(yy)]) + nrm * (RH + 0.03 + 0.0095 * 2 + 0.006)
        for xc in np.arange(-0.86, 0.87, 0.076 * 3):
            pnt = base + (xc, 0, 0)
            m.cylinder(pnt, pnt + nrm * 0.004, 0.009, 6, scr, smooth=False)
            m.cylinder(pnt + nrm * 0.004, pnt + nrm * 0.011, 0.0055, 6, scr, smooth=False)
    return m


VIEWS = [((-1.9, -2.9, 1.35), (0.0, 0.0, 0.68), 34), ((2.3, -1.6, 0.9), (0.0, 0.05, 0.62), 30)]
