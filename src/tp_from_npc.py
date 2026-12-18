"""Third-person katana clips for V from an NPC katana set (whole body).

usage: tp_from_npc.py v_set.anims.glb npc_set.anims.glb map.json out.anims.glb

map.json: {"clips": {"<V clip>": {"kind": "combo|final|heavy|...", "src": [["<npc clip>", t0, t1], ...]}},
           "idle": ["<V idle clip>", "<npc idle clip>"]}
           t1 may be null (to the end). Segments are played one after the other.

How it works. V's skeleton is the NPC skeleton plus control and IK joints (Torso_*, arm_*, leg_*):
in game only moving those shows anything, so every one of them is carried along. For each control
joint the converter finds, from V's own game clips, the body bone it stays fixed to (the one whose
offset to it changes least) and keeps the game clip's own offset to that bone. Body bones take the
NPC's world orientation (both skeletons have the same bone axes); their lengths stay V's own; the Hips height is scaled by
the ratio of the two rest heights. The game clip's Root and Trajectory stay as they are.

Timing as in fp_retarget: the game plays the part under each Phase event in the time the attack's
TweakDB record gives, so the phases are placed such that the fastest blade lands on the damage
moment at its own speed. A V clip with a "_hit" partner gets one too: the same motion from the
damage moment on, at its own speed.
LOCAL TEST TOOL: the NPC set is built from another author's Skyrim clips and never leaves the PC.
"""
import json, math, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from glb_author import qmul, qconj, qrot
from fp_retarget import Game, Pose, Warp, phases_of, write_clip, save, TIMING, add3, norm, sub

FPS = 30.0
BLADE = [0.0, 0.9, 0.0]          # katana blade: WeaponRight local +y
SKIP = {"Armature", "Root", "Trajectory"}


def qpow_angle(q):
    w = max(-1.0, min(1.0, abs(q[3])))
    return math.degrees(2 * math.acos(w))


def rest_world(g):
    out = {}
    def go(n, pq, pp):
        nd = g.nodes[n]
        q = list(nd.get("rotation", [0, 0, 0, 1])); p = list(nd.get("translation", [0, 0, 0]))
        q, p = qmul(pq, q), add3(pp, qrot(pq, p))
        out[n] = (q, p)
        for c in nd.get("children", []):
            go(c, q, p)
    for r in [i for i in range(len(g.nodes)) if i not in g.parent]:
        go(r, [0, 0, 0, 1], [0, 0, 0])
    return out


def rel(a, b):
    """b in the frame of a."""
    qa, pa = a; qb, pb = b
    iq = qconj(qa)
    return qmul(iq, qb), qrot(iq, sub(pb, pa))


def compose(a, r):
    qa, pa = a; qr, pr = r
    return qmul(qa, qr), add3(pa, qrot(qa, pr))


def bind_helpers(v, helpers, drivers, clips):
    """For each control joint: the body bone it moves with in V's own clips."""
    frames = []
    for c in clips:
        a, ch, d = v.clip(c)
        for k in range(0, int(d * FPS) + 1, 2):
            P = Pose(v, ch, k / FPS)
            frames.append({n: P.world(n) for n in helpers + drivers})
    best = {}
    for h in helpers:
        score = []
        nm = v.nodes[h]["name"]
        body_part = any(w in nm for w in ("Leg", "leg_", "COG", "Hips", "Chest", "Spine"))
        side = "Left" if ("LeftLeg" in nm or "leg_left" in nm) else "Right" if ("RightLeg" in nm or "leg_right" in nm) else None
        for dr in drivers:
            dn = v.nodes[dr]["name"]
            if body_part and dn in ("Root", "reference_joint"):
                continue        # the game's katana clips hardly move the legs; these follow the body
            if side and dn not in ((side + "Foot",) if "Foot" in nm else (side + "UpLeg", side + "Leg", side + "Foot")):
                continue        # leg handles stay with their own leg

            rs = [rel(f[dr], f[h]) for f in frames]
            q0, p0 = rs[0]
            s = 0.0
            for q, p in rs:
                s += norm(sub(p, p0)) + 0.002 * qpow_angle(qmul(qconj(q0), q))
            score.append((s / len(rs), dr))
        best[h] = min(score)[1]
    return best


