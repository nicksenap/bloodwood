#!/usr/bin/env python3
"""Runs the Go and Blood gw on the same throwaway HOME and compares what they do.

    parity.py GO_GW BLOOD_GW [--bench]

Each case compares stdout, stderr and exit code. Some also run in a pseudo-terminal, which turns on
colour and table fitting. The real ~/.grove is never touched.
"""
import fcntl, json, os, pty, shutil, statistics, struct, subprocess, sys, tempfile, termios, time

go, blood = map(os.path.abspath, sys.argv[1:3])
home = os.path.realpath(tempfile.mkdtemp(prefix="gw-parity-"))
env = {"HOME": home, "PATH": os.environ["PATH"], "TERM": "xterm", "GIT_CONFIG_NOSYSTEM": "1",
       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
repos, grove = f"{home}/repos", f"{home}/.grove"
wsdir = f"{grove}/workspaces"

def sh(cmd, cwd=home):
    r = subprocess.run(cmd, shell=True, cwd=cwd, env=env, capture_output=True, text=True)
    if r.returncode: sys.exit(f"setup failed: {cmd}\n{r.stdout}{r.stderr}")

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    open(path, "w").write(text)

def setup():
    os.makedirs(repos)
    for name in ("api", "web", "lib", "café"):
        sh(f"git init -q -b main --bare '{home}/remotes/{name}.git'")
        sh(f"git clone -q '{home}/remotes/{name}.git' '{repos}/{name}'")
        sh("git commit -q --allow-empty -m one && git push -q origin main && git remote set-head origin main", f"{repos}/{name}")
    write(f"{repos}/web/.grove.toml", 'base_branch = "stage"\n[run]\nx = 1\n')
    sh("git add . && git commit -qm cfg && git push -q origin main main:stage", f"{repos}/web")
    sh(f"'{go}' init '{repos}'")
    sh(f"'{go}' create feat -r api,web,lib -b feat/a-rather-long-branch-name")
    sh(f"'{go}' create café -r café,api -b fix")
    sh(f"'{go}' create gone -r api -b gone")
    sh(f"'{go}' create holes -r api,web -b holes")
    sh("git commit -q --allow-empty -m a && git commit -q --allow-empty -m b", f"{wsdir}/feat/api")
    write(f"{wsdir}/feat/web/new file.txt", "x"); write(f"{wsdir}/feat/web/.grove.toml", "changed")
    sh("git checkout -q --detach", f"{wsdir}/feat/lib")
    shutil.rmtree(f"{wsdir}/gone"); shutil.rmtree(f"{wsdir}/holes/web")
    os.makedirs(f"{wsdir}/.trash/feat-123"); os.makedirs(f"{wsdir}/.trash/old-9")
    path = f"{grove}/state.json"
    state = json.load(open(path))
    state[0]["source"] = {"provider": "github", "url": "https://x.test/?a=1&b=<2>", "ref": "42", "title": 'Fix "it" — now\t!'}
    state[1]["repos"][0]["preserve_branch"] = True
    state.append({"name": "none", "path": home, "branch": "", "created_at": "2026", "repos": []})
    json.dump(state, open(path, "w"), indent=2, ensure_ascii=False)

def run(binary, args, cwd, tty=0, extra=None):
    e = {**env, **(extra or {})}
    if not tty:
        r = subprocess.run([binary, *args], cwd=cwd, env=e, capture_output=True, stdin=subprocess.DEVNULL)
        return r.returncode, r.stdout, r.stderr
    pid, fd = pty.fork()
    if pid == 0:
        fcntl.ioctl(0, termios.TIOCSWINSZ, struct.pack("HHHH", 24, tty, 0, 0))
        os.chdir(cwd); os.execve(binary, [binary, *args], e)
    out = b""
    while True:
        try: chunk = os.read(fd, 65536)
        except OSError: break
        if not chunk: break
        out += chunk
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), out, b""

formats = ["table", "json", "jsonl", "tsv", "name", "path"]
def cases():
    feat = f"{wsdir}/feat/api"
    for f in formats:
        yield ["list", "-o", f], home, 0
        yield ["list", "-s", "-o", f], home, 0
        yield ["ws", "show", "feat", "-o", f], home, 0
        for w in ("feat", "café", "holes", "gone", "none"): yield ["status", w, "-o", f], home, 0
        yield ["status", "feat", "-P", "-o", f], home, 0
    for args in (["ws", "list"], ["ws", "list", "--json"], ["ws", "show"], ["status"], ["status", "-j"], ["status", "-V"], ["doctor"], ["doctor", "--json"], ["doctor", "-j"]):
        yield args, feat, 0
    for args in (["ws", "show", "café"], ["status", "--all", "feat"], ["ws", "show", "nope"], ["ws", "show"], ["status"], ["status", "nope"],
                 ["list", "-j", "-o", "tsv"], ["list", "-o", "xml"], ["list", "-oJSON"], ["list", "-sj"], ["list", "-js=false"], ["list", "--json=maybe"],
                 ["list", "x"], ["status", "a", "b"], ["status", "--bogus"], ["status", "-z"], ["status", "-o"], ["status", "--output"],
                 ["frob"], ["lst"], ["--bogus"], ["-n", "list"], ["ws"], ["ws", "nope"], ["ws", "--help"], ["list", "-h"], ["ws", "list", "--help"],
                 ["ws", "show", "--help"], ["help", "status"], ["status", "--help"], ["doctor", "--help"], ["list", "--", "x"]):
        yield args, home, 0
    for width in (30, 60, 80, 200):
        for args in (["list"], ["list", "-s"], ["status", "feat"], ["ws", "show", "feat"], ["doctor"], ["status", "nope"]):
            yield args, home, width

