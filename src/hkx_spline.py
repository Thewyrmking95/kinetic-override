"""Decode Skyrim SE (Havok 2010.2, 64-bit) spline-compressed animation .hkx files.

Usage: hkx_spline.py clip.hkx [out.json]
       hkx_spline.py -skeleton skeleton.hkx
Gives per track: per frame local translation (x,y,z) and rotation (x,y,z,w).
Tracks follow the bone order of the skeleton the clip was made for.
"""
import json, math, struct, sys


def read_packfile(d):
    nsec = struct.unpack_from('<i', d, 0x14)[0]
    secs = []
    off = 0x40
    for _ in range(nsec):
        name = d[off:off + 19].split(b'\0')[0].decode()
        v = struct.unpack_from('<7I', d, off + 20)
        secs.append((name, v))
        off += 48
    return secs


class Pack:
    def __init__(self, d):
        self.d = d
        secs = read_packfile(d)
        self.cls = next(s for s in secs if s[0] == '__classnames__')[1]
        self.data = next(s for s in secs if s[0] == '__data__')[1]
        base, loc, glo, virt, exp = self.data[0], self.data[1], self.data[2], self.data[3], self.data[4]
        self.base = base
        self.ptr = {}
        for o in range(base + loc, base + glo, 8):
            s, t = struct.unpack_from('<II', d, o)
            if s != 0xFFFFFFFF:
                self.ptr[s] = t
        for o in range(base + glo, base + virt, 12):
            s, _, t = struct.unpack_from('<III', d, o)
            if s != 0xFFFFFFFF:
                self.ptr[s] = t
        self.objects = []
        for o in range(base + virt, base + exp, 12):
            s, _, n = struct.unpack_from('<III', d, o)
            if s != 0xFFFFFFFF:
                p = self.cls[0] + n
                self.objects.append((s, d[p:d.index(b'\0', p)].decode()))

    def u32(self, o): return struct.unpack_from('<I', self.d, self.base + o)[0]
    def i32(self, o): return struct.unpack_from('<i', self.d, self.base + o)[0]
    def f32(self, o): return struct.unpack_from('<f', self.d, self.base + o)[0]

    def array(self, o):
        return self.ptr.get(o), self.i32(o + 8)

    def cstr(self, o):
        p = self.ptr.get(o)
        if p is None:
            return None
        a = self.base + p
        return self.d[a:self.d.index(b'\0', a)].decode('latin1')


ROT_SIZE = {0: 4, 1: 5, 2: 6, 3: 3, 4: 2, 5: 16}
ROT_ALIGN = {0: 4, 1: 1, 2: 2, 3: 1, 4: 2, 5: 4}


def quat40(b):
    v = int.from_bytes(b[:5], 'little')
    f = 0.000345436
    c = [((v >> s) & 0xFFF) - 2047 for s in (0, 12, 24)]
    c = [x * f for x in c]
    shift = (v >> 36) & 3
    w = math.sqrt(max(0.0, 1.0 - sum(x * x for x in c)))
    if (v >> 38) & 1:
        w = -w
    c.insert(shift, w)
    return c


def quat48(b):
    x, y, z = struct.unpack_from('<hhh', b, 0)
    f = 0.000043161
    mask = 0x7FFF
    shift = ((y >> 14) & 2) | ((x >> 15) & 1)
    neg = (z >> 15) & 1
    c = [((x & mask) - (mask >> 1)) * f, ((y & mask) - (mask >> 1)) * f, ((z & mask) - (mask >> 1)) * f]
    w = math.sqrt(max(0.0, 1.0 - sum(t * t for t in c)))
    if neg:
        w = -w
    c.insert(shift, w)
    return c


def find_span(knots, degree, n, t):
    if t >= knots[n + 1]:
        return n
    lo, hi = degree, n + 1
    mid = (lo + hi) // 2
    while t < knots[mid] or t >= knots[mid + 1]:
        if t < knots[mid]:
            hi = mid
        else:
            lo = mid
        mid = (lo + hi) // 2
    return mid


