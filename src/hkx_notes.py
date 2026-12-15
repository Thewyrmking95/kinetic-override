# The named markers (annotations) of a Skyrim SE animation .hkx: time in seconds and text, for example
# the hit frame. usage: hkx_notes.py a.hkx [b.hkx ...]
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import hkx_spline


def notes(path):
    d = open(path, 'rb').read()
    pk = hkx_spline.Pack(d)
    a = next(o for o, c in pk.objects if c == 'hkaSplineCompressedAnimation')
    tracks, n = pk.array(a + 0x28)          # hkaAnimation.annotationTracks
    out = []
    if tracks is None:
        return out
    for t in range(n):
        ann, m = pk.array(tracks + 24 * t + 8)   # hkaAnnotationTrack: name, then the array of annotations
        if ann is None:
            continue
        for i in range(m):
            text = pk.cstr(ann + 16 * i + 8)
            if text:
                out.append((pk.f32(ann + 16 * i), text))
    return sorted(out)


if __name__ == '__main__':
    for p in sys.argv[1:]:
        h = hkx_spline.decode(p)
        print('%s (%.2f s)' % (p.replace('\\', '/').split('/')[-1], h['duration']))
        for t, text in notes(p):
            print('   %.3f  %s' % (t, text))
