"""Make a plugin's AssetRegistry.bin from the G4 Hoodie's (same three entries, names replaced)."""
import struct, sys
M = (1 << 64) - 1
K0, K1, K2 = 0xc3a5c85c97cb3127, 0xb492b66fbe98f273, 0x9ae16a3b2f90404f

# CityHash64 (the hash UE's name batches store, over the lower-cased name)
f64 = lambda s, i=0: struct.unpack_from('<Q', s, i)[0]
f32 = lambda s, i=0: struct.unpack_from('<I', s, i)[0]
rot = lambda v, n: ((v >> n) | (v << (64 - n))) & M if n else v
smix = lambda v: v ^ (v >> 47)
def h16(u, v, mul=0x9ddfea08eb382d69):
    a = ((u ^ v) * mul) & M; a ^= a >> 47
    b = ((v ^ a) * mul) & M; b ^= b >> 47
    return (b * mul) & M
def bswap(v): return int.from_bytes(v.to_bytes(8, 'little'), 'big')
def weak(s, i, a, b):
    w, x, y, z = (f64(s, i + 8 * k) for k in range(4))
    a = (a + w) & M; b = rot((b + a + z) & M, 21); c = a
    a = (a + x + y) & M; b = (b + rot(a, 44)) & M
    return (a + z) & M, (b + c) & M

def city64(s):
    n = len(s)
    if n <= 16:
        if n >= 8:
            mul = (K2 + n * 2) & M; a = (f64(s) + K2) & M; b = f64(s, n - 8)
            c = (rot(b, 37) * mul + a) & M; d = ((rot(a, 25) + b) * mul) & M
            return h16(c, d, mul)
        if n >= 4:
            mul = (K2 + n * 2) & M
            return h16((n + (f32(s) << 3)) & M, f32(s, n - 4), mul)
        if n:
            y = s[0] + (s[n >> 1] << 8); z = n + (s[n - 1] << 2)
            return (smix((y * K2 ^ z * K0) & M) * K2) & M
        return K2
    if n <= 32:
        mul = (K2 + n * 2) & M
        a = (f64(s) * K1) & M; b = f64(s, 8); c = (f64(s, n - 8) * mul) & M; d = (f64(s, n - 16) * K2) & M
        return h16((rot((a + b) & M, 43) + rot(c, 30) + d) & M, (a + rot((b + K2) & M, 18) + c) & M, mul)
    if n <= 64:
        mul = (K2 + n * 2) & M
        a = (f64(s) * K2) & M; b = f64(s, 8); c = f64(s, n - 24); d = f64(s, n - 32)
        e = (f64(s, 16) * K2) & M; f = (f64(s, 24) * 9) & M; g = f64(s, n - 8); h = (f64(s, n - 16) * mul) & M
        u = (rot((a + g) & M, 43) + (rot(b, 30) + c) * 9) & M
        v = (((a + g) ^ d) + f + 1) & M
        w = (bswap((u + v) * mul & M) + h) & M
        x = (rot((e + f) & M, 42) + c) & M
        y = ((bswap((v + w) * mul & M) + g) * mul) & M
        z = (e + f + c) & M
        a = (bswap(((x + z) * mul + y) & M) + b) & M
        b = (smix(((z + a) * mul + d + h) & M) * mul) & M
        return (b + x) & M
    x = f64(s, n - 40); y = (f64(s, n - 16) + f64(s, n - 56)) & M
    z = h16((f64(s, n - 48) + n) & M, f64(s, n - 24))
    v = weak(s, n - 64, n, z); w = weak(s, n - 32, (y + K1) & M, x)
    x = (x * K1 + f64(s)) & M
    i, left = 0, (n - 1) & ~63
    while left:
        x = (rot((x + y + v[0] + f64(s, i + 8)) & M, 37) * K1) & M
        y = (rot((y + v[1] + f64(s, i + 48)) & M, 42) * K1) & M
        x ^= w[1]; y = (y + v[0] + f64(s, i + 40)) & M
        z = (rot((z + w[0]) & M, 33) * K1) & M
        v = weak(s, i, (v[1] * K1) & M, (x + w[0]) & M)
        w = weak(s, i + 32, (z + w[1]) & M, (y + f64(s, i + 16)) & M)
        z, x = x, z
        i += 64; left -= 64
    return h16((h16(v[0], w[0]) + smix(y) * K1 + z) & M, (h16(v[1], w[1]) + x) & M)

def rewrite(b, renames):
    head = 16 + 4 + 4
    count, nbytes = struct.unpack_from('<II', b, head)
    algo = b[head + 8:head + 16]
    hashes = struct.unpack_from(f'<{count}Q', b, head + 16)
    lens = struct.unpack_from(f'>{count}H', b, head + 16 + 8 * count)
    p = head + 16 + 10 * count
    names = []
    for n in lens:
        assert n < 0x8000; names.append(b[p:p + n].decode()); p += n
    assert p == head + 16 + 10 * count + nbytes
    for name, h in zip(names, hashes):
        assert city64(name.lower().encode()) == h, f'hash check failed on {name}'
    missing = set(renames) - set(names)
    assert not missing, missing
    new = [renames.get(n, n).encode() for n in names]
    out = b[:head] + struct.pack('<II', count, sum(map(len, new))) + algo
    out += struct.pack(f'<{count}Q', *(city64(n.lower()) for n in new))
    out += struct.pack(f'>{count}H', *map(len, new)) + b''.join(new)
    return out + b[p:]

if __name__ == '__main__':
    src, dst, name, item, mesh = sys.argv[1:]
    plug = f'/{name}'
    old = {'/G4Hoodie': plug}
    for a, c in (('DA_Shirt_CryeG4Hoodie', item), ('SK_CryeG4Hoodie', mesh),
                 ('MI_G4Hoodie_Fabric', f'MI_{name}_Unused')):
        old[a] = c; old[f'/G4Hoodie/{a}'] = f'{plug}/{c}'
    open(dst, 'wb').write(rewrite(open(src, 'rb').read(), old))
    print(f'registry for {name} written')