bad = total = 0
def compare(args, cwd, tty, extra=None, note=""):
    global bad, total
    total += 1
    a, b = run(go, args, cwd, tty, extra), run(blood, args, cwd, tty, extra)
    if a == b: return
    bad += 1
    print(f"\nDIFF gw {' '.join(args)}  {f'(tty {tty})' if tty else ''} {note}")
    for label, x, y in zip(("exit", "stdout", "stderr"), a, b):
        if x != y: print(f"  {label}\n    go    {x!r}\n    blood {y!r}")

setup()
before = {p: open(f"{grove}/{p}").read() for p in ("state.json", "config.toml")}
for args, cwd, tty in cases(): compare(args, cwd, tty)
compare(["status", "feat"], home, 80, {"NO_COLOR": "1"}, "NO_COLOR")
after = {p: open(f"{grove}/{p}").read() for p in before}
if before != after: bad += 1; print("DIFF a read-only command changed state.json or config.toml")

# Config handling, each on a fresh HOME per program so a migration by one is not seen by the other.
real = env["HOME"]
configs = {"legacy": 'repos_dir = "/r"\n[presets.b]\nrepos = ["x"]\n[presets.a]\nrepos = []\n[hooks]\n"odd key" = "x"\npost_create = "a \\"b\\" \\\\ é \\t"\n[hooks.pre_delete]\ncommand = "c"\nstream = true\ntimeout = "5m"\n',
           "relative state_dir": 'state_dir = "x"\n', "tilde state_dir": 'state_dir = "~/st"\n', "empty": "", "bad preset": 'repos_dir="/r"\n[presets."a b"]\nrepos=[]\n'}
for name, text in configs.items():
    got = []
    for binary in (go, blood):
        write(f"{home}/cfg/.grove/config.toml", text); write(f"{home}/cfg/st/state.json", before["state.json"])
        got.append((run(binary, ["list"], home, 0, {"HOME": f"{home}/cfg"}), open(f"{home}/cfg/.grove/config.toml").read()))
    total += 1
    if got[0] != got[1]: bad += 1; print(f"\nDIFF config: {name}\n    go    {got[0]!r}\n    blood {got[1]!r}")
for name, text in {"blank": " \n", "corrupt": "[{", "null source": '[{"name":"a","source":null,"extra":1}]', "null repos": '[{"name":"a","repos":null}]', "null": "null"}.items():
    write(f"{home}/st/.grove/state.json", text)
    compare(["list", "-j"], home, 0, {"HOME": f"{home}/st"}, f"state: {name}")

print(f"\n{total - bad}/{total} cases identical")

if "--bench" in sys.argv:
    state = json.load(open(f"{grove}/state.json"))
    feat = state[0]
    write(f"{home}/many/.grove/state.json", json.dumps([{**feat, "name": f"w{i}"} for i in range(500)]))
    print(f"\n{'median of runs, ms':34}{'go':>8}{'blood':>8}{'blood/go':>10}")
    for label, args, extra, n in (("--version", ["--version"], {}, 100), ("list", ["list"], {}, 100), ("list -j, 500 workspaces", ["list", "-j"], {"HOME": f"{home}/many"}, 50),
                                  ("status, 3 repos", ["status", "feat"], {}, 40), ("list -s, 5 workspaces", ["list", "-s"], {}, 40), ("doctor", ["doctor"], {}, 60)):
        t = {go: [], blood: []}
        for i in range(n + 3):
            for b in (go, blood) if i % 2 else (blood, go):
                s = time.perf_counter(); run(b, args, home, 0, extra); d = time.perf_counter() - s
                if i >= 3: t[b].append(d * 1000)
        g, b = statistics.median(t[go]), statistics.median(t[blood])
        print(f"{label:34}{g:8.1f}{b:8.1f}{b / g:9.2f}x")
    def rss(binary, args, extra):
        r = subprocess.run(["/usr/bin/time", "-l", binary, *args], env={**env, **extra}, cwd=home, capture_output=True, text=True).stderr
        return next(int(l.split()[0]) for l in r.splitlines() if "maximum resident" in l) / 1e6
    print(f"{'peak memory, list -j 500, MB':34}{rss(go, ['list', '-j'], {'HOME': home + '/many'}):8.1f}{rss(blood, ['list', '-j'], {'HOME': home + '/many'}):8.1f}")
    print(f"{'binary size, MB':34}{os.path.getsize(go) / 1e6:8.1f}{os.path.getsize(blood) / 1e6:8.1f}")
shutil.rmtree(home)
sys.exit(bad > 0)
