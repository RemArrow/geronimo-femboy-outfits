"""Dolphin gym shorts, pleated mini skirt and striped thigh-high socks, built into the jeans' cooked mesh.
One cloth section (the G3 shirt's texture slice: red = colour option/camo, blue = white trim, black = always
black) plus one bare-skin section."""
import struct, re, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skm import *
import build as b0
from build import ROOT, Mesh, unit, cut, facing, axis_point, pack_weights

# UV windows in slice 18 (u0, v0, width, height), found by flat-area search of its ID map
RED = (0.170, 0.277, 0.070, 0.070)
BLUE = (0.375, 0.780, 0.060, 0.060)
BLACK = (0.520, 0.800, 0.024, 0.024)

# bare leg: z -> radius (cm), calf bulge
PROFILE = [(13, 4.2, 0.0), (18, 4.0, 0.0), (23, 4.3, 0.2), (30, 5.3, 0.9), (36, 5.8, 1.1), (41, 5.3, 0.6), (46, 5.2, 0.0),
           (50, 5.7, 0.0), (55, 6.0, 0.0), (62, 6.9, 0.0), (70, 7.7, 0.0), (78, 8.4, 0.0), (86, 8.6, 0.0)]
LEG_BOTTOM, LEG_TOP = 13.0, 86.0
SOCK_TOP = 63.0
SOCK_STRIPES = [(54.6, 56.0), (57.2, 58.6), (59.8, 61.2)]
SKIRT_HEM = 74.0
SKIRT_STRIPES = [(75.4, 76.6), (78.0, 79.2)]
LEG_SEG = [20, 14, 10, 8]
SKIRT_SEG = [96, 64, 40, 24]
PLEATS = [16, 16, 10, 8]
WHITE_COL = np.array([255, 255, 255, 255], 'u1')

def tri_wave(x):
    return 1 - abs((x % 2.0) - 1)

def uv_in(win, a, b):
    """a, b are distances in window units; mirrored repeats keep the pattern continuous."""
    return np.array([win[0] + win[2] * tri_wave(a), win[1] + win[3] * tri_wave(b)])

