"""Mesh builder + texture-atlas packer/generator for DayZ props."""
import math, zlib
import numpy as np
from noise import F
import mat_wood, mat_metal, mat_mineral, mat_misc

GEN = {
    'wood': mat_wood.wood, 'endgrain': mat_wood.endgrain, 'timber': mat_wood.timber, 'pallet': mat_wood.pallet, 'sleeper': mat_wood.sleeper,
    'galv': mat_metal.galvanized, 'painted': mat_metal.painted, 'coated': mat_metal.coated_sheet,
    'rusty': mat_metal.rusty, 'stackedge': mat_metal.sheet_stack_edge, 'hazard': mat_metal.hazard,
    'concrete': mat_mineral.concrete, 'block': mat_mineral.blockwall, 'fibre': mat_mineral.fibrecement,
    'tarp': mat_misc.tarp, 'sign': mat_misc.sign,
}
Z = np.array([0, 0, 1.0])


def unit(v):
    v = np.asarray(v, float)
    n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v


def rot(rx=0, ry=0, rz=0):
    """Rotation matrix from XYZ euler (degrees); columns = local axes in world."""
    rx, ry, rz = map(math.radians, (rx, ry, rz))
    Rx = np.array([[1, 0, 0], [0, math.cos(rx), -math.sin(rx)], [0, math.sin(rx), math.cos(rx)]])
    Ry = np.array([[math.cos(ry), 0, math.sin(ry)], [0, 1, 0], [-math.sin(ry), 0, math.cos(ry)]])
    Rz = np.array([[math.cos(rz), -math.sin(rz), 0], [math.sin(rz), math.cos(rz), 0], [0, 0, 1]])
    return Rz @ Ry @ Rx


def axes_from(x, z_hint=(0, 0, 1)):
    """Rotation matrix whose local X = x, local Z as close as possible to z_hint."""
    x = unit(x)
    z = np.asarray(z_hint, float)
    z = unit(z - x * np.dot(z, x))
    if np.linalg.norm(z) < 1e-6:
        z = unit(np.cross(x, [0, 1, 0]))
    y = np.cross(z, x)
    return np.stack([x, y, z], 1)


def newell(pts):
    n = np.zeros(3)
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n += np.array([(a[1] - b[1]) * (a[2] + b[2]), (a[2] - b[2]) * (a[0] + b[0]), (a[0] - b[0]) * (a[1] + b[1])])
    return unit(n)


def ear_clip(poly2):
    """Triangulate simple CCW polygon (list of 2D). Returns list of index triples."""
    idx = list(range(len(poly2)))
    P = [np.asarray(p, float) for p in poly2]
    area = sum(P[i][0] * P[(i + 1) % len(P)][1] - P[(i + 1) % len(P)][0] * P[i][1] for i in range(len(P)))
    if area < 0:
        idx.reverse()
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        n = len(idx)
        for k in range(n):
            i0, i1, i2 = idx[(k - 1) % n], idx[k], idx[(k + 1) % n]
            a, b, c = P[i0], P[i1], P[i2]
            cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cr <= 1e-12:
                continue
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                p = P[j]
                d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
                d2 = (c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0])
                d3 = (a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0])
                if d1 >= 0 and d2 >= 0 and d3 >= 0:
                    ok = False
                    break
            if ok:
                tris.append((i0, i1, i2))
                idx.pop(k)
                break
    if len(idx) == 3:
        tris.append(tuple(idx))
    return tris


def skin(mat, density=1.0, grain=None, share=None, end=None, up=None, **p):
    return dict(mat=mat, p=p, density=density, grain=grain, share=share, end=end, up=up)


