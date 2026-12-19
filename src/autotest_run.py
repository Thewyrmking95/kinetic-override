"""Scripted katana test run. Only when nobody uses the PC and it is this window's turn.
usage: autotest_run.py install | run <out dir> | remove | report <autotest.log>
install / remove put the dev-only test scripts into the dev test mod and take them out again.
run: waits for the game window, records it, clicks V's attacks when the test script asks for them,
and closes the game it was told to watch. The game itself is started with work\\run_game.sh."""
import collections, os, re, shutil, subprocess, sys, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "probes", "autotest")
MOD = r"D:\Modlists\CP 2077 My Modlist\mods\Kinetic Override - Test Window (dev)"
CET = os.path.join(MOD, "bin", "x64", "plugins", "cyber_engine_tweaks", "mods", "ko_autotest")
REDS = os.path.join(MOD, "r6", "scripts", "KOAutotest")
YAML = os.path.join(MOD, "r6", "tweaks", "KineticOverride", "KOAutotest.yaml")
LOG = os.path.join(CET, "autotest.log")
PROC = "Cyberpunk2077"


def install():
    shutil.copytree(os.path.join(SRC, "cet", "ko_autotest"), CET, dirs_exist_ok=True)
    tpp = os.path.join(CET, "tpp.txt")         # KO_TPP=1: third-person swings after the first-person ones
    if os.environ.get("KO_TPP"):
        open(tpp, "w").close()
    elif os.path.exists(tpp):
        os.remove(tpp)
    itp = os.path.join(CET, "itp.txt")         # KO_ITP=1: profile with Immersive Third Person, its own camera
    if os.environ.get("KO_ITP"):
        open(itp, "w").close()
    elif os.path.exists(itp):
        os.remove(itp)
    shutil.copytree(os.path.join(SRC, "redscript"), REDS, dirs_exist_ok=True)
    shutil.copy(os.path.join(SRC, "KOAutotest.yaml"), YAML)
    open(LOG, "w").close()
    print("installed")


def remove():
    for d in (CET, REDS):
        if os.path.isdir(d):
            shutil.rmtree(d)
    if os.path.exists(YAML):
        os.remove(YAML)
    print("removed")


class Drive:
    def __init__(self, ps1):
        self.p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps1, "-Proc", PROC],
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)

    def __call__(self, cmd):
        self.p.stdin.write(cmd + "\n"); self.p.stdin.flush()
        return self.p.stdout.readline().strip()


def running():
    return PROC.lower() in subprocess.run(["tasklist"], capture_output=True, text=True).stdout.lower()