class Builder:
    def __init__(s, L, B, lod):
        s.L, s.B, s.lod = L, B, lod
        s.m = Mesh(L)
        s.n0 = L['nverts']
        s.P0 = np.array(s.m.pos[:s.n0])
        s.tris0 = [list(t) for t in s.m.tris]
        s.front = facing(s.m, s.m.tris)
        fwd = B['ball_l'] - B['foot_l']; fwd[2] = 0; s.fwd = unit(fwd)
        s.lat = unit(np.cross([0, 0, 1], s.fwd))
        s.lx = 1.0 if B['thigh_l'][0] > 0 else -1.0
        s.cloth, s.skin = [], []

    def side(s, p):
        return 'l' if p[0] * s.lx > 0 else 'r'

    def weights_at(s, p, side=None):
        """The jeans' own skinning at the nearest vertices."""
        d = np.sum((s.P0 - p) ** 2, axis=1)
        if side:
            d = d + np.where((s.P0[:, 0] * s.lx > 0) == (side == 'l'), 0, 1e6)
        near = np.argsort(d)[:6]
        out, total = {}, 0.0
        for i in near:
            k = 1 / (d[i] + 4.0); total += k
            for bone, v in s.m.w[i].items(): out[bone] = out.get(bone, 0) + v * k
        return {bone: v / total for bone, v in out.items()}

    def vert(s, p, n, t, uv, w):
        n = unit(n); t = unit(t - n * np.dot(n, t))
        return s.m.add(np.array(p, float), t, n, 1.0, uv, w, WHITE_COL.copy())

    def tri(s, out, a, b, c, outward):
        """Append a triangle wound so that its front faces `outward`."""
        m = s.m
        n = np.cross(m.pos[b] - m.pos[a], m.pos[c] - m.pos[a])
        if np.dot(n, outward) * s.front < 0: b, c = c, b
        out.append([a, b, c])

    def strip(s, out, row_a, row_b):
        m = s.m
        n = len(row_a)
        for k in range(n):
            a, b, c, d = row_a[k], row_a[(k + 1) % n], row_b[(k + 1) % n], row_b[k]
            for t in ((a, b, c), (a, c, d)):
                s.tri(out, *t, sum(m.tz[i] for i in t))

    # ---------------------------------------------------------------- shorts
    def shorts(s, hem_of, trim, win):
        """The jeans cut along a curved hem, recoloured, with an optional white binding along it."""
        m = s.m
        def hem(p):
            side = s.side(p)
            d = p - axis_point(s.B, side, p[2]); d[2] = 0; d = unit(d)
            outward = np.array([s.lx if side == 'l' else -s.lx, 0, 0])
            return hem_of(max(0.0, float(np.dot(d, outward))))
        # cut() slices at one height, so shift every vertex down by its own hem height first
        hems = [hem(m.pos[i]) for i in range(s.n0)]
        for i in range(s.n0):
            m.pos[i] = m.pos[i] - np.array([0, 0, hems[i]])
        m.tris = [list(t) for t in s.tris0]
        kept, edges = cut(m, 0.0)
        for i in range(s.n0):
            m.pos[i] = m.pos[i] + np.array([0, 0, hems[i]])
        for i in range(s.n0, len(m.pos)):     # new vertices on the cut line
            m.pos[i] = m.pos[i] + np.array([0, 0, hem(m.pos[i])])
        for i in {i for t in kept for i in t}:
            p = m.pos[i]
            d = p - np.array([0, 2.3, p[2]])
            ang = np.arctan2(np.dot(d, s.lat), np.dot(d, s.fwd))
            m.uv[i] = uv_in(win, ang * 16 / 12.0, p[2] / 12.0)
        s.cloth += kept
        if trim:
            rows = {}
            def bind(i, up):
                if (i, up) not in rows:
                    p, n = m.pos[i], m.tz[i]
                    q = p + n * 0.35 + np.array([0, 0, up])
                    rows[(i, up)] = s.vert(q, n, m.tx[i], uv_in(BLUE, 0.3 + up * 0.2, 0.5), dict(m.w[i]))
                return rows[(i, up)]
            for a, c in edges:
                p0, p1, q1, q0 = bind(a, -0.1), bind(c, -0.1), bind(c, 1.5), bind(a, 1.5)
                for t in ((p0, p1, q1), (p0, q1, q0)):
                    s.tri(s.cloth, *t, sum(m.tz[i] for i in t))

    def drawstring(s):
        """Two flat white cords hanging from the front of the waistband."""
        front = s.P0[np.abs(s.P0[:, 0]) < 7]
        def surface(x, z):
            near = front[(np.abs(front[:, 0] - x) < 4) & (np.abs(front[:, 2] - z) < 4)]
            return float((near @ s.fwd).max()) if len(near) else 12.0
        for x0, x1, length in ((-1.4, -3.2, 13.0), (1.4, 2.6, 11.0)):
            prev = None
            for j in range(6):
                t = j / 5
                x = x0 + (x1 - x0) * t; z = 102.0 - length * t
                y = max(surface(x, z), surface(x, min(z + 3, 102))) + 0.7
                row = []
                for dx in (-0.35, 0.35):
                    p = s.fwd * y + np.array([x + dx, 0, z])
                    row.append(s.vert(p, s.fwd, np.array([1.0, 0, 0]), uv_in(BLUE, 0.5 + dx, t), s.weights_at(p)))
                if prev:
                    for tri in ((prev[0], prev[1], row[1]), (prev[0], row[1], row[0])):
                        s.tri(s.cloth, *tri, s.fwd)
                prev = row

    # ---------------------------------------------------------------- skirt
    def skirt(s):
        B = s.B
        seg, pleats = SKIRT_SEG[s.lod], PLEATS[s.lod]
        top = 106.0
        centre = np.array([0.0, 2.0, 0.0])
        rel = s.P0 - centre
        ang0 = np.arctan2(rel @ s.lat, rel @ s.fwd)
        rad0 = np.hypot(rel @ s.lat, rel @ s.fwd)
        rel1 = SHIRT - centre
        ang1 = np.arctan2(rel1 @ s.lat, rel1 @ s.fwd)
        rad1 = np.hypot(rel1 @ s.lat, rel1 @ s.fwd)
        def body(th, z):
            return max(jeans_body(th, z), shirt_body(th, z) if z > 98 else 0.0)
        def shirt_body(th, z):
            diff = np.abs(np.angle(np.exp(1j * (ang1 - th))))
            sel = (diff < 0.3) & (np.abs(SHIRT[:, 2] - z) < 4.0) & (np.abs(SHIRT[:, 0]) < 19.0)
            return float(rad1[sel].max()) if sel.any() else 0.0
        def jeans_body(th, z):
            diff = np.abs(np.angle(np.exp(1j * (ang0 - th))))
            sel = (diff < 0.3) & (np.abs(s.P0[:, 2] - z) < 4.0)
            return float(rad0[sel].max()) if sel.any() else 0.0
        ths = [2 * np.pi * k / seg for k in range(seg)]
        zs = [top, 103.0, 99.0, 93.0, 87.0, 82.0]
        for lo, hi in reversed(SKIRT_STRIPES):
            zs += [hi, lo]
        zs.append(SKIRT_HEM)
        # radius per ring: snug at the waist (under the shirt), a slight flare, never inside the body
        radii = []
        for j, z in enumerate(zs):
            t = max(0.0, (99.0 - z) / (99.0 - SKIRT_HEM))
            row = []
            for k, th in enumerate(ths):
                r = max(body(th, top - 1) + 0.6 + 3.0 * t, body(th, z) + 0.8)
                r += 0.6 * min(1.0, t * 1.6) * (2 * tri_wave(th * pleats / np.pi) - 1)
                if radii: r = max(r, radii[-1][k] - (1.5 if z > 90 else 0.0))
                row.append(r)
            radii.append(row)
        def point(j, k, inset):
            th = ths[k]
            d = s.fwd * np.cos(th) + s.lat * np.sin(th)
            return centre + d * (radii[j][k] - inset) + np.array([0, 0, zs[j]]), d
        def weight(p):
            # hips at the waist, following each thigh more towards the hem
            k = 0.75 * np.clip((96.0 - p[2]) / (96.0 - SKIRT_HEM), 0, 1)
            share = np.clip(0.5 + p[0] * s.lx / 16.0, 0, 1)
            out = {bone: v * (1 - k) for bone, v in s.weights_at(np.array([p[0] * 0.5, p[1], max(p[2], 96.0)])).items()}
            for side, amount in (('l', share), ('r', 1 - share)):
                for bone, v in s.weights_at(axis_point(B, side, 70.0), side).items():
                    out[bone] = out.get(bone, 0) + v * k * amount
            return out
        cache = {}
        def vertex(j, k, inner, win):
            key = (j, k, inner, win)
            if key not in cache:
                p, d = point(j, k, 0.25 if inner else 0.0)
                pa, _ = point(j, (k - 1) % seg, 0); pb, _ = point(j, (k + 1) % seg, 0)
                up, _ = point(max(j - 1, 0), k, 0); dn, _ = point(min(j + 1, len(zs) - 1), k, 0)
                n = unit(np.cross(pb - pa, dn - up))
                if np.dot(n, d) < 0: n = -n
                uv = uv_in(win, 8 * k / seg, (top - zs[j]) / 12.0) if win == RED else uv_in(win, 0.5, (zs[j] % 2) / 2)
                cache[key] = s.vert(p, -n if inner else n, pb - pa, uv, weight(p))
            return cache[key]
        for j in range(len(zs) - 1):
            mid = (zs[j] + zs[j + 1]) / 2
            stripe = BLUE if any(lo <= mid <= hi for lo, hi in SKIRT_STRIPES) else RED
            for inner in (False, True):
                win = RED if inner else stripe
                s.strip(s.cloth, [vertex(j, k, inner, win) for k in range(seg)], [vertex(j + 1, k, inner, win) for k in range(seg)])
        # close the edges at the waist and hem
        for j in (0, len(zs) - 1):
            edge = [(vertex(j, k, False, RED), vertex(j, k, True, RED)) for k in range(seg)]
            out = np.array([0, 0, 1.0 if j == 0 else -1.0])
            for k in range(seg):
                a, b = edge[k]; c, d = edge[(k + 1) % seg]
                s.tri(s.cloth, a, c, d, out); s.tri(s.cloth, a, d, b, out)

    # ---------------------------------------------------------------- legs and socks
    def legs(s, socks, limit, net=False):
        """limit(side, z, direction) -> the largest radius that stays inside the shorts."""
        B, seg = s.B, LEG_SEG[s.lod]
        step = [3.0, 4.5, 7.0, 10.0][s.lod]
        zs = {float(z) for z in np.round(np.linspace(LEG_BOTTOM, LEG_TOP, int((LEG_TOP - LEG_BOTTOM) / step) + 2), 2)}
        if socks:
            marks = [SOCK_TOP] + [z for stripe in SOCK_STRIPES for z in stripe]
            zs = {z for z in zs if min(abs(z - q) for q in marks) > 0.9} | set(marks)
        zs = sorted(zs)
        pz = [p[0] for p in PROFILE]
        def ring(side, z, extra):
            c = axis_point(B, side, z); out = []
            for k in range(seg):
                th = 2 * np.pi * k / seg
                d = s.fwd * np.cos(th) + s.lat * np.sin(th)
                r = np.interp(z, pz, [p[1] for p in PROFILE]) + np.interp(z, pz, [p[2] for p in PROFILE]) * max(0.0, -np.cos(th)) ** 2
                p = c + d * (min(r, limit(side, z, d)) + extra); p[2] = z
                out.append((p, d))
            return out
        for side in 'lr':
            weights = {}
            for lo, hi in zip(zs, zs[1:]):
                mid = (lo + hi) / 2
                sock = socks and mid < SOCK_TOP
                white = sock and any(a <= mid <= b for a, b in SOCK_STRIPES)
                rows = []
                for z in (lo, hi):
                    pts = ring(side, z, 0.25 if sock else 0.0)
                    if z not in weights:
                        weights[z] = [s.weights_at(p, side) for p, d in pts]
                    row = []
                    for k, (p, d) in enumerate(pts):
                        half = abs(k / seg * 2 - 1)
                        if sock:
                            uv = uv_in(BLUE if white else BLACK, half, z / 12.0)
                        else:
                            uv = np.array([0.075 + 0.17 * half, 0.74 - 0.24 * (z - LEG_BOTTOM) / (LEG_TOP - LEG_BOTTOM)])
                        row.append(s.vert(p, d, pts[(k + 1) % seg][0] - pts[(k - 1) % seg][0], uv, weights[z][k]))
                    rows.append(row)
                s.strip(s.cloth if sock else s.skin, rows[0], rows[1])
            if net:
                s.fishnet(side, limit)

    def fishnet(s, side, limit):
        """Two sets of thin black strands spiralling opposite ways over the bare leg: a diamond net."""
        strands, step, width = [(11, 1.5, 0.22), (8, 2.8, 0.3), (6, 4.5, 0.4), (4, 8.0, 0.55)][s.lod]
        cell = 3.6 * 11 / strands            # height of one diamond, cm
        k = 2 * np.pi / (strands * cell)
        pz = [p[0] for p in PROFILE]
        zs = np.linspace(17.0, LEG_TOP - 0.5, int((LEG_TOP - 17.5) / step) + 2)
        for turn in (1, -1):
            for i in range(strands):
                prev = None
                for z in zs:
                    th = 2 * np.pi * i / strands + turn * k * z
                    r = np.interp(z, pz, [p[1] for p in PROFILE])
                    r += np.interp(z, pz, [p[2] for p in PROFILE]) * max(0.0, -np.cos(th)) ** 2
                    r = min(r, limit(side, z, s.fwd * np.cos(th) + s.lat * np.sin(th))) + 0.25
                    c = axis_point(s.B, side, z)
                    row = []
                    for edge in (-0.5, 0.5):
                        a = th + edge * width * 1.4 / r
                        d = s.fwd * np.cos(a) + s.lat * np.sin(a)
                        q = c + d * r; q[2] = z
                        row.append((q, d))
                    w = s.weights_at(c + (s.fwd * np.cos(th) + s.lat * np.sin(th)) * r, side)
                    ids = [s.vert(q, d, row[1][0] - row[0][0], uv_in(BLACK, 0.5 + 0.3 * j, z / 12.0), w) for j, (q, d) in enumerate(row)]
                    if prev:
                        for tri in ((prev[0], prev[1], ids[1]), (prev[0], ids[1], ids[0])):
                            s.tri(s.cloth, *tri, sum(s.m.tz[v] for v in tri))
                    prev = ids

    # ---------------------------------------------------------------- crop top
    def crop_top(s):
        """The T-shirt cut off under the chest, a white band on the new hem, and a bare midriff."""
        m = s.m
        hem = 122.0
        m.tris = [list(t) for t in s.tris0]
        kept, edges = cut(m, hem)
        for i in {i for t in kept for i in t}:
            p = m.pos[i]
            ang = np.arctan2(p[0], p[1] - 2.0)
            m.uv[i] = uv_in(RED, ang * 16 / 12.0, p[2] / 12.0)
        s.cloth += kept
        rows = {}
        def bind(i, up):
            if (i, up) not in rows:
                p, n = m.pos[i], m.tz[i]
                rows[(i, up)] = s.vert(p + n * 0.3 + np.array([0, 0, up]), n, m.tx[i], uv_in(BLUE, 0.3 + up * 0.2, 0.5), dict(m.w[i]))
            return rows[(i, up)]
        for a, c in edges:
            p0, p1, q1, q0 = bind(a, -0.1), bind(c, -0.1), bind(c, 1.6), bind(a, 1.6)
            for t in ((p0, p1, q1), (p0, q1, q0)):
                s.tri(s.cloth, *t, sum(m.tz[i] for i in t))

    def midriff(s, hips):
        """Skin from inside the waistband to inside the top."""
        seg = [40, 28, 18, 14][s.lod]
        centre = np.array([0.0, 2.0, 0.0])
        def outline(P, z, th):
            trunk = P[np.abs(P[:, 0]) < 21] - centre
            ang = np.arctan2(trunk @ s.lat, trunk @ s.fwd)
            off = np.abs(np.angle(np.exp(1j * (ang - th))))
            for reach in (1.0, 2.0, 4.0):          # coarse LODs have few vertices: look wider
                sel = (off < 0.25 * reach) & (np.abs(trunk[:, 2] - z) < 3.5 * reach)
                if sel.any():
                    return float(np.hypot(trunk[sel] @ s.lat, trunk[sel] @ s.fwd).max())
            raise ValueError(f'no body outline at {z}')
        zs = [100.0, 104.0, 108.0, 113.0, 118.0, 122.0, 125.5]
        ths = [2 * np.pi * k / seg for k in range(seg)]
        low = np.array([outline(hips, 101.0, th) - 2.6 for th in ths])
        high = np.array([outline(s.P0, 122.0, th) - 1.2 for th in ths])
        radii = []
        for z, pinch in zip(zs, [0.0, 0.2, 1.2, 1.7, 1.1, 1.1, 2.2]):
            f = np.clip((z - 104.0) / 18.0, 0, 1)
            row = low * (1 - f) + high * f - pinch
            for _ in range(4):
                row = (np.roll(row, 1) + 2 * row + np.roll(row, -1)) / 4
            radii.append(row)
        rings = []
        for j, z in enumerate(zs):
            ring = []
            for k, th in enumerate(ths):
                d = s.fwd * np.cos(th) + s.lat * np.sin(th)
                p = centre + d * radii[j][k] + np.array([0, 0, z])
                # body texture: the belly patch, mirrored front to back so there is no seam
                side = np.sin(th) * radii[j][k]
                uv = np.array([0.5 + side * 0.0068, 0.345 - (z - 108.0) * 0.0062])
                t = np.cross([0, 0, 1], d)
                ring.append(s.vert(p, d, t, uv, s.weights_at(p)))
            rings.append(ring)
        for lower, upper in zip(rings, rings[1:]):
            s.strip(s.skin, lower, upper)

    # ---------------------------------------------------------------- choker
    def choker(s, neck):
        """A black band with silver spikes and an O-ring at the throat."""
        seg = [64, 40, 28, 18][s.lod]
        low, high = 154.3, 156.4
        centre = np.array([0.0, -0.4, 0.0])
        ths = [2 * np.pi * i / seg for i in range(seg)]
        def outline(z):
            """Radius of the neck around one height (the widest of the seven heads)."""
            rel = neck[np.abs(neck[:, 2] - z) < 0.45] - centre
            rel = rel[np.hypot(rel[:, 0], rel[:, 1]) < 10.5]
            ang = np.arctan2(rel @ s.lat, rel @ s.fwd)
            rad = np.hypot(rel @ s.lat, rel @ s.fwd)
            r = np.array([rad[np.abs(np.angle(np.exp(1j * (ang - th)))) < 0.2].max() for th in ths])
            for _ in range(3):
                r = (np.roll(r, 1) + 2 * r + np.roll(r, -1)) / 4
            return r + 0.12
        r_low, r_high = outline(low + 0.3), outline(high - 0.3)
        radii = (r_low + r_high) / 2
        taper = lambda i, z: r_low[i] + (r_high[i] - r_low[i]) * (z - low) / (high - low)
        out_dir = lambda th: s.fwd * np.cos(th) + s.lat * np.sin(th)
        def at(th, r, z):
            return centre + out_dir(th) * r + np.array([0, 0, z])
        def radius(th):
            return float(np.interp(th % (2 * np.pi), ths + [2 * np.pi], list(radii) + [radii[0]]))
        # band cross-section: rim at the skin, up and over the outer face, back to the skin
        section = [(-0.25, low), (0.15, low + 0.1), (0.28, low + 0.45), (0.28, high - 0.45), (0.15, high - 0.1), (-0.25, high)]
        for (o0, z0), (o1, z1) in zip(section, section[1:]):
            rows = []
            for off, z in ((o0, z0), (o1, z1)):
                rows.append([s.vert(at(th, taper(i, z) + off, z), out_dir(th), np.cross([0, 0, 1], out_dir(th)),
                                    uv_in(BLACK, 0.2 + 0.6 * tri_wave(i * 4 / seg), z / 6.0), s.weights_at(at(th, taper(i, z), z)))
                             for i, th in enumerate(ths)])
            s.strip(s.cloth, rows[0], rows[1])
        silver = uv_in(BLUE, 0.5, 0.5)
        def face(corners, outward, w):
            n = unit(np.cross(corners[1] - corners[0], corners[2] - corners[0]))
            if np.dot(n, outward) < 0: n = -n
            ids = [s.vert(q, n, corners[1] - corners[0], silver, w) for q in corners]
            s.tri(s.cloth, *ids, n)
        # spikes: square pyramids around the front and sides
        sides = [4, 4, 3, 3][s.lod]
        for deg in (-126, -102, -78, -54, -30, 30, 54, 78, 102, 126):
            th = np.radians(deg); d = out_dir(th); t = unit(np.cross([0, 0, 1], d))
            mid = (low + high) / 2
            base = at(th, radius(th) + 0.25, mid)
            tip = base + d * 1.05
            w = s.weights_at(at(th, radius(th), mid))
            ring = [base + (t * np.cos(a) + np.array([0, 0, 1.0]) * np.sin(a)) * 0.55 for a in np.linspace(0, 2 * np.pi, sides + 1)[:-1]]
            for i in range(sides):
                a, b = ring[i], ring[(i + 1) % sides]
                face([a, b, tip], (a + b) / 2 - base + d * 0.3, w)
        # the O-ring hanging from the front
        nu, nv = [(20, 8), (14, 6), (10, 4), (8, 3)][s.lod]
        hang = at(0.0, radius(0.0) + 0.65, low - 0.75)
        right = unit(np.cross([0, 0, 1], s.fwd)); up = np.array([0, 0, 1.0])
        w = s.weights_at(at(0.0, radius(0.0), low))
        grid = []
        for i in range(nu):
            a = 2 * np.pi * i / nu
            radial = right * np.cos(a) + up * np.sin(a)
            row = []
            for j in range(nv):
                b = 2 * np.pi * j / nv
                n = radial * np.cos(b) + s.fwd * np.sin(b)
                row.append(s.vert(hang + radial * 1.15 + n * 0.27, n, np.cross(s.fwd, radial), silver, w))
            grid.append(row)
        for i in range(nu):
            s.strip(s.cloth, grid[i], grid[(i + 1) % nu])
    # ---------------------------------------------------------------- assemble
    def finish(s):
        m, L = s.m, s.L
        used_c = sorted({i for t in s.cloth for i in t}); used_s = sorted({i for t in s.skin for i in t})
        assert not set(used_c) & set(used_s)
        order = used_c + used_s
        remap = {old: new for new, old in enumerate(order)}
        n = len(order); assert n < 65535
        tan = np.zeros((n, 2, 4))
        for k, i in enumerate(order):
            tan[k, 0, :3] = m.tx[i]; tan[k, 0, 3] = 1; tan[k, 1, :3] = m.tz[i]; tan[k, 1, 3] = m.sign[i]
        ct = np.array([remap[i] for t in s.cloth for i in t], '<u2'); sk = np.array([remap[i] for t in s.skin for i in t], '<u2')
        assert len(L['sections']) == 1
        s0 = L['sections'][0]
        sections = [dict(s0, tris=len(s.cloth), nverts=len(used_c))]
        if s.skin:
            sections.append(dict(s0, mat=1, base=len(ct), tris=len(s.skin), basevert=len(used_c), nverts=len(used_s)))
        new = dict(L, sections=sections,
                   indices=ct.tobytes() + sk.tobytes(), nverts=n, pos=np.array([m.pos[i] for i in order], '<f4').tobytes(),
                   tan=np.clip(np.round(tan * 127), -127, 127).astype('i1').tobytes(),
                   uv=np.array([m.uv[i] for i in order], '<f2').tobytes(),
                   weights=b''.join(pack_weights(m.w[i], L['maxinf']) for i in order), nbones=n * L['maxinf'],
                   colors=np.array([m.col[i] for i in order], 'u1').tobytes())
        print(f'  LOD{s.lod}: cloth {len(s.cloth)} tris / {len(used_c)} verts, skin {len(s.skin)} / {len(used_s)}')
        return new

