# Read files out of a Skyrim SE .bsa (version 105, LZ4 frames), no extra packages.
# usage: bsa_read.py archive.bsa list <text>        files whose path contains <text>
#        bsa_read.py archive.bsa get <path> <out>   write one file
import struct, sys


def lz4_block(src, out):
    i = 0
    while i < len(src):
        tok = src[i]; i += 1
        n = tok >> 4
        if n == 15:
            while True:
                b = src[i]; i += 1; n += b
                if b != 255: break
        out += src[i:i + n]; i += n
        if i >= len(src): break
        off = src[i] | (src[i + 1] << 8); i += 2
        m = tok & 15
        if m == 15:
            while True:
                b = src[i]; i += 1; m += b
                if b != 255: break
        m += 4
        s = len(out) - off
        for k in range(m):
            out.append(out[s + k])
    return out


def lz4_frame(d):
    assert d[:4] == b'\x04\x22\x4d\x18', 'not an LZ4 frame'
    flg = d[4]; i = 6 + (8 if flg & 8 else 0) + 1
    out = bytearray()
    while True:
        sz = struct.unpack_from('<I', d, i)[0]; i += 4
        if sz == 0: break
        raw, sz = sz & 0x80000000, sz & 0x7FFFFFFF
        blk = d[i:i + sz]; i += sz
        if raw: out += blk
        else: lz4_block(blk, out)
        if flg & 0x10: i += 4
    return bytes(out)


def entries(path):
    d = open(path, 'rb').read()
    magic, ver, off, aflags, nfold, nfile, lfold, lfile, fflags = struct.unpack_from('<4sIIIIIIII', d, 0)
    assert magic == b'BSA\0' and ver == 105, (magic, ver)
    folders = [struct.unpack_from('<QIIQ', d, off + 24 * k) for k in range(nfold)]
    p = off + 24 * nfold
    recs = []
    for h, cnt, _, _ in folders:
        n = d[p]; name = d[p + 1:p + n].decode('latin1'); p += 1 + n
        for k in range(cnt):
            fh, size, foff = struct.unpack_from('<QII', d, p); p += 16
            recs.append([name, size, foff])
    names = d[p:p + lfile].split(b'\0')
    for r, nm in zip(recs, names):
        r[0] = r[0] + '\\' + nm.decode('latin1')
    return d, aflags, recs


def get(d, aflags, rec):
    name, size, foff = rec
    comp = bool(aflags & 4) != bool(size & 0x40000000)
    size &= 0x3FFFFFFF
    blob = d[foff:foff + size]
    if aflags & 0x100:
        n = blob[0]; blob = blob[1 + n:]
    if comp:
        return lz4_frame(blob[4:])
    return blob


if __name__ == '__main__':
    d, af, recs = entries(sys.argv[1])
    if sys.argv[2] == 'list':
        for r in recs:
            if sys.argv[3].lower() in r[0].lower():
                print(r[0], r[1] & 0x3FFFFFFF)
    else:
        r = next(r for r in recs if r[0].lower() == sys.argv[3].lower())
        open(sys.argv[4], 'wb').write(get(d, af, r))
        print('wrote', sys.argv[4])
