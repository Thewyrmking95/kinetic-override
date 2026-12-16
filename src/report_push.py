"""How far an NPC really moves in each attack of a scripted run, per variant (KOAutotest.reds: mode 0 attacks on
the spot, 1 with the pack's own forward steps), whether the lock was on, and who was hit.
usage: report_push.py autotest.log"""
import collections, math, re, sys
last = {}; out = collections.defaultdict(list); slides = collections.Counter(); hits = collections.defaultdict(collections.Counter); step = ""
for l in open(sys.argv[1], encoding="utf-8", errors="replace"):
    if " STEP " in l: step = l.split("STEP ")[1].strip()
    if re.search(r"VARIANT|ERROR|FAIL", l): print(l.strip())
    m = re.search(r"SLIDE \S+ phase (\d) position (\w+) speed (\S+) distance (\S+) rotation (\w+) (\S+) lock (\w+)", l)
    if m and m[1] in "12": slides["phase %s, lock %s: position slide %s, turning %s %.0f deg/s" % (m[1], m[7], m[2], m[5], float(m[6]))] += 1
    m = re.search(r"LOG \S+ (NPC fire|HIT V|HIT NPC) mode (-?\d)", l)
    if m: hits[step, "mode " + m[2]][m[1]] += 1
    m = re.search(r"LOG (\S+) MOVE (\S+) (\S+) phase (\d+) at (\S+) (\S+) yaw (\S+) speed (\S+) mode (\d)", l)
    if not m: continue
    w, cur = m[2], (float(m[1]), m[3], int(m[4]), float(m[5]), float(m[6]), float(m[7]), int(m[9]))
    if w in last and last[w][2] in (1, 2) and re.search(r"MeleeAttack(Light|Strong|Startup|FromAttack)\d+$", last[w][1]):
        a = last[w]; out[a[6], a[1].replace("MeleeAttack", ""), a[2]].append((cur[0] - a[0], math.hypot(cur[3] - a[3], cur[4] - a[4]), abs((cur[5] - a[5] + 180) % 360 - 180)))
    last[w] = cur
for k in sorted(out):
    print("mode %d %-22s %s  " % (k[0], k[1], "wind-up" if k[2] == 1 else "swing  "), "  ".join("%.2fs %.2fm %.0fdeg" % x for x in out[k]))
for k, n in slides.most_common(): print("  %3d  %s" % (n, k))
for k in hits: print(" ", *k, dict(hits[k]))