def bspline(knots, degree, cps, t):
    n = len(cps) - 1
    span = find_span(knots, degree, n, t)
    N = [1.0] + [0.0] * degree
    left = [0.0] * (degree + 1)
    right = [0.0] * (degree + 1)
    for i in range(1, degree + 1):
        left[i] = t - knots[span + 1 - i]
        right[i] = knots[span + i] - t
        saved = 0.0
        for j in range(i):
            den = right[j + 1] + left[i - j]
            tmp = N[j] / den if den else 0.0
            N[j] = saved + right[j + 1] * tmp
            saved = left[i - j] * tmp
        N[i] = saved
    dim = len(cps[0])
    out = [0.0] * dim
    for i in range(degree + 1):
        cp = cps[span - degree + i]
        for k in range(dim):
            out[k] += N[i] * cp[k]
    return out


class Reader:
    def __init__(self, b, o):
        self.b, self.o = b, o

    def align(self, a, base):
        r = (self.o - base) % a
        if r:
            self.o += a - r

    def take(self, fmt):
        v = struct.unpack_from('<' + fmt, self.b, self.o)
        self.o += struct.calcsize('<' + fmt)
        return v


def read_vec(r, base, quant, flags, default):
    """Position or scale channel. Returns a function frame -> [x,y,z]."""
    spline = [(flags >> (4 + i)) & 1 for i in range(3)]
    static = [(flags >> i) & 1 for i in range(3)]
    if any(spline):
        n, deg = r.take('HB')
        knots = list(r.take('%dB' % (n + deg + 2)))
        r.align(4, base)
        lo, hi, const = [0] * 3, [0] * 3, list(default)
        for i in range(3):
            if spline[i]:
                lo[i], hi[i] = r.take('ff')
            elif static[i]:
                const[i] = r.take('f')[0]
        cps = []
        for _ in range(n + 1):
            p = list(const)
            for i in range(3):
                if spline[i]:
                    if quant == 0:
                        p[i] = lo[i] + (hi[i] - lo[i]) * r.take('B')[0] / 255.0
                    else:
                        p[i] = lo[i] + (hi[i] - lo[i]) * r.take('H')[0] / 65535.0
            cps.append(p)
        r.align(4, base)
        return lambda t: bspline(knots, deg, cps, t)
    const = list(default)
    for i in range(3):
        if static[i]:
            const[i] = r.take('f')[0]
    r.align(4, base)
    return lambda t: const


def read_quat_raw(r, quant):
    size = ROT_SIZE[quant]
    b = r.b[r.o:r.o + size]
    r.o += size
    if quant == 1:
        return quat40(b)
    if quant == 2:
        return quat48(b)
    if quant == 5:
        return list(struct.unpack('<4f', b))
    raise ValueError('rotation quantization %d not handled' % quant)


def norm(q):
    n = math.sqrt(sum(x * x for x in q)) or 1.0
    return [x / n for x in q]


def read_rot(r, base, quant, flags):
    if flags & 0xF0:
        n, deg = r.take('HB')
        knots = list(r.take('%dB' % (n + deg + 2)))
        r.align(ROT_ALIGN[quant], base)
        cps = [read_quat_raw(r, quant) for _ in range(n + 1)]
        r.align(4, base)
        return lambda t: norm(bspline(knots, deg, cps, t))
    if flags & 0x0F:
        r.align(ROT_ALIGN[quant], base)
        q = read_quat_raw(r, quant)
        r.align(4, base)
        return lambda t: q
    r.align(4, base)
    return lambda t: [0.0, 0.0, 0.0, 1.0]


