"""Minimal minidump reader: which module does the crash sit in, and which modules
appear on the faulting thread's stack. usage: dump_where.py Cyberpunk2077.dmp"""
import struct, sys, collections
b = open(sys.argv[1], 'rb').read()
sig, ver, nstreams, dir_rva = struct.unpack_from('<IIII', b, 0)
assert sig == 0x504D444D
streams = {}
for i in range(nstreams):
    t, size, rva = struct.unpack_from('<III', b, dir_rva + 12 * i)
    streams[t] = (size, rva)

def mdstring(rva):
    n = struct.unpack_from('<I', b, rva)[0]
    return b[rva + 4: rva + 4 + n].decode('utf-16-le')

mods = []
size, rva = streams[4]
n = struct.unpack_from('<I', b, rva)[0]
for i in range(n):
    o = rva + 4 + 108 * i
    base, msize, chk, ts, name_rva = struct.unpack_from('<QIIII', b, o)
    mods.append((base, msize, mdstring(name_rva).split('\\')[-1]))

def where(a):
    for base, msize, name in mods:
        if base <= a < base + msize:
            return '%s+0x%X' % (name, a - base)
    return None

size, rva = streams[6]
tid, _, code, flags, rec, addr, nparams, _ = struct.unpack_from('<IIIIQQII', b, rva)
params = struct.unpack_from('<15Q', b, rva + 40)
ctx_size, ctx_rva = struct.unpack_from('<II', b, rva + 160)
print('exception 0x%X at 0x%X = %s, thread %d, params %s' % (code, addr, where(addr), tid, [hex(p) for p in params[:nparams]]))
# AMD64 CONTEXT: Rsp at 0x98, Rip at 0xF8
rsp = struct.unpack_from('<Q', b, ctx_rva + 0x98)[0]
rip = struct.unpack_from('<Q', b, ctx_rva + 0xF8)[0]
print('rip %s  rsp 0x%X' % (where(rip), rsp))

# thread stack memory
size, rva = streams[3]
n = struct.unpack_from('<I', b, rva)[0]
for i in range(n):
    o = rva + 4 + 48 * i
    t_id, susp, pcls, prio, teb, st_start, st_size, st_rva, c_size, c_rva = struct.unpack_from('<IIIIQQIIII', b, o)
    if t_id != tid:
        continue
    stack = b[st_rva: st_rva + st_size]
    off = max(0, rsp - st_start)
    seen = collections.OrderedDict()
    frames = []
    for k in range(off, len(stack) - 7, 8):
        v = struct.unpack_from('<Q', stack, k)[0]
        w = where(v)
        if w:
            frames.append(w)
    print('stack words that point into modules (top first), first 60:')
    for f in frames[:60]:
        print('  ', f)
    c = collections.Counter(f.split('+')[0] for f in frames)
    print('module counts on stack:', c.most_common(8))
