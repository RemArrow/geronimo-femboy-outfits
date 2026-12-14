"""Turns the game's no-kneepad Crye pants into shorts by rewriting the cooked mesh (no UE cook):
cuts every LOD at HEM, turns the hem inward, and adds bare legs as a second section using the body skin."""
import struct, re, sys, os, json
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from skm import *

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HEM = 57.0                      # cm above the floor (knee joint is ~50)
LEG_TOP, LEG_BOTTOM = 68.0, 13.0  # skin runs from inside the shorts to inside the boots
SEGMENTS = [20, 14, 10, 8]
# z (cm) -> radius (cm) of a bare leg, and extra bulge towards the back (calf)
PROFILE = [(13, 4.2, 0.0), (18, 4.0, 0.0), (23, 4.3, 0.2), (30, 5.3, 0.9), (36, 5.8, 1.1), (41, 5.3, 0.6),
           (46, 5.2, 0.0), (50, 5.7, 0.0), (55, 5.9, 0.0), (60, 6.6, 0.0), (68, 7.4, 0.0)]

def bones(uexp, names):
    """Component-space bone positions from the mesh's reference skeleton."""
    at = uexp.find(struct.pack('<I', 161)); r = R(uexp, at)
    n = r.u('i'); info = [r.u('iii') for _ in range(n)]
    assert r.u('i') == n
    pose = [np.array(r.u('10d')) for _ in range(n)]
    def mat(p):
        x, y, z, w = p[:4]
        m = np.eye(4)
        m[:3, :3] = [[1-2*(y*y+z*z), 2*(x*y-z*w), 2*(x*z+y*w)], [2*(x*y+z*w), 1-2*(x*x+z*z), 2*(y*z-x*w)],
                     [2*(x*z-y*w), 2*(y*z+x*w), 1-2*(x*x+y*y)]]
        m[:3, 3] = p[4:7]
        return m
    world = []
    for (name, num, parent), p in zip(info, pose):
        world.append(mat(p) if parent < 0 else world[parent] @ mat(p))
    return {names[i[0]]: w[:3, 3] for i, w in zip(info, world)}

class Mesh:
    """One LOD as growable per-vertex arrays."""
    def __init__(s, L):
        n = L['nverts']
        assert (L['isize'], L['tes'], L['ues'], L['ntex'], L['var'], L['idx16'], L['w16']) == (2, 8, 4, 1, 0, 0, 0)
        s.pos = list(np.frombuffer(L['pos'], '<f4').reshape(n, 3).astype(float))
        t = np.frombuffer(L['tan'], 'i1').reshape(n, 2, 4).astype(float) / 127
        s.tx, s.tz = list(t[:, 0, :3]), list(t[:, 1, :3])
        s.sign = list(np.sign(t[:, 1, 3]) + (t[:, 1, 3] == 0))
        s.uv = list(np.frombuffer(L['uv'], '<f2').reshape(n, 2).astype(float))
        k = L['maxinf']
        w = np.frombuffer(L['weights'], 'u1').reshape(n, 2 * k)
        s.w = [{int(b): int(v) for b, v in zip(row[:k], row[k:]) if v} for row in w]
        s.col = list(np.frombuffer(L['colors'], 'u1').reshape(n, 4))
        s.tris = np.frombuffer(L['indices'], '<u2').reshape(-1, 3).astype(int).tolist()

    def add(s, pos, tx, tz, sign, uv, w, col):
        for lst, v in zip((s.pos, s.tx, s.tz, s.sign, s.uv, s.w, s.col), (pos, tx, tz, sign, uv, w, col)):
            lst.append(v)
        return len(s.pos) - 1

def unit(v):
    n = np.linalg.norm(v)
    return v / n if n > 1e-9 else np.array([0.0, 0.0, 1.0])

def pack_weights(w, k):
    top = sorted(((v, b) for b, v in w.items() if v > 0), reverse=True)[:k]
    total = sum(v for v, _ in top)
    q = [int(round(v * 255 / total)) for v, _ in top]
    q[0] += 255 - sum(q)
    idx = [b for _, b in top]
    return bytes(idx + [0] * (k - len(idx)) + q + [0] * (k - len(q)))

def blend(a, b, t):
    out = {}
    for src, k in ((a, 1 - t), (b, t)):
        for bone, v in src.items():
            out[bone] = out.get(bone, 0) + v * k
    return out