def run(out):
    um = os.environ["UM_ROOT"]
    out = os.path.abspath(out)          # the recorder runs in its own folder
    os.makedirs(out, exist_ok=True)
    d = Drive(os.path.join(um, "um", "ps1", "WinDrive.ps1"))
    t0 = time.time(); step, seen, rec, nxt, n = "", 0, None, 0, 0
    last_input = time.time(); paused = False

    def send(c):
        nonlocal last_input
        r = d(c); last_input = time.time(); return r

    while running() and time.time() - t0 < 900:
        # somebody is at the PC: input that is not ours
        # (clock first: read after the answer, a stall of the PC in between looked like somebody's input)
        def foreign():
            now = time.time()
            try:
                return now - last_input > float(re.findall(r"[\d.]+", d("idle"))[0]) + 1.5
            except (IndexError, ValueError):
                return False
        if n and foreign() and foreign():
            idle = float((re.findall(r"[\d.]+", d("idle")) or ["999"])[0])
            if step or os.environ.get("KO_YIELD"):   # the test has begun: its timing is lost
                print("somebody is using the PC: stopped sending input"); break
            if idle < 15:                           # still loading: wait until the PC is free again
                if not paused: print("somebody is using the PC: waiting"); paused = True
                time.sleep(1); continue
            print("PC free again: going on"); paused = False; last_input = time.time() - idle
        text = open(LOG, encoding="utf-8", errors="replace").read()
        for line in text[seen:].splitlines():
            print(line)
            if " STEP " in line:
                step = line.split(" STEP ")[1].strip(); nxt = time.time() + 1.0
        seen = len(text)
        if not step and time.time() > nxt:          # title screen, "press any key"
            if send("focus") == "ok":
                send("key 0x20")
            n += 1; nxt = time.time() + 4
        if step == "draw" and time.time() > nxt:    # take a weapon out: slots 1 to 3
            send("focus"); send("key 0x3%d" % (1 + n % 3)); n += 1; nxt = time.time() + 2.5
        if step in ("swing_air", "swing_tpp", "swing_fpp", "fight") and rec is None:
            send("focus")
        if step in ("cross", "swing_air", "swing_tpp", "swing_fpp", "defend", "fight") and rec is None:
            rec = subprocess.Popen([os.path.join(um, "bin", "um.cmd"), "win", "record", "--exe", PROC + ".exe", "--out", os.path.join(out, "take"),
                                    "--no-audio", "--fps", "60", "--seconds", "250"], cwd=um,
                                   stdout=open(os.path.join(out, "recorder.txt"), "w"), stderr=subprocess.STDOUT)
            print("recorder started at", time.strftime("%H:%M:%S"))
            nxt = time.time() + 3; n = 0
        if step in ("swing_air", "swing_tpp", "swing_fpp", "fight") and time.time() > nxt:
            k = n % (3 if os.environ.get("KO_SHORT") else 7) if step in ("swing_air", "swing_tpp", "swing_fpp") else n % 3; n += 1
            if k in (3, 4, 5, 6):                   # two heavies, then sprint, crouch and jump attacks
                for c in {3: ["mdown 640 360", "sleep 900", "mup", "sleep 850", "mdown 640 360", "sleep 900", "mup"],
                          4: ["key 0x57 down", "key 0xA0 down", "sleep 1100", "click 640 360", "sleep 500", "key 0xA0 up", "key 0x57 up"],
                          5: ["key 0x43", "sleep 900", "click 640 360", "sleep 1300", "key 0x43"],
                          6: ["key 0x20", "sleep 250", "click 640 360"]}[k]:
                    send(c)
                nxt = time.time() + 2.0; continue
            if k == 0:                              # four light attacks in a row
                for _ in range(4):
                    send("click 640 360"); send("sleep 380")
                nxt = time.time() + 1.8
            elif k == 1:                            # heavy: hold and let go
                for c in ("mdown 640 360", "sleep 900", "mup", "sleep 350", "mdown 640 360", "sleep 900", "mup"):
                    send(c)                         # two in a row: the second must begin before the first has run out
                nxt = time.time() + 1.8
            else:                                   # block
                send("mdown 640 360 right"); send("sleep 1000"); send("mup right"); nxt = time.time() + 1.2
        if step == "done":
            break
        time.sleep(0.05)
    if rec:
        rec.wait(timeout=240)
    shutil.copy(LOG, os.path.join(out, "autotest.log"))
    # a file the game makes new lands in Mod Organizer's overwrite folder, not in the mod
    over = os.path.join(os.path.dirname(os.path.dirname(MOD)), "overwrite", os.path.relpath(CET, MOD), "bones.log")
    for p in (over, os.path.join(CET, "bones.log")):
        if os.path.exists(p):
            shutil.copy(p, os.path.join(out, "bones.log"))
            break
    print("finished after %.0f s at step '%s'; game still running: %s" % (time.time() - t0, step, running()))


def report(path):
    L = open(path, encoding="utf-8", errors="replace").read().splitlines()
    for l in L:
        if any(k in l for k in ("STEP", "CLIP", "FAIL", "ERROR", "RECORD")):
            print(l)
    npc = collections.defaultdict(lambda: [0, 0, 0]); v = collections.defaultdict(lambda: [0, 0, 0]); cur = None
    for l in L:
        m = re.search(r"LOG ([\d.]+) (.*)", l)
        if not m:
            continue
        x = m.group(2).split()
        if x[:2] == ["NPC", "loop"]: npc[x[2]][0] += 1
        elif x[:2] == ["NPC", "fire"]: npc[x[2]][1] += 1; cur = x[2]
        elif x[:2] == ["V", "start"]: v[x[2]][0] += 1
        elif x[:2] == ["V", "fire"]: v[x[2]][1] += 1; mine = x[2]
        elif x[0] == "HIT":
            if x[1] == "V" and cur: npc[cur][2] += 1
            elif x[1] == "NPC": v[mine if v else "?"][2] += 1
    for name, t in (("enemy attacks", npc), ("V's attacks", v)):
        print(name + " (started / damage sent / landed)")
        for k, r in sorted(t.items()):
            print("   %-36s %d / %d / %d" % (k, *r))


if __name__ == "__main__":
    c = sys.argv[1]
    {"install": install, "remove": remove}[c]() if c in ("install", "remove") else {"run": run, "report": report}[c](sys.argv[2])
