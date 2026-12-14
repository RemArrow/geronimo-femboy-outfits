"""Neck outline of all seven heads (UE cm space), saved for the choker."""
import json, struct, glob, os
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
pts = []
for f in glob.glob(f'{ROOT}/game/Geronimo/Content/Characters/Faces/*/SK_*_Head.glb'):
    b = open(f, 'rb').read(); n = struct.unpack('<I', b[12:16])[0]; j = json.loads(b[20:20+n]); data = b[28+n:]
    def acc(i):
        a = j['accessors'][i]; v = j['bufferViews'][a['bufferView']]
        t = {5126: '<f4', 5125: '<u4', 5123: '<u2'}[a['componentType']]
        w = {'SCALAR': 1, 'VEC3': 3}[a['type']]
        o = v.get('byteOffset', 0) + a.get('byteOffset', 0)
        stride = v.get('byteStride') or w * np.dtype(t).itemsize
        raw = np.frombuffer(data, 'u1', a['count'] * stride, o).reshape(a['count'], stride)[:, :w * np.dtype(t).itemsize]
        return np.frombuffer(raw.tobytes(), t).reshape(a['count'], w)
    for m in j['meshes']:
        for pr in m['primitives']:
            if j['materials'][pr['material']]['name'].endswith('Head'):
                P = acc(pr['attributes']['POSITION'])[np.unique(acc(pr['indices']))]
                pts.append(np.stack([P[:, 0], P[:, 2], P[:, 1]], 1) * 100)
P = np.concatenate(pts)
np.save(f'{ROOT}/build/neck.npy', P[(P[:, 2] > 148) & (P[:, 2] < 166)])
print(len(pts), 'heads')
for z in range(150, 164):
    s = P[(np.abs(P[:, 2] - z) < 0.5) & (np.abs(P[:, 0]) < 12)]
    print(z, len(s), 'x', s[:, 0].min().round(1), s[:, 0].max().round(1), 'y', s[:, 1].min().round(1), s[:, 1].max().round(1))
