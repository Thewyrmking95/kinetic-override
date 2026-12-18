"""Offline attack player: plays a chain of V's attack clips the way the game times them, then checks and films it.
  attack_replay.py <set.glb> <clip1,clip2,...> [--blend 0.15] [--speed 0.85] [--press 0.0] [--film out.mp4] [--eight]
                   [--against other.glb]  (same chain from another build, side by side and compared)

The game's timing (TweakDB, Items.Base_Katana, 2.51) as in fp_retarget.TIMING: each clip's Phase events (startup, active,
recover) are stretched to the record's phase lengths divided by the weapon's attack speed; the next attack of a chain
starts when the button comes in, but not before the active phase of the current one has ended (--press = seconds after
that). Clips without phase records play at their own speed. Between two clips the game crossfades (--blend seconds,
a guess until the blend times are captured in game).
Reports: each clip ALONE at game timing (its own fastest, startup included), then per chain part and per blend the
fastest joint: a blend row is only a pop when it is clearly above both clips' own fastest (a squeezed startup shows in
the clip's own row, not as a pop);
lowest foot; with --against, the largest joint distance between the two builds.
LOCAL TOOL: the clips are not ours to share."""
import os, sys
import numpy as np
sys.path.insert(0, r"D:\Modding Tools\CP Body Studio\work\shared_tools")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from anim_check import Glb, DEFORM, panel, render, arg, EIGHT
from fp_retarget import TIMING

FPS = 60.0


def kind_of(name):
    for k in ("combo", "final", "heavy", "safe_", "crouc", "jump_", "equip"):
        if name.startswith(k) or name.startswith(k.rstrip("_")):
            return k
    return None


def phases(g, name):
    a = g.anims[name]; L = g.length(name)
    ph = {e.get("eventName"): e for e in (a.get("extras") or {}).get("animEvents") or []
          if isinstance(e, dict) and e.get("type") == "Phase"}
    if not {"startup", "active", "recover"} <= set(ph): return None
    st = ph["active"]["startFrame"] / 30.0
    return [0.0, st, st + ph["active"]["durationInFrames"] / 30.0, L]


def timeline(g, chain, speed, press):
    """[(clip, start, map game time -> clip time, end, active_end)] in game seconds."""
    out, t = [], 0.0
    for name in chain:
        if name not in g.anims: sys.exit("no clip " + name)
        L = g.length(name); k = kind_of(name); rec = TIMING.get(k) if k else None; ph = phases(g, name)
        if rec and rec.get("phases") and ph:
            S, A, R = (d / speed for d in rec["phases"])
            game = [0.0, S, S + A, S + A + R * (ph[3] - ph[2]) / max(ph[3] - ph[2], 1e-6)]
            # recover keeps the clip's own length of recovery stretched like the record's recover phase
            game[3] = S + A + (ph[3] - ph[2]) * (R / max(ph[3] - ph[2], 1e-6))
            clipt = ph
        else:
            game, clipt = [0.0, L], [0.0, L]
        def m(u, game=game, clipt=clipt):
            u = np.clip(u, 0, game[-1]); i = np.clip(np.searchsorted(game, u, "right") - 1, 0, len(game) - 2)
            d = np.maximum(np.diff(game)[i], 1e-9)
            return np.array(clipt)[i] + (np.array(clipt)[i + 1] - np.array(clipt)[i]) * (u - np.array(game)[i]) / d
        act_end = game[2] if len(game) == 4 else game[-1] * 0.5
        out.append((name, t, m, t + game[-1], t + act_end))
        t = t + act_end + press if len(out) < len(chain) else t
    return out


def play(g, tl, blend):
    end = max(e for _, _, _, e, _ in tl) + 0.3
    T = np.arange(0, end, 1 / FPS); N = len(g.nodes)
    LQ = np.zeros((len(T), N, 4)); LP = np.zeros((len(T), N, 3)); mark = [None] * len(T)
    for k, (name, s, m, e, _) in enumerate(tl):
        nxt = tl[k + 1][1] if k + 1 < len(tl) else None
        stop = (nxt + blend) if nxt is not None else end
        sel = (T >= s) & (T < stop)
        if not sel.any(): continue
        q, p = g.local(name, m(T[sel] - s))
        w = np.ones(sel.sum())
        if k > 0: w = np.minimum(w, np.clip((T[sel] - s) / max(blend, 1e-6), 0, 1))       # fade in over the blend
        if nxt is not None: w = np.minimum(w, np.clip((stop - T[sel]) / max(blend, 1e-6), 0, 1))
        w = w * w * (3 - 2 * w)
        cq, cp = LQ[sel], LP[sel]
        first = (np.abs(cq).sum(-1) == 0)
        sign = np.where((cq * q).sum(-1, keepdims=True) < 0, -1.0, 1.0)
        bq = np.where(first[..., None], q, cq * (1 - w)[:, None, None] + q * sign * w[:, None, None])
        bq /= np.linalg.norm(bq, axis=-1, keepdims=True)
        bp = np.where(first[..., None], p, cp * (1 - w)[:, None, None] + p * w[:, None, None])
        LQ[sel], LP[sel] = bq, bp
        for i in np.nonzero(sel)[0]:
            if 0 < w[i - np.nonzero(sel)[0][0]] < 1: mark[i] = [200, 60, 60]
    # frames after the last clip: hold
    empty = np.abs(LQ).sum((1, 2)) == 0
    if empty.any():
        last = np.nonzero(~empty)[0].max(); LQ[empty], LP[empty] = LQ[last], LP[last]
    return T, LQ, LP, mark