def cut(m, z):
    """Keep what is above z, splitting the triangles that cross it. Returns (tris, boundary edges)."""
    cache, out, edges = {}, [], []
    def split(a, b):
        key = (min(a, b), max(a, b))
        if key not in cache:
            i, j = key
            t = (z - m.pos[i][2]) / (m.pos[j][2] - m.pos[i][2])
            lerp = lambda l: l[i] + (l[j] - l[i]) * t
            p = lerp(m.pos); p[2] = z
            cache[key] = m.add(p, unit(lerp(m.tx)), unit(lerp(m.tz)), m.sign[i], lerp(m.uv), blend(m.w[i], m.w[j], t), m.col[i])
        return cache[key]
    for tri in m.tris:
        if len(set(tri)) < 3: continue
        above = [m.pos[i][2] > z for i in tri]
        if all(above): out.append(tri); continue
        if not any(above): continue
        poly, new = [], []
        for k in range(3):
            a, b = tri[k], tri[(k + 1) % 3]
            if above[k]: poly.append(a)
            if above[k] != above[(k + 1) % 3]:
                c = split(a, b); poly.append(c); new.append((c, above[k]))
        for k in range(1, len(poly) - 1): out.append([poly[0], poly[k], poly[k + 1]])
        # boundary edge in the winding order of the kept polygon: (leaving vertex -> entering vertex)
        leave = [c for c, was in new if was][0]; enter = [c for c, was in new if not was][0]
        edges.append((leave, enter))
    return out, edges

def facing(m, tris):
    """+1 if the game's winding makes cross(b-a, c-a) point along the vertex normals, else -1."""
    s = 0.0
    for a, b, c in tris:
        s += np.dot(unit(np.cross(m.pos[b] - m.pos[a], m.pos[c] - m.pos[a])), unit(m.tz[a] + m.tz[b] + m.tz[c]))
    return 1 if s > 0 else -1

def axis_point(B, side, z):
    hip, knee, ankle = (B[f'{n}_{side}'] for n in ('thigh', 'calf', 'foot'))
    a, b = (hip, knee) if z >= knee[2] else (knee, ankle)
    t = (z - b[2]) / (a[2] - b[2])
    return b + (a - b) * t

