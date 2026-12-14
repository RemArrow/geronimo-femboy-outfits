"""Read/write the cooked UE 5.7 skeletal mesh render data (LODs inline) of a legacy .uexp."""
import struct, re

class R:
    def __init__(s, b, p=0): s.b, s.p = b, p
    def raw(s, n):
        v = s.b[s.p:s.p+n]; s.p += n; assert len(v) == n; return v
    def u(s, f):
        v = struct.unpack_from('<'+f, s.b, s.p); s.p += struct.calcsize('<'+f); return v[0] if len(v) == 1 else v
    def arr(s, size):
        n = s.u('i'); assert 0 <= n < 3_000_000, (n, s.p); return n, s.raw(n*size)
    def bulk(s):
        es, n = s.u('ii'); assert 0 <= es < 4096 and 0 <= n < 3_000_000, (es, n, s.p); return es, s.raw(es*n)

def W(f, *v): return struct.pack('<'+f, *v)
def warr(size, d): return W('i', len(d)//size) + d
def wbulk(es, d): return W('ii', es, len(d)//es if es else 0) + d

def read_section(r):
    s = {}
    s['strip'] = r.raw(2)
    s['mat'], s['base'], s['tris'] = r.u('hii')
    s['recompute'] = r.u('i'); s['mask'] = r.u('B')
    s['shadow'], s['rt'], s['basevert'] = r.u('iiI')
    n = r.u('i'); assert n in (0, 1) or n < 8, n
    s['cloth'] = [r.arr(64)[1] for _ in range(n)]
    assert not any(s['cloth']), 'cloth'
    s['bonemap'] = list(struct.unpack('<%dH' % (len(d := r.arr(2)[1])//2), d))
    s['nverts'], s['maxinf'] = r.u('ii')
    s['clothidx'] = r.u('h'); s['clothdata'] = r.raw(20)
    if not s['strip'][1] & 1: s['dup1'] = r.arr(4)[1]; s['dup2'] = r.arr(8)[1]
    s['disabled'] = r.u('i')
    return s

def write_section(s):
    o = s['strip'] + W('hii', s['mat'], s['base'], s['tris']) + W('iB', s['recompute'], s['mask'])
    o += W('iiI', s['shadow'], s['rt'], s['basevert']) + W('i', len(s['cloth'])) + b''.join(W('i', 0) for _ in s['cloth'])
    o += warr(2, W('%dH' % len(s['bonemap']), *s['bonemap'])) + W('ii', s['nverts'], s['maxinf'])
    o += W('h', s['clothidx']) + s['clothdata'] 
    if 'dup1' in s: o += warr(4, s['dup1']) + warr(8, s['dup2'])
    o += W('i', s['disabled'])
    return o

def read_lod(r):
    L = {'strip': r.raw(2)}
    L['cookedout'], L['inlined'] = r.u('ii'); assert (L['cookedout'], L['inlined']) == (0, 1)
    L['required'] = r.arr(2)[1]
    L['sections'] = [read_section(r) for _ in range(r.u('i'))]
    L['active'] = r.arr(2)[1]
    L['buffsize'] = r.u('I')
    start = r.p
    L['sstrip'] = r.raw(2)
    L['isize'] = r.u('B'); L['indices'] = r.bulk()[1]
    L['pstride'], L['nverts'] = r.u('II'); L['pos'] = r.bulk()[1]
    L['vstrip'] = r.raw(2)
    L['ntex'], n2, L['fulluv'], L['hightan'] = r.u('IIii'); assert n2 == L['nverts']
    L['tes'], L['tan'] = r.bulk(); L['ues'], L['uv'] = r.bulk()
    L['wstrip'] = r.raw(2)
    L['var'], L['maxinf'], nbones, n3, L['idx16'], L['w16'] = r.u('iIIIii'); assert n3 == L['nverts'], n3
    L['wes'], L['weights'] = r.bulk()
    L['lstrip'] = r.raw(2); L['nlookup'] = r.u('i'); L['les'], L['lookup'] = r.bulk()
    L['nbones'] = nbones
    # everything after the skin weights (colours, profiles, ray tracing, morphs, attributes, half edges)
    L['tail_at'] = r.p; L['stream_start'] = start
    r.p = L['tail_at']
    L['cstrip'] = r.raw(2); L['cstride'], L['cn'] = r.u('II'); assert L['cstride'] == 4 and L['cn'] == L['nverts'], (L['cstride'], L['cn'])
    L['colors'] = r.bulk()[1]
    return L