def split_ease(spec):
    """"a+0.6>b" -> (a, b, 0.6): all of a, then 0.6 s of easing into b's first pose. "a+>b": the ease is as long as a
    (0.0). "a>b": only the ease (None). Without ">": (spec, None, None)."""
    if ">" not in spec:
        return spec, None, None
    parts = spec.split(">"); a, b = parts[0], parts[-1]; head, plus, sec = a.rpartition("+")
    return (head, b, float(sec.split("^")[0] or 0.0)) if plus else (a, b, None)


def vias(spec):
    """"a+0.8>v.hkx#0.3>b" -> ["v.hkx#0.3"]: poses the ease curves toward on its way (it does not stop there)."""
    return spec.split(">")[1:-1]


def overlap(spec):
    """"a+0.8^0.2>b" -> 0.2: the ease begins 0.2 s before a is over, so the body never comes to rest in between."""
    tail = spec.split(">")[0].rpartition("+")[2] if ">" in spec else ""
    return float(tail.split("^")[1]) if "^" in tail else 0.0


def decode(path):
    d = open(path, 'rb').read()
    pk = Pack(d)
    a = next(o for o, c in pk.objects if c == 'hkaSplineCompressedAnimation')
    duration = pk.f32(a + 0x14)
    ntracks = pk.i32(a + 0x18)
    nfloat = pk.i32(a + 0x1C)
    nframes = pk.i32(a + 0x38)
    nblocks = pk.i32(a + 0x3C)
    maxf = pk.i32(a + 0x40)
    frame_dur = pk.f32(a + 0x50)
    boff, nboff = pk.array(a + 0x58)
    dat, ndat = pk.array(a + 0x98)
    blob = d[pk.base + dat: pk.base + dat + ndat]
    frames = [[None] * nframes for _ in range(ntracks)]
    for b in range(nblocks):
        start = pk.u32(boff + 4 * b)
        r = Reader(blob, start)
        masks = [r.take('4B') for _ in range(ntracks)]
        r.o += nfloat
        r.align(4, start)
        first = b * (maxf - 1)
        count = min(maxf, nframes - first)
        for t in range(ntracks):
            q, pf, rf, sf = masks[t]
            pos = read_vec(r, start, q & 3, pf, (0.0, 0.0, 0.0))
            rot = read_rot(r, start, (q >> 2) & 0xF, rf)
            read_vec(r, start, (q >> 6) & 3, sf, (1.0, 1.0, 1.0))
            for f in range(count):
                frames[t][first + f] = (pos(float(f)), rot(float(f)))
    return {'duration': duration, 'frames': nframes, 'frameDuration': frame_dur, 'tracks': frames}


def skeleton(path):
    """Bones of the largest hkaSkeleton: name, parent index, local rest (pos, rot)."""
    d = open(path, 'rb').read()
    pk = Pack(d)
    best = None
    for o, c in pk.objects:
        if c != 'hkaSkeleton':
            continue
        par, npar = pk.array(o + 0x18)
        bones, nb = pk.array(o + 0x28)
        ref, nref = pk.array(o + 0x38)
        if best is None or nb > len(best):
            out = []
            for i in range(nb):
                parent = struct.unpack_from('<h', d, pk.base + par + 2 * i)[0]
                t = struct.unpack_from('<12f', d, pk.base + ref + 48 * i)
                out.append({'name': pk.cstr(bones + 16 * i), 'parent': parent,
                            'pos': list(t[0:3]), 'rot': list(t[4:8])})
            best = out
    return best


if __name__ == '__main__':
    if sys.argv[1] == '-skeleton':
        sk = skeleton(sys.argv[2])
        for i, b in enumerate(sk):
            print(i, b['parent'], b['name'], [round(x, 2) for x in b['pos']], [round(x, 3) for x in b['rot']])
        sys.exit(0)
    out = decode(sys.argv[1])
    print('duration %.3f frames %d tracks %d' % (out['duration'], out['frames'], len(out['tracks'])))
    if len(sys.argv) > 2:
        json.dump(out, open(sys.argv[2], 'w'))