def make(L, B, lod, kind, legwear, hips=None):
    s = Builder(L, B, lod)
    socks, net = legwear == 'socks', legwear == 'net'
    if kind == 'crop':
        s.crop_top()
        s.midriff(hips)
        return s.finish()
    if kind == 'choker':
        s.choker(np.load(f'{ROOT}/build/neck.npy'))
        return s.finish()
    P0 = s.P0
    def inside_jeans(side, z, d):
        c = axis_point(B, side, z)
        near = P0[(np.abs(P0[:, 2] - z) < 4) & ((P0[:, 0] * s.lx > 0) == (side == 'l'))] - c
        near[:, 2] = 0
        if not len(near): return 20.0
        along = near @ d
        across = np.linalg.norm(near - np.outer(along, d), axis=1)
        sel = (along > 0) & (across < 3.5)
        return float(along[sel].max()) - 0.6 if sel.any() else 20.0
    if kind == 'shorts':
        s.shorts(lambda outer: 74.0 + 8.0 * outer ** 2, trim=True, win=RED)
        s.drawstring()
        s.legs(socks, lambda side, z, d: inside_jeans(side, z, d) if z > 72 else 20.0, net)
    else:
        s.shorts(lambda outer: 77.0, trim=False, win=BLACK)     # black shorts under the skirt
        s.skirt()
        s.legs(socks, lambda side, z, d: inside_jeans(side, z, d) if z > 75 else 20.0, net)
    return s.finish()