def own_fastest(g, name, m, length):
    """A clip's fastest joint when it plays ALONE at game timing (its whole startup included)."""
    deform = [g.idx[n] for n in DEFORM if n in g.idx]
    t = np.arange(0, length, 1 / FPS); _, wp = g.world(name, m(t))
    sp = np.linalg.norm(np.diff(wp[:, deform], axis=0), axis=2) * FPS
    f, j = np.unravel_index(sp.argmax(), sp.shape)
    return g.nodes[deform[j]]["name"], sp[f, j], t[f]


def report(g, T, WP, tl, blend):
    for name, s, m, e, _ in tl:
        j, v, at = own_fastest(g, name, m, e - s)
        print("%-22s alone at game timing: fastest %s %.1f m/s at %.2f s" % (name, j, v, at))
    deform = [g.idx[n] for n in DEFORM if n in g.idx]
    sp = np.linalg.norm(np.diff(WP[:, deform], axis=0), axis=2) * FPS
    feet = [g.idx[n] for n in ("LeftFoot", "RightFoot", "LeftToeBase", "RightToeBase") if n in g.idx]
    print("%-22s %8s %8s  %s" % ("part", "from", "to", "fastest joint"))
    rows = []
    for k, (name, s, _, e, ae) in enumerate(tl):
        nxt = tl[k + 1][1] if k + 1 < len(tl) else e
        rows.append((name, s + (blend if k else 0), nxt))
        if k + 1 < len(tl): rows.append(("  blend -> " + tl[k + 1][0], nxt, nxt + blend))
    worst = 0
    for label, a, b in rows:
        i0, i1 = int(a * FPS), max(int(b * FPS), int(a * FPS) + 1)
        seg = sp[i0:i1]
        if not len(seg): continue
        f, j = np.unravel_index(seg.argmax(), seg.shape)
        print("%-40s %6.2fs %6.2fs  %s %.1f m/s" % (label[:40], a, b, g.nodes[deform[j]]["name"], seg[f, j]))
    if feet: print("lowest foot %.3f m" % WP[:, feet, 1].min())
    print("chain length %.2f s (game time)" % T[-1])


def main():
    if len(sys.argv) < 3: print(__doc__); return 2
    g = Glb(sys.argv[1]); chain = sys.argv[2].split(",")
    blend, speed, press = float(arg("--blend", "0.15")), float(arg("--speed", "0.85")), float(arg("--press", "0.0"))
    tl = timeline(g, chain, speed, press)
    for name, s, _, e, ae in tl: print("%-22s starts %5.2f  active ends %5.2f  ends %5.2f" % (name, s, ae, e))
    T, LQ, LP, mark = play(g, tl, blend); WQ, WP = g.fk(LQ, LP)
    report(g, T, WP, tl, blend)
    other = arg("--against")
    if other:
        h = Glb(other); tl2 = timeline(h, chain, speed, press); T2, LQ2, LP2, mark2 = play(h, tl2, blend); WQ2, WP2 = h.fk(LQ2, LP2)
        n = min(len(T), len(T2)); common = [(g.idx[x], h.idx[x]) for x in DEFORM + ["WeaponRight"] if x in g.idx and x in h.idx]
        d = np.linalg.norm(WP[:n, [a for a, _ in common]] - WP2[:n, [b for _, b in common]], axis=2)
        f, j = np.unravel_index(d.argmax(), d.shape)
        print("largest difference to %s: %s %.3f m at %.2f s" % (os.path.basename(other), DEFORM[j] if j < len(DEFORM) else "WeaponRight", d[f, j], T[f]))
    film = arg("--film")
    if film:
        step = int(FPS / 30); idx = np.arange(0, len(T), step)
        yaws = EIGHT if "--eight" in sys.argv else [90]
        panels = [panel(g, WP[idx], WQ[idx], y, label=[mark[i] for i in idx]) for y in yaws]
        if other:
            n2 = min(len(T2), len(T)); idx2 = np.minimum(idx, n2 - 1)
            panels += [panel(h, WP2[idx2], WQ2[idx2], y, col=(110, 170, 255), label=[mark2[i] if i < len(mark2) else None for i in idx2]) for y in yaws]
        W, H = (320, 400) if len(panels) > 4 else (480, 540)
        render(panels, len(idx), 30, W, H, film)
    return 0


if __name__ == "__main__":
    sys.exit(main())