def build_lod(L, B, lod):
    m = Mesh(L)
    kept, edges = cut(m, HEM)
    front = facing(m, kept)
    zs = [p[0] for p in PROFILE]
    radius = lambda z: 1.1 * np.interp(z, zs, [p[1] for p in PROFILE])
    bulge = lambda z: np.interp(z, zs, [p[2] for p in PROFILE])
    side_of = lambda p: 'l' if (p[0] > 0) == (B['thigh_l'][0] > 0) else 'r'
    # which way is "back": the toes (ball bone) are forward of the ankle
    fwd = B['ball_l'] - B['foot_l']; fwd[2] = 0; fwd = unit(fwd)

    # --- hem: turn the open end inwards and up, so nothing looks hollow from below
    inner = {}
    def hem_vert(i, up):
        if (i, up) not in inner:
            p = m.pos[i]; c = axis_point(B, side_of(p), HEM + up)
            d = p - axis_point(B, side_of(p), HEM); d[2] = 0; d = unit(d)
            r = radius(HEM + up) + 0.35
            q = c + d * r; q[2] = HEM + up
            n = -d
            inner[(i, up)] = m.add(q, unit(np.cross([0, 0, 1], n)), n, m.sign[i], m.uv[i] + np.array([0, -0.012 - 0.002 * up]),
                                   dict(m.w[i]), m.col[i])
        return inner[(i, up)]
    lining = []
    for a, b in edges:
        rows = [(a, b), (hem_vert(a, 0.6), hem_vert(b, 0.6)), (hem_vert(a, 7.0), hem_vert(b, 7.0))]
        for (p, q), (u, v) in zip(rows, rows[1:]):
            # continue the surface past the cut edge a->b: neighbours traverse it b->a
            lining += [[q, p, u], [q, u, v]]
    cloth = kept + lining

    # --- legs
    original = [i for i in range(L['nverts'])]
    def skin_weights(p):
        side = side_of(p)
        near = sorted((np.sum((m.pos[i] - p) ** 2), i) for i in original if side_of(m.pos[i]) == side and abs(m.pos[i][2] - p[2]) < 9)
        if not near:
            near = sorted((np.sum((m.pos[i] - p) ** 2), i) for i in original if side_of(m.pos[i]) == side)
        out, total = {}, 0.0
        for d2, i in near[:6]:
            k = 1 / (d2 + 1.0); total += k
            for bone, v in m.w[i].items(): out[bone] = out.get(bone, 0) + v * k
        return {b: v / total for b, v in out.items()}

    seg = SEGMENTS[lod]
    step = [2.5, 4.0, 6.0, 9.0][lod]
    rings = np.linspace(LEG_BOTTOM, LEG_TOP, int((LEG_TOP - LEG_BOTTOM) / step) + 2)
    skin_start = len(m.pos)
    skin = []
    for side in 'lr':
        lat = unit(np.cross([0, 0, 1], fwd))
        grid = []
        for z in rings:
            c = axis_point(B, side, z); row = []
            for k in range(seg):
                th = 2 * np.pi * k / seg
                d = fwd * np.cos(th) + lat * np.sin(th)
                r = radius(z) + bulge(z) * max(0.0, -np.cos(th)) ** 2
                p = c + d * r; p[2] = z
                # UVs: a smooth patch of the MetaHuman body texture, mirrored front/back so there is no seam
                u = 0.075 + 0.17 * abs(k / seg * 2 - 1)
                v = 0.74 - 0.24 * (z - LEG_BOTTOM) / (LEG_TOP - LEG_BOTTOM)
                row.append((p, np.array([u, v]), th, d))
            grid.append(row)
        ids = []
        for j, row in enumerate(grid):
            line = []
            for k, (p, uv, th, d) in enumerate(row):
                dk = row[(k + 1) % seg][0] - row[(k - 1) % seg][0]
                dz = grid[min(j + 1, len(grid) - 1)][k][0] - grid[max(j - 1, 0)][k][0]
                n = unit(np.cross(dk, dz))
                if np.dot(n, d) < 0: n = -n
                # tangent follows +U; binormal sign from the direction of +V
                du = -1.0 if k < seg / 2 else 1.0
                t = unit(dk * du - n * np.dot(n, dk * du))
                dv = -dz
                sign = 1.0 if np.dot(np.cross(n, t), dv) > 0 else -1.0
                line.append(m.add(p, t, n, sign, uv, skin_weights(p), np.array([255, 255, 255, 255], 'u1')))
            ids.append(line)
        for j in range(len(rings) - 1):
            for k in range(seg):
                a, b, c, d = ids[j][k], ids[j][(k + 1) % seg], ids[j + 1][(k + 1) % seg], ids[j + 1][k]
                for tri in ([a, b, c], [a, c, d]):
                    n = np.cross(m.pos[tri[1]] - m.pos[tri[0]], m.pos[tri[2]] - m.pos[tri[0]])
                    if np.dot(n, sum(m.tz[i] for i in tri)) * front < 0: tri[1], tri[2] = tri[2], tri[1]
                    skin.append(tri)

    # --- drop unused vertices; cloth first, then skin, so each section is one vertex range
    used_c = sorted({i for t in cloth for i in t}); used_s = sorted({i for t in skin for i in t})
    assert not set(used_c) & set(used_s)
    order = used_c + used_s
    remap = {old: new for new, old in enumerate(order)}
    n = len(order); assert n < 65535
    P = np.array([m.pos[i] for i in order], '<f4')
    tan = np.zeros((n, 2, 4))
    for k, i in enumerate(order):
        tan[k, 0, :3] = m.tx[i]; tan[k, 0, 3] = 1; tan[k, 1, :3] = m.tz[i]; tan[k, 1, 3] = m.sign[i]
    ct = np.array([remap[i] for t in cloth for i in t], '<u2'); sk = np.array([remap[i] for t in skin for i in t], '<u2')

    s0 = L['sections'][0]
    cloth_sec = dict(s0, tris=len(cloth), nverts=len(used_c))
    skin_sec = dict(s0, mat=1, base=len(ct), tris=len(skin), basevert=len(used_c), nverts=len(used_s))
    weights = b''.join(pack_weights(m.w[i], L['maxinf']) for i in order)
    new = dict(L, sections=[cloth_sec, skin_sec], indices=ct.tobytes() + sk.tobytes(), nverts=n, pos=P.tobytes(),
               tan=np.clip(np.round(tan * 127), -127, 127).astype('i1').tobytes(),
               uv=np.array([m.uv[i] for i in order], '<f2').tobytes(), weights=weights, nbones=n * L['maxinf'],
               colors=np.array([m.col[i] for i in order], 'u1').tobytes())
    print(f'  LOD{lod}: cloth {len(cloth)} tris / {len(used_c)} verts, skin {len(skin)} / {len(used_s)}; hem edges {len(edges)}')
    return new