class Mix(Pose):
    """Two poses of one skeleton blended bone by bone (w = share of b)."""
    def __init__(self, a, b, w):
        self.g, self.a, self.b, self.w, self.cache = a.g, a, b, w, {}

    def local(self, i):
        qa, pa = self.a.local(i); qb, pb = self.b.local(i)
        if sum(qa[j] * qb[j] for j in range(4)) < 0:
            qb = [-x for x in qb]
        w = self.w
        q = [qa[j] + (qb[j] - qa[j]) * w for j in range(4)]; l = math.sqrt(sum(x * x for x in q))
        return [x / l for x in q], [pa[j] + (pb[j] - pa[j]) * w for j in range(3)]


FADE = 0.12     # seconds over which one NPC clip takes over from the one before it


def main():
    vpath, npath, mpath, dst = sys.argv[1:5]
    v, n = Game(vpath), Game(npath)
    m = json.load(open(mpath, encoding="utf-8"))
    vr, nr = rest_world(v), rest_world(n)
    shared = [i for i, nd in enumerate(v.nodes) if nd.get("name") in n.idx and nd["name"] not in SKIP]
    helpers = [i for i, nd in enumerate(v.nodes) if nd.get("name") not in n.idx]
    root = v.idx["Root"]
    order = []
    def walk(i):
        order.append(i)
        for c in v.nodes[i].get("children", []):
            walk(c)
    for r in [i for i in range(len(v.nodes)) if i not in v.parent]:
        walk(r)
    hips_v, hips_n = v.idx["Hips"], n.idx["Hips"]
    hscale = vr[hips_v][1][1] / nr[hips_n][1][1]          # glTF: Y is up
    bind = bind_helpers(v, helpers, shared + [root], m.get("bind") or
                        ["melee_idlepose", "combo_attack_01", "combo_attack_02", "heavy_attack_01", "final_attack_03"])
    print("hips height V/NPC %.3f; control joints bound: %d" % (hscale, len(bind)))
    for h in helpers:
        if v.nodes[h]["name"].startswith(("Torso_RightArm", "Torso_LeftArm", "Torso_RightLeg", "Torso_LeftLeg", "Torso_COG")):
            print("  %-34s -> %s" % (v.nodes[h]["name"], v.nodes[bind[h]]["name"]))

    idle_ch = n.clip(m["idle"][1])[1] if "idle" in m else None

    def ease_to_idle(ch, t, dur):
        """Channels that ease from the pose of ch at t into the NPC idle pose over dur seconds."""
        a, b = Pose(n, ch, t), Pose(n, idle_ch, 0.0)
        out = {}
        ts = [dur * k / 8 for k in range(9)]
        for i in range(len(n.nodes)):
            qa, pa = a.local(i); qb, pb = b.local(i)
            if qa[0] * qb[0] + qa[1] * qb[1] + qa[2] * qb[2] + qa[3] * qb[3] < 0:
                qb = [-x for x in qb]
            rq, rp = [], []
            for k in range(9):
                u = k / 8; w = u * u * (3 - 2 * u)
                q = [qa[j] + (qb[j] - qa[j]) * w for j in range(4)]; l = math.sqrt(sum(x * x for x in q))
                rq.append([x / l for x in q]); rp.append([pa[j] + (pb[j] - pa[j]) * w for j in range(3)])
            out[(i, "rotation")] = (ts, rq); out[(i, "translation")] = (ts, rp)
        return out

    def npc_track(src, tail=0.0):
        """[(npc clip channels, t0, t1)] -> function t -> NPC pose, and total length.
        tail: seconds at the end that ease into the NPC idle pose."""
        segs, total = [], 0.0
        for name, t0, t1 in src:
            a, ch, d = n.clip(name)
            t1 = d if t1 is None else min(t1, d)
            segs.append((ch, t0, t1, total)); total += t1 - t0
        if tail > 0:
            ch, t0, t1, s0 = segs[-1]
            segs.append((ease_to_idle(ch, t1, tail), 0.0, tail, total)); total += tail
        def at(t):
            for k, (ch, t0, t1, s0) in enumerate(segs):
                if t <= s0 + (t1 - t0) + 1e-6 or k == len(segs) - 1:
                    P = Pose(n, ch, min(t1, t0 + max(0.0, t - s0)))
                    if k > 0 and t - s0 < FADE:
                        pc, _, pt1, _ = segs[k - 1]
                        u = max(0.0, (t - s0) / FADE)
                        P = Mix(Pose(n, pc, pt1), P, u * u * (3 - 2 * u))
                    return P
        return at, total

    REST_PLACE = {"RightShoulder", "LeftShoulder"}

    def body(P_npc, P_game):
        """V's new world transforms: body bones from the NPC, control joints carried along."""
        W = {}
        rn = P_npc.world(n.idx["Root"])          # the NPC's own root and V's game root line up
        rv = P_game.world(root)
        for i in order:
            nm = v.nodes[i].get("name")
            if i in shared:
                j = n.idx[nm]
                qn, pn = rel(rn, P_npc.world(j))
                q = qmul(rv[0], qn)     # same bone axes in both skeletons: the same world turn, whatever the rest poses
                if i == hips_v:
                    p = add3(rv[1], qrot(rv[0], [pn[0], pn[1] * hscale, pn[2]]))
                else:
                    par = v.parent[i]
                    lq, lp = P_game.local(i)
                    if nm in REST_PLACE:
                        # the game's clavicle translation belongs with the game's own clavicle turn; with the
                        # NPC's turn it puts V's shoulder joints inside her chest (blade through the spine):
                        # keep V's own rest place, as the NPC's clips do (found by the coordinator window, 2026-12-18)
                        lp = list(v.nodes[i].get("translation", lp))
                    pq, pp = W[par] if par in W else P_game.world(par)
                    p = add3(pp, qrot(pq, lp))
                W[i] = (q, p)
            elif i not in helpers:
                W[i] = P_game.world(i)             # Armature, Root, Trajectory: the game's own
        for i in order:
            if i in helpers:
                d = bind[i]
                W[i] = compose(W[d], rel(P_game.world(d), P_game.world(i)))
        return W

    def locals_of(W):
        out = {}
        for i in range(len(v.nodes)):
            if i not in W:
                continue
            q, p = W[i]
            if i in v.parent and v.parent[i] in W:
                q, p = rel(W[v.parent[i]], (q, p))
            out[i] = (q, p)
        return out

    def blade(W):
        q, p = W[v.idx["WeaponRight"]]
        return add3(p, qrot(q, BLADE))

    made = 0
    for name, spec in m["clips"].items():
        if spec.get("kind") == "hold":
            # A still pose (photo mode) that V eases into while she stands: the game's own idle for "wait"
            # seconds, then "ease" seconds into the pose, held for "hold" seconds with the idle's own small
            # movements kept underneath, and eased out again at the end, so the clip loops without a jump.
            a, ch, gdur = v.clip(name)
            src = n.clip(spec["src"][0][0])[1]
            wait, ease, hold = spec.get("wait", 5.0), spec.get("ease", 1.5), spec.get("hold", 110.0)
            total = wait + ease + hold + ease
            nout = int(round(total * FPS)) + 1
            def weight(t):
                if t <= wait: return 0.0
                if t < wait + ease: u = (t - wait) / ease
                elif t <= wait + ease + hold: return 1.0
                else: u = max(0.0, 1.0 - (t - wait - ease - hold) / ease)
                return u * u * (3 - 2 * u)
            P_src = Pose(n, src, spec["src"][0][1])
            # "upper": only the spine, arms and head take the pose; hips and legs keep the game's idle
            upper = set()
            if spec.get("upper"):
                def under(i, top):
                    while i is not None:
                        if i == top: return True
                        i = v.parent.get(i)
                    return False
                sp = v.idx["Spine"]
                for i in range(len(v.nodes)):
                    if under(bind.get(i, i), sp):
                        upper.add(i)
            rows = {}
            for k in range(nout):
                t = k / FPS
                G = Pose(v, ch, t % gdur)
                w = weight(t)
                L = locals_of(body(P_src, G)) if w > 0 else {}
                for i in range(len(v.nodes)):
                    if v.nodes[i].get("name") in SKIP:
                        continue
                    qg, pg = G.local(i)
                    if i in L and w > 0 and (not upper or i in upper):
                        qc, pc = L[i]
                        if sum(qg[j] * qc[j] for j in range(4)) < 0:
                            qc = [-x for x in qc]
                        q = [qg[j] + (qc[j] - qg[j]) * w for j in range(4)]; l = math.sqrt(sum(x * x for x in q))
                        q = [x / l for x in q]; pp = [pg[j] + (pc[j] - pg[j]) * w for j in range(3)]
                    else:
                        q, pp = qg, pg
                    rows.setdefault((i, "rotation"), []).append(q)
                    rows.setdefault((i, "translation"), []).append(pp)
            write_clip(v, a, Warp([0.0, gdur], [0.0, total]), total, nout, rows)
            made += 1
            print("%-18s %s: %.1fs own idle, %.1fs into the pose, held %.0fs, %.1fs back (%.0fs loop)" % (
                name, spec["src"][0][0], wait, ease, hold, ease, total))
            continue
        kind = TIMING[spec["kind"][:5] if spec["kind"][:5] in TIMING else spec["kind"]]
        at, total = npc_track(spec["src"], spec.get("tail", 0.0))
        a, ch, gdur = v.clip(name)
        ph = phases_of(a, gdur)
        # NPC motion sampled at 30 fps; the fastest blade is the hit
        nf = int(round(total * FPS)) + 1
        tips = []
        for k in range(nf):
            P = at(k / FPS)
            qn, pn = P.world(n.idx["WeaponRight"])
            tips.append(add3(pn, qrot(qn, BLADE)))
        sp = [norm(sub(tips[k + 1], tips[k])) * FPS for k in range(nf - 1)]
        lo, hi = spec.get("peak", [0.0, total])
        pk = max([k for k in range(len(sp)) if lo <= (k + 0.5) / FPS <= hi], key=lambda k: sp[k])
        peak = (pk + 0.5) / FPS
        if kind["phases"] and ph:
            S, A, R = kind["phases"]
            s1 = max(0.0, peak - (kind["hit"] - S))
            s2 = min(total, s1 + A)
            end = min(total, s2 + R * 1.3)
            new = [0.0, s1, s2, end]
        else:
            s1 = max(0.0, peak - kind["hit"])
            new = None
            end = total
        # game clip time -> NPC composite time: phase by phase when both have phases
        if new and ph:
            warp = Warp(ph, new)
        else:
            warp = Warp([0.0, gdur], [s1 if new is None else 0.0, end])
        t0 = 0.0 if new else s1
        nout = int(round((end - t0) * FPS)) + 1
        rows = {}
        for k in range(nout):
            t = t0 + k / FPS
            gt = warp(t, back=True)
            W = body(at(t), Pose(v, ch, gt))
            for i, (q, p) in locals_of(W).items():
                if v.nodes[i].get("name") in SKIP:
                    continue
                rows.setdefault((i, "rotation"), []).append(q)
                rows.setdefault((i, "translation"), []).append(p)
        if new is None:
            w2 = Warp([0.0, gdur], [0.0, end - t0])
        else:
            w2 = warp
        write_clip(v, a, w2, end - t0, nout, rows)
        made += 1
        print("%-18s from %-42s hit at %.2fs of %.2fs (blade %.0f m/s)%s" % (
            name, "+".join(s[0] for s in spec["src"]), peak, total, sp[pk],
            "  phases %.2f/%.2f/%.2f" % tuple(new[1:]) if new else "  (no phases: starts %.2fs in)" % s1))
        hit = name + "_hit"
        if any(x["name"] == hit for x in v.js["animations"]):
            ha, hch, hdur = v.clip(hit)
            th = peak
            hn = int(round((total - th) * FPS)) + 1
            hrows = {}
            for k in range(hn):
                t = th + k / FPS
                W = body(at(t), Pose(v, hch, min(hdur, k / FPS)))
                for i, (q, p) in locals_of(W).items():
                    if v.nodes[i].get("name") in SKIP:
                        continue
                    hrows.setdefault((i, "rotation"), []).append(q)
                    hrows.setdefault((i, "translation"), []).append(p)
            write_clip(v, ha, Warp([0.0, hdur], [0.0, total - th]), total - th, hn, hrows)
            made += 1
    if "idle" in m:
        vi, ni = m["idle"]
        a, ch, gdur = v.clip(vi)
        P = Pose(n, n.clip(ni)[1], 0.0)
        W = body(P, Pose(v, ch, 0.0))
        rows = {}
        for i, (q, p) in locals_of(W).items():
            if v.nodes[i].get("name") in SKIP:
                continue
            rows[(i, "rotation")] = [q, q]; rows[(i, "translation")] = [p, p]
        write_clip(v, a, Warp([0.0, gdur], [0.0, gdur]), max(gdur, 1 / FPS), 2, rows)
        made += 1
    save(v, dst)
    print("%d clips written to %s" % (made, dst))


if __name__ == "__main__":
    main()
