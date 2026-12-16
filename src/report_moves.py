"""How far and how much an NPC moves and turns in each melee attack of a scripted run (MOVE lines of autotest.log).
usage: report_moves.py autotest.log"""
import collections, math, re, sys
last = {}; out = collections.defaultdict(list)
for l in open(sys.argv[1], encoding="utf-8", errors="replace"):
    m = re.search(r"LOG ([\d.]+) MOVE (\S+) (\S+) phase (\d+) at (\S+) (\S+) yaw (\S+)", l)
    if not m:
        continue
    t, who, name, ph, x, y, yaw = float(m[1]), m[2], m[3], int(m[4]), float(m[5]), float(m[6]), float(m[7])
    if who in last and last[who][1] == name:
        t0, _, p0, x0, y0, w0 = last[who]
        out[(name, p0)].append((t - t0, math.hypot(x - x0, y - y0), abs((yaw - w0 + 180) % 360 - 180)))
    last[who] = (t, name, ph, x, y, yaw)
print("attack, phase (as the game numbers them): times, mean seconds, metres moved, degrees turned")
for k, v in sorted(out.items()):
    n = len(v); print("%-42s %d  x%-3d %.2f s  %.2f m  %4.0f deg" % (k[0], k[1], n, *(sum(a[i] for a in v) / n for i in range(3))))