ITEMS = {'GymShorts': ('shorts', None), 'GymShortsSocks': ('shorts', 'socks'), 'GymShortsFishnets': ('shorts', 'net'),
         'PleatedSkirt': ('skirt', None), 'PleatedSkirtSocks': ('skirt', 'socks'), 'PleatedSkirtFishnets': ('skirt', 'net'),
         'GothChoker': ('choker', None), 'CropTop': ('crop', None)}

if __name__ == '__main__':
    game = os.path.expanduser('~/geronimo-tools/legacy/Geronimo/Content/Characters')
    jeans = open(f'{game}/Pants/Jeans/SK_Jeans.uexp', 'rb').read()
    at = re.search(re.escape(struct.pack('<I', 4)) + b'..' + re.escape(struct.pack('<II', 0, 1)), jeans, re.S).start() + 4
    hips = np.frombuffer(read_lod(R(jeans, at))['pos'], '<f4').reshape(-1, 3).astype(float)
    global SHIRT
    shirt = open(f'{game}/Shirts/CryeG3/SK_CryeG3Shirt.uexp', 'rb').read()
    for m in re.finditer(re.escape(struct.pack('<I', 4)) + b'..' + re.escape(struct.pack('<II', 0, 1)), shirt, re.S):
        try:
            SHIRT = np.frombuffer(read_lod(R(shirt, m.start() + 4))['pos'], '<f4').reshape(-1, 3).astype(float)
            break
        except Exception:
            continue
    for item, (kind, legwear) in ITEMS.items():
        print(item)
        src = {'choker': f'{game}/Helmets/Accessories/SK_Balaclava', 'crop': f'{game}/Shirts/TShirt/SK_TShirt_In'}.get(kind, f'{game}/Pants/Jeans/SK_Jeans')
        old = open(src + '.uexp', 'rb').read()
        names = json.load(open(f'{ROOT}/build/{item}.names.json'))['names']
        base = f'{ROOT}/build/legacy/{item}/Geronimo/Mods/{item}/Content/SK_{item}'
        b0.convert_package(old, base, b0.bones(old, names), lambda L, B, lod: make(L, B, lod, kind, legwear, hips))