class Model:
    def __init__(self, name, seed=1):
        self.name = name
        self.seed = seed
        self.rng = np.random.default_rng(seed)
        self.verts = []
        self.faces = []      # dict(vi, uvm, ref, smooth)
        self.rects = {}      # key -> dict(w, h, mat, p, density)
        self.pools = {}      # name -> dict(n, mat, p, density, up, z0, z1)
        self._vmap = None
        self._nid = 0
        self.collision = []  # list of (center, size, R) boxes for the geometry LOD

    # ---------------- vertices
    def begin(self):
        self._vmap = {}

    def _v(self, p):
        key = (round(p[0], 5), round(p[1], 5), round(p[2], 5))
        if self._vmap is not None and key in self._vmap:
            return self._vmap[key]
        self.verts.append(np.asarray(p, float))
        i = len(self.verts) - 1
        if self._vmap is not None:
            self._vmap[key] = i
        return i

    # ---------------- rect bookkeeping
    def _new_rect(self, w, h, sk, up, z0, z1):
        self._nid += 1
        key = 'r%d' % self._nid
        p = dict(sk['p'])
        p.update(up=sk['up'] if sk.get('up') else up, z0=z0, z1=z1)
        self.rects[key] = dict(w=max(w, 0.004), h=max(h, 0.004), mat=sk['mat'], p=p, density=sk['density'])
        return ('rect', key)

    def _pool_ref(self, sk, up, z0, z1):
        name, n = sk['share']
        if name not in self.pools:
            p = dict(sk['p'])
            p.update(up=sk['up'] if sk.get('up') else up, z0=z0, z1=z1)
            self.pools[name] = dict(n=n, mat=sk['mat'], p=p, density=sk['density'])
        return ('pool', name, int(self.rng.integers(0, self.pools[name]['n'])))

    # ---------------- faces
    def frame(self, pts, n, sk):
        """Choose UV axes (U,V) with U x V = n."""
        g = sk.get('grain')
        if g is not None:
            g = np.asarray(g, float)
            gp = g - n * np.dot(g, n)
            if np.linalg.norm(gp) > 0.3:
                U = unit(gp)
                return U, np.cross(n, U)
        if abs(n[2]) < 0.7:
            V = unit(Z - n * n[2])
            U = np.cross(V, n)
            return U, V
        # horizontal-ish face: U along longest edge
        best, U = -1, None
        for i in range(len(pts)):
            e = pts[(i + 1) % len(pts)] - pts[i]
            e = e - n * np.dot(e, n)
            if np.linalg.norm(e) > best:
                best, U = np.linalg.norm(e), unit(e)
        return U, np.cross(n, U)

    def face(self, pts, sk, smooth=False, normal=None, frame=None):
        pts = [np.asarray(p, float) for p in pts]
        n = newell(pts) if normal is None else unit(normal)
        use = sk
        if sk.get('end') is not None and sk.get('grain') is not None:
            g = unit(sk['grain'])
            if abs(np.dot(g, n)) > 0.7:
                use = sk['end']
        U, V = frame if frame is not None else self.frame(pts, n, use)
        us = [np.dot(p, U) for p in pts]
        vs = [np.dot(p, V) for p in pts]
        u0, v0 = min(us), min(vs)
        uvm = [(u - u0, v - v0) for u, v in zip(us, vs)]
        w, h = max(us) - u0, max(vs) - v0
        up = None
        uz, vz = U[2], V[2]
        if max(abs(uz), abs(vz)) > 0.25:
            if abs(vz) >= abs(uz):
                up = 'N' if vz > 0 else 'S'
            else:
                up = 'E' if uz > 0 else 'W'
        zs = [p[2] for p in pts]
        if use.get('share'):
            ref = self._pool_ref(use, up, min(zs), max(zs))
        else:
            p = use['p']
            if use['mat'] == 'block':
                p = dict(p)
                p['u0'] = u0
                p['v0'] = v0
                use = dict(use, p=p)
            ref = self._new_rect(w, h, use, up, min(zs), max(zs))
        if len(pts) > 4:
            # triangulate
            P2 = [(a, b) for a, b in zip(us, vs)]
            tris = ear_clip(P2)
            vi = [self._v(p) for p in pts]
            for t in tris:
                self.faces.append(dict(vi=[vi[i] for i in t], uvm=[uvm[i] for i in t], ref=ref, smooth=smooth, size=(w, h)))
        else:
            vi = [self._v(p) for p in pts]
            self.faces.append(dict(vi=vi, uvm=uvm, ref=ref, smooth=smooth, size=(w, h)))
        return ref

    def surface(self, grid, sk, smooth=True, uv=None, ref=None, flip=False):
        """Quad grid surface. grid: (nu, nv, 3) points; uv: (nu, nv, 2) metres. One rect for the whole surface."""
        grid = np.asarray(grid, float)
        nu, nv = grid.shape[:2]
        if uv is None:
            du = np.linalg.norm(np.diff(grid, axis=0), axis=2).mean(1)
            dv = np.linalg.norm(np.diff(grid, axis=1), axis=2).mean(0)
            uu = np.concatenate([[0], np.cumsum(du)])
            vv = np.concatenate([[0], np.cumsum(dv)])
            uv = np.stack(np.meshgrid(uu, vv, indexing='ij'), -1)
        w, h = uv[..., 0].max(), uv[..., 1].max()
        if ref is None:
            mid = grid[nu // 2, nv // 2]
            # orientation for 'up'
            Ud = unit(grid[-1, nv // 2] - grid[0, nv // 2])
            Vd = unit(grid[nu // 2, -1] - grid[nu // 2, 0])
            up = None
            if max(abs(Ud[2]), abs(Vd[2])) > 0.05:
                if abs(Vd[2]) >= abs(Ud[2]):
                    up = 'N' if Vd[2] > 0 else 'S'
                else:
                    up = 'E' if Ud[2] > 0 else 'W'
            if flip and up in ('E', 'W'):
                pass
            zs = grid[..., 2]
            if sk.get('share'):
                ref = self._pool_ref(sk, up, zs.min(), zs.max())
            else:
                ref = self._new_rect(w, h, sk, up, zs.min(), zs.max())
        self.begin()
        idx = [[self._v(grid[i, j]) for j in range(nv)] for i in range(nu)]
        for i in range(nu - 1):
            for j in range(nv - 1):
                q = [(i, j), (i + 1, j), (i + 1, j + 1), (i, j + 1)]
                if flip:
                    q = q[::-1]
                self.faces.append(dict(vi=[idx[a][b] for a, b in q], uvm=[tuple(uv[a, b]) for a, b in q],
                                       ref=ref, smooth=smooth, size=(w, h)))
        return ref

    # ---------------- primitives
    def box(self, c, size, R=None, sk=None, skins=None, skip=(), collide=False):
        """Oriented box. size = full extents along local x,y,z. skins: dict face->skin ('+x','-x',...)."""
        R = np.eye(3) if R is None else np.asarray(R, float)
        c = np.asarray(c, float)
        hs = np.asarray(size, float) / 2
        if sk is not None and isinstance(sk.get('grain'), int):
            sk = dict(sk, grain=R[:, sk['grain']])
        self.begin()
        for ax in range(3):
            for s in (1, -1):
                name = ('+' if s > 0 else '-') + 'xyz'[ax]
                if name in skip:
                    continue
                o1, o2 = [a for a in range(3) if a != ax]
                n = R[:, ax] * s
                fc = c + n * hs[ax]
                e1 = R[:, o1] * hs[o1]
                e2 = R[:, o2] * hs[o2]
                pts = [fc - e1 - e2, fc + e1 - e2, fc + e1 + e2, fc - e1 + e2]
                if np.dot(newell(pts), n) < 0:
                    pts = pts[::-1]
                use = skins.get(name, sk) if skins else sk
                if isinstance(use.get('grain'), int):
                    use = dict(use, grain=R[:, use['grain']])
                self.face(pts, use)
        if collide:
            self.collision.append((c, np.asarray(size, float), R))

    def _up_from(self, U, V):
        uz, vz = U[2], V[2]
        if max(abs(uz), abs(vz)) > 0.25:
            if abs(vz) >= abs(uz):
                return 'N' if vz > 0 else 'S'
            return 'E' if uz > 0 else 'W'
        return None

    def prism(self, profile, origin, R, length, sk, caps=True, smooth=False, cap_skin=None, collide=False, strip=True):
        """Extrude 2D profile (in local y,z plane, CCW) along local x from origin over length.
        Lateral surface is unwrapped as one continuous strip (u = length, v = perimeter)."""
        R = np.asarray(R, float)
        o = np.asarray(origin, float)
        P = [np.asarray(p, float) for p in profile]
        n = len(P)
        if isinstance(sk.get('grain'), int):
            sk = dict(sk, grain=R[:, sk['grain']])
        A = [o + R[:, 1] * p[0] + R[:, 2] * p[1] for p in P]
        B = [a + R[:, 0] * length for a in A]
        self.begin()
        if strip:
            el = [np.linalg.norm(P[(i + 1) % n] - P[i]) for i in range(n)]
            arc = np.concatenate([[0], np.cumsum(el)])
            per = arc[-1]
            X = R[:, 0]
            up = None
            if abs(X[2]) > 0.25:
                up = 'E' if X[2] > 0 else 'W'
            zs = [a[2] for a in A + B]
            body = dict(sk)
            body['end'] = None
            body['p'] = dict(sk['p'])
            # perimeter positions of the hard edges (for edge wear), skip tiny chamfer faces
            body['p']['_edges_v'] = [float(per - arc[i]) for i in range(n + 1)]
            if sk.get('share'):
                ref = self._pool_ref(body, up, min(zs), max(zs))
            else:
                ref = self._new_rect(length, per, body, up, min(zs), max(zs))
            for i in range(n):
                j = (i + 1) % n
                pts = [A[i], A[j], B[j], B[i]]
                uvm = [(0, per - arc[i]), (0, per - arc[i + 1]), (length, per - arc[i + 1]), (length, per - arc[i])]
                vi = [self._v(p) for p in pts]
                self.faces.append(dict(vi=vi, uvm=uvm, ref=ref, smooth=smooth, size=(length, per)))
        else:
            for i in range(n):
                j = (i + 1) % n
                self.face([A[i], A[j], B[j], B[i]], sk, smooth=smooth)
        if caps:
            cs = cap_skin or sk.get('end') or sk
            self.face(B, cs)
            self.face(A[::-1], cs)
        if collide:
            lo = np.min(P, 0)
            hi = np.max(P, 0)
            ctr = o + R[:, 0] * length / 2 + R[:, 1] * (lo[0] + hi[0]) / 2 + R[:, 2] * (lo[1] + hi[1]) / 2
            self.collision.append((ctr, np.array([length, hi[0] - lo[0], hi[1] - lo[1]]), R))

    def beam(self, a, b, w, h, sk, up=(0, 0, 1), chamfer=0.0, caps=True, collide=False, roll=0.0):
        """Rectangular (optionally chamfered) member from point a to b; w along local y, h along local z."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        R = axes_from(b - a, up)
        if roll:
            R = R @ rot(roll, 0, 0)
        L = np.linalg.norm(b - a)
        y, z, c = w / 2, h / 2, chamfer
        if c > 0:
            prof = [(-y + c, -z), (y - c, -z), (y, -z + c), (y, z - c), (y - c, z), (-y + c, z), (-y, z - c), (-y, -z + c)]
        else:
            prof = [(-y, -z), (y, -z), (y, z), (-y, z)]
        sk2 = dict(sk)
        if sk2.get('grain') is None or sk2.get('grain') == 0:
            sk2['grain'] = 0
        self.prism(prof, a, R, L, sk2, caps=caps)
        if collide:
            self.collision.append(((a + b) / 2, np.array([L, w, h]), R))

    def profile_member(self, a, b, prof, sk, up=(0, 0, 1), caps=True, collide=False, cap_skin=None):
        a, b = np.asarray(a, float), np.asarray(b, float)
        R = axes_from(b - a, up)
        sk2 = dict(sk)
        sk2['grain'] = 0
        self.prism(prof, a, R, np.linalg.norm(b - a), sk2, caps=caps, cap_skin=cap_skin, collide=collide)

    def cylinder(self, a, b, r, segs, sk, caps=True, smooth=True, cap_skin=None):
        a, b = np.asarray(a, float), np.asarray(b, float)
        R = axes_from(b - a, (0, 0, 1) if abs(unit(b - a)[2]) < 0.9 else (1, 0, 0))
        L = np.linalg.norm(b - a)
        ang = np.linspace(0, 2 * np.pi, segs + 1)
        grid = np.array([[a + R[:, 0] * t + R[:, 1] * (r * math.cos(q)) + R[:, 2] * (r * math.sin(q))
                          for q in ang] for t in (0, L)])
        uv = np.array([[(t, q * r) for q in ang] for t in (0, L)])
        self.surface(grid, sk, smooth=smooth, uv=uv)
        if caps:
            cs = cap_skin or sk
            ring_b = [b + R[:, 1] * (r * math.cos(q)) + R[:, 2] * (r * math.sin(q)) for q in ang[:-1]]
            self.begin()
            self.face(ring_b, cs)
            ring_a = [a + R[:, 1] * (r * math.cos(q)) + R[:, 2] * (r * math.sin(q)) for q in ang[:-1]][::-1]
            self.face(ring_a, cs)

    # ---------------- atlas
    def _requests(self):
        reqs = []
        for k, r in self.rects.items():
            reqs.append((('rect', k), r['w'], r['h'], r['density'], r['mat'], r['p']))
        # pool variant sizes from assigned faces
        sizes = {}
        for f in self.faces:
            if f['ref'][0] == 'pool':
                key = f['ref']
                w, h = f['size']
                s = sizes.get(key, (0, 0))
                sizes[key] = (max(s[0], w), max(s[1], h))
        self._pool_sizes = sizes
        for key, (w, h) in sizes.items():
            pl = self.pools[key[1]]
            reqs.append((key, w * pl.get('slack', 1.0), h, pl['density'], pl['mat'], pl['p']))
        return reqs

    @staticmethod
    def _pack(sizes, S):
        """Skyline bottom-left packer. sizes: list of (w,h) px. Returns positions or None."""
        order = sorted(range(len(sizes)), key=lambda i: (-sizes[i][1], -sizes[i][0]))
        pos = [None] * len(sizes)
        sky = [[0, 0, S]]  # segments [x, y, w]
        for i in order:
            w, h = sizes[i]
            if w > S or h > S:
                return None
            best = None
            for k in range(len(sky)):
                x = sky[k][0]
                if x + w > S:
                    break
                y, rem, j = 0, w, k
                while rem > 0:
                    y = max(y, sky[j][1])
                    rem -= sky[j][2]
                    j += 1
                if y + h > S:
                    continue
                if best is None or (y, x) < (best[0], best[1]):
                    best = (y, x, k)
            if best is None:
                return None
            y, x, k = best
            pos[i] = (x, y)
            # update skyline
            new_seg = [x, y + h, w]
            out = []
            for seg in sky:
                sx, sy, sw = seg
                ex = sx + sw
                if ex <= x or sx >= x + w:
                    out.append(seg)
                    continue
                if sx < x:
                    out.append([sx, sy, x - sx])
                if ex > x + w:
                    out.append([x + w, sy, ex - (x + w)])
            out.append(new_seg)
            out.sort(key=lambda a: a[0])
            merged = []
            for seg in out:
                if merged and merged[-1][1] == seg[1] and merged[-1][0] + merged[-1][2] == seg[0]:
                    merged[-1][2] += seg[2]
                else:
                    merged.append(seg)
            sky = merged
        return pos

    def build_atlas(self, S=2048, pad=6, max_ppm=1100, log=print):
        reqs = self._requests()
        lo, hi = 20.0, float(max_ppm)

        def px(r, ppm):
            d = ppm * r[3]
            return (int(math.ceil(r[1] * d)) + 2 * pad, int(math.ceil(r[2] * d)) + 2 * pad)
        best = None
        for _ in range(30):
            mid = (lo + hi) / 2
            pos = self._pack([px(r, mid) for r in reqs], S)
            if pos is not None:
                lo, best = mid, (mid, pos)
            else:
                hi = mid
        ppm, pos = best
        self.ppm = ppm
        log('%s: %d rects, base ppm %.0f px/m' % (self.name, len(reqs), ppm))
        col = np.zeros((S, S, 3), F)
        nrm = np.zeros((S, S, 3), F)
        rough = np.ones((S, S), F) * 0.8
        metal = np.zeros((S, S), F)
        filled = np.zeros((S, S), bool)
        place = {}
        from swatch import height_to_normal
        for r, (x, y) in zip(reqs, pos):
            key, wm, hm, dens, mat, p = r
            d = ppm * dens
            wpx, hpx = px(r, ppm)
            seed = (zlib.crc32(repr(key).encode()) + self.seed * 7919) & 0xffffffff
            rng = np.random.default_rng(seed)
            q = dict(p)
            q['_pad'] = pad
            res = GEN[mat](hpx, wpx, d, rng, q)
            nm = height_to_normal(res['hgt'], d, q.get('nstr', 1.6))
            col[y:y + hpx, x:x + wpx] = res['col']
            nrm[y:y + hpx, x:x + wpx] = nm
            rough[y:y + hpx, x:x + wpx] = res['rough']
            metal[y:y + hpx, x:x + wpx] = res['metal']
            filled[y:y + hpx, x:x + wpx] = True
            place[key] = (x, y, d, wm, hm)
        # background: mean colour, flat normal
        mc = col[filled].mean(0) if filled.any() else np.array([0.5, 0.5, 0.5], F)
        col[~filled] = mc
        nrm[~filled] = (0, 0, 1)
        self.place = place
        self.atlas = dict(col=col, nrm=nrm, rough=rough, metal=metal, S=S, pad=pad, fill=filled.mean())
        log('  atlas fill %.0f%%' % (100 * filled.mean()))
        # UVs
        prng = np.random.default_rng(self.seed + 99)
        for f in self.faces:
            key = f['ref']
            x, y, d, wm, hm = place[key]
            ou, ov = 0.0, 0.0
            if key[0] == 'pool':
                w, h = f['size']
                ou = prng.uniform(0, max(wm - w, 0))
                ov = prng.uniform(0, max(hm - h, 0))
            uvs = []
            for (u, v) in f['uvm']:
                X = x + pad + (u + ou) * d
                Y = y + pad + (hm - (v + ov)) * d
                uvs.append((X / S, 1 - Y / S))
            f['uv'] = uvs

    def stats(self):
        nv = len(self.verts)
        nf = len(self.faces)
        ntri = sum(len(f['vi']) - 2 for f in self.faces)
        keys = set()
        for fi, f in enumerate(self.faces):
            for vi, uv in zip(f['vi'], f.get('uv', f['uvm'])):
                keys.add((vi, 'S' if f['smooth'] else fi, round(uv[0], 5), round(uv[1], 5)))
        return dict(points=nv, faces=nf, tris=ntri, render_verts=len(keys))


def corrugated(m, origin, ax_len, ax_w, n, length, width, pitch, depth, segs, sk_top, sk_bot,
               profile='sine', thick=0.0012, phase=0.0, sag=None):
    """Corrugated/trapezoidal sheet. ax_w x ax_len should equal n (top normal)."""
    origin = np.asarray(origin, float)
    ax_len, ax_w, n = unit(ax_len), unit(ax_w), unit(n)
    nwav = width / pitch
    nx = max(2, int(round(nwav * segs)) + 1)
    xs = np.linspace(0, width, nx)
    t = xs / pitch + phase
    if profile == 'sine':
        d = depth / 2 * np.sin(2 * np.pi * t)
    else:  # trapezoid: flat crest 25%, flanks, flat trough
        f = t - np.floor(t)
        d = np.interp(f, [0, 0.12, 0.38, 0.62, 0.88, 1.0], [-1, -1, 1, 1, -1, -1]) * depth / 2
    ls = np.array([0.0, length])
    arc = np.concatenate([[0], np.cumsum(np.sqrt(np.diff(xs) ** 2 + np.diff(d) ** 2))])
    W = arc[-1]
    for side in (1, -1):
        off = d + side * thick / 2
        grid = np.array([[origin + ax_w * xs[i] + ax_len * ls[j] + n * off[i] for j in range(2)] for i in range(nx)])
        if side > 0:
            uv = np.array([[(ls[j], W - arc[i]) for j in range(2)] for i in range(nx)])
        else:
            uv = np.array([[(ls[j], arc[i]) for j in range(2)] for i in range(nx)])
        # orientation: grid (i,j) quad normal = ax_w x ax_len
        nat = np.cross(ax_w, ax_len)
        want = n * side
        flip = np.dot(nat, want) < 0
        m.surface(grid, sk_top if side > 0 else sk_bot, smooth=True, uv=uv, flip=flip)
    return W


def _frames_along(path):
    """Parallel-transport frames along a polyline. Returns tangents, normals, binormals."""
    path = np.asarray(path, float)
    n = len(path)
    T = []
    for i in range(n):
        a = path[max(i - 1, 0)]
        b = path[min(i + 1, n - 1)]
        T.append(unit(b - a))
    T = np.array(T)
    ref = np.array([0, 0, 1.0]) if abs(T[0][2]) < 0.9 else np.array([1.0, 0, 0])
    N = [unit(np.cross(T[0], ref))]
    for i in range(1, n):
        v = N[-1] - T[i] * np.dot(N[-1], T[i])
        N.append(unit(v))
    N = np.array(N)
    Bn = np.cross(T, N)
    return T, N, Bn


def tube(m, path, r, segs, sk, smooth=True, caps=True, cap_skin=None):
    """Round tube swept along a polyline."""
    path = np.asarray(path, float)
    T, N, Bn = _frames_along(path)
    ang = np.linspace(0, 2 * np.pi, segs + 1)
    L = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(path, axis=0), axis=1))])
    grid = np.array([[path[i] + (N[i] * math.cos(q) + Bn[i] * math.sin(q)) * r for q in ang] for i in range(len(path))])
    uv = np.array([[(L[i], (2 * np.pi - q) * r) for q in ang] for i in range(len(path))])
    # orientation: (i along path, j around) quad normal = T x d(ring)/dq -> outward? check and flip
    d_ring = grid[0, 1] - grid[0, 0]
    nat = np.cross(grid[1, 0] - grid[0, 0], d_ring)
    outward = grid[0, 0] - path[0]
    m.surface(grid, sk, smooth=smooth, uv=uv, flip=np.dot(nat, outward) < 0)
    if caps:
        cs = cap_skin or sk
        for i, sgn in ((0, -1), (len(path) - 1, 1)):
            ring = [path[i] + (N[i] * math.cos(q) + Bn[i] * math.sin(q)) * r for q in ang[:-1]]
            if np.dot(newell(ring), T[i] * sgn) < 0:
                ring = ring[::-1]
            m.begin()
            m.face(ring, cs)
    return L[-1]