def write_lod(L):
    head = L['strip'] + W('ii', L['cookedout'], L['inlined']) + warr(2, L['required'])
    head += W('i', len(L['sections'])) + b''.join(write_section(s) for s in L['sections']) + warr(2, L['active']) + W('I', L['buffsize'])
    st = L['sstrip'] + W('B', L['isize']) + wbulk(L['isize'], L['indices'])
    st += W('II', L['pstride'], L['nverts']) + wbulk(L['pstride'], L['pos'])
    st += L['vstrip'] + W('IIii', L['ntex'], L['nverts'], L['fulluv'], L['hightan']) + wbulk(L['tes'], L['tan']) + wbulk(L['ues'], L['uv'])
    st += L['wstrip'] + W('iIIIii', L['var'], L['maxinf'], L['nbones'], L['nverts'], L['idx16'], L['w16']) + wbulk(L['wes'], L['weights'])
    st += L['lstrip'] + W('i', L['nlookup']) + wbulk(L['les'], L['lookup'])
    col = L['cstrip'] + W('II', L['cstride'], L['nverts']) + wbulk(L['cstride'], L['colors'])
    return head, st, col

def buffers_len(L):
    return sum(len(L[k]) for k in ('indices', 'pos', 'tan', 'uv', 'weights', 'colors'))

def convert(src, dst_dir, name, names):
    old = open(src + '.uexp', 'rb').read()
    base = os.path.join(dst_dir, name)
    convert_package(old, base, bones(old, names), build_lod)

def convert_package(old, base, B, make_lod):
    info = json.load(open(base + '.json'))
    starts = [x.start() for x in re.finditer(re.escape(struct.pack('<I', 4)) + b'..' + re.escape(struct.pack('<II', 0, 1)), old, re.S)]
    assert len(starts) == 1
    at = starts[0] + 4
    out, pos, tail_len = bytearray(old[:at]), at, None
    for lod in range(4):
        L = read_lod(R(old, pos))
        head, st, col = write_lod(L)
        end = pos + len(head) + len(st) + len(col)
        assert head + st + col == old[pos:end], f'LOD{lod} does not round-trip'
        if lod < 3:
            nxt = re.search(re.escape(struct.pack('<II', 0, 1)), old[end:end + 4000], re.S)
            tail = old[end:end + nxt.start() - 2]; tail_len = len(tail)
            assert tail_len < 200, 'data after the LOD (morph targets?) that indexes vertices'
        else:
            tail = old[end:end + tail_len]
        new = make_lod(L, B, lod)
        new['buffsize'] = L['buffsize'] + buffers_len(new) - buffers_len(L)
        head, st, col = write_lod(new)
        out += head + st + col + tail
        pos = end + tail_len
    out += old[pos:]

    # second material slot: the body skin, slot name MI_Body so the gear manager gives it the face's skin
    nb = struct.pack('<I', 161); ref = out.find(nb)
    count_at = ref - 48
    assert struct.unpack_from('<i', out, count_at)[0] == 1, 'material list not where expected'
    first = bytes(out[count_at + 4:ref])
    second = W('i', info['import']) + W('ii', info['slot'], 0) + first[12:]
    out[count_at:ref] = W('i', 2) + first + second

    ua = bytearray(open(base + '.uasset', 'rb').read())
    old_size, new_size = len(old) - 4, len(out) - 4
    for before, after in ((old_size, new_size), (len(ua) + old_size, len(ua) + new_size)):
        hits = [x.start() for x in re.finditer(re.escape(struct.pack('<q', before)), bytes(ua))]
        assert len(hits) == 1, (before, hits)
        struct.pack_into('<q', ua, hits[0], after)
    open(base + '.uasset', 'wb').write(ua)
    open(base + '.uexp', 'wb').write(out)

if __name__ == '__main__':
    game = os.path.expanduser('~/geronimo-tools/legacy/Geronimo/Content/Characters/Pants')
    for g in ('G3', 'G4'):
        print(g)
        names = json.load(open(f'{ROOT}/build/{g}.names.json'))['names']
        convert(f'{game}/Crye{g}/SK_Crye{g}Pants_NoKnees', f'{ROOT}/build/legacy/{g}/Geronimo/Mods/Crye{g}Shorts/Content',
                f'SK_Crye{g}Shorts', names)
