"""Scan unbundled .streamingsector_inplace files for referenced resource paths."""
import glob, re, collections, sys
root = sys.argv[1]
pat = re.compile(rb'[a-z0-9_\\]+\.(?:ent|app|anims|animgraph|rig)')
c = collections.Counter(); per = collections.defaultdict(set); n = 0
for f in glob.glob(root + r'\**\*.streamingsector_inplace', recursive=True):
    b = open(f, 'rb').read(); n += 1
    for m in set(pat.findall(b)):
        s = m.decode()
        ext = s.rsplit('.', 1)[1]
        parts = s.split('\\')
        key = ext + ' ' + '\\'.join(parts[:3])
        c[key] += 1
        if 'characters' in s:
            per[s].add(f)
print(n, 'files')
for k, v in c.most_common(30): print(v, k)
print('character paths:', len(per))
for s in sorted(per)[:40]: print(len(per[s]), s)
if per:
    f = min((min(v, key=lambda x: len(open(x,'rb').read())) for v in per.values()), key=lambda x: len(open(x,'rb').read()))
    open(root + r'\..\inplace_pick.txt', 'w').write(f); print('pick', f)
