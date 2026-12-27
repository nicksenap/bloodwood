#!/usr/bin/env python3
"""Runs the same story with the Go and the Blood gw, each from scratch at the same path, and compares
every step's output plus what is left on disk: state, config, stats, branches, worktrees, files.

    scenario.py GO_GW BLOOD_GW
"""
import json, os, pty, re, select, shutil, subprocess, sys, tempfile, time

go, blood = map(os.path.abspath, sys.argv[1:3])
base = os.path.realpath(tempfile.mkdtemp(prefix="gw-scenario-"))
home = f"{base}/home"
GIT = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t",
       "GIT_AUTHOR_DATE": "2026-01-01T00:00:00Z", "GIT_COMMITTER_DATE": "2026-01-01T00:00:00Z", "GIT_CONFIG_GLOBAL": "/dev/null"}

def clean(s):
    s = re.sub(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{6}", "<time>", s)
    s = re.sub(r"\d{4}-\d\d-\d\d \d\d:\d\d:\d\d", "<time>", s)
    # Go lists equally used repos in random order.
    s = re.sub(r"(?<=Top Repos:\n)(.*\n)+?(?=\n|$)", lambda m: "".join(sorted(m[0].splitlines(True))), s)
    return re.sub(r"\b\d{18,20}\b", "<ns>", s)

class World:
    def __init__(self, gw):
        self.gw, self.log = gw, []
        shutil.rmtree(home, ignore_errors=True); os.makedirs(f"{home}/repos")
        os.makedirs(f"{home}/bin"); os.symlink(gw, f"{home}/bin/gw")
        self.env = {"HOME": home, "PATH": f"{home}/bin:{os.environ['PATH']}", "TERM": "xterm", **GIT}
    def sh(self, cmd, cwd=home):
        r = subprocess.run(cmd, shell=True, cwd=cwd, env=self.env, capture_output=True, text=True)
        if r.returncode: sys.exit(f"setup failed: {cmd}\n{r.stdout}{r.stderr}")
        return r.stdout
    def repo(self, name, files={}):
        self.sh(f"git init -q -b main --bare remotes/{name}.git && git clone -q remotes/{name}.git repos/{name} 2>/dev/null")
        for f, text in files.items(): open(f"{home}/repos/{name}/{f}", "w").write(text)
        self.sh("git add -A && git commit -q --allow-empty -m one && git push -q origin main && git remote set-head origin main", f"{home}/repos/{name}")
    def advance(self, name, msg="more", branch="main"):
        d = f"{base}/other"; shutil.rmtree(d, ignore_errors=True)
        self.sh(f"git clone -q {home}/remotes/{name}.git {d} && cd {d} && git checkout -q -B {branch} && echo {msg} > {msg} && git add . && git commit -qm {msg} && git push -q origin {branch}")
    def ws(self, name): return f"{home}/.grove/workspaces/{name}"
    def run(self, *args, cwd=home, stdin="", unordered=False, **env):
        r = subprocess.run([self.gw, *args], cwd=cwd, env={**self.env, **env}, input=stdin, capture_output=True, text=True, timeout=60)
        err = clean(r.stderr)
        # Repos are worked on in parallel, so these lines come in any order.
        if unordered: err = "\n".join(sorted(err.split("\n")))
        self.log.append((" ".join(args), {"exit": r.returncode, "stdout": clean(r.stdout), "stderr": err}))
    def type(self, *args, keys=(), cwd=home):
        """Runs in a terminal, pressing `keys`; compares the final screen text and exit code."""
        pid, fd = pty.fork()
        if pid == 0: os.chdir(cwd); os.execve(self.gw, [self.gw, *args], self.env)
        out = b""
        def drain(t):
            nonlocal out
            end = time.time() + 5
            while time.time() < end and select.select([fd], [], [], t)[0]:
                try: chunk = os.read(fd, 65536)
                except OSError: return
                if not chunk: return
                out += chunk
        drain(.4)
        for k in keys:
            try: os.write(fd, k.encode())
            except OSError: break
            drain(.15)
        # A program still waiting for keys after ten seconds is a failure, not a reason to hang.
        code, end = None, time.time() + 10
        while code is None and time.time() < end:
            drain(.1)
            done, status = os.waitpid(pid, os.WNOHANG)
            if done: code = os.waitstatus_to_exitcode(status)
        if code is None: os.kill(pid, 9); os.waitpid(pid, 0); code = "hung"
        os.close(fd)
        self.log.append((f"[tty] {' '.join(args)} keys={list(keys)}", {"exit": code, "screens": clean(out.decode())}))
    def disk(self, label):
        time.sleep(.4)  # trash is unlinked in the background
        def read(p):
            try: return clean(open(f"{home}/.grove/{p}").read())
            except OSError: return None
        git = {}
        for r in sorted(os.listdir(f"{home}/repos")):
            d = f"{home}/repos/{r}"
            if os.path.isdir(f"{d}/.git"):
                git[r] = self.sh("git for-each-ref refs/heads --format='%(refname:short) %(objectname:short) %(upstream:short)'; git worktree list --porcelain | grep -v ^HEAD", d)
        trees = sorted(os.path.join(p, f)[len(home):] for p, ds, fs in os.walk(f"{home}/.grove") for f in ds + fs if "/.git/" not in p and f != "update-check.json")  # the port has no update check
        modes = {f: oct(os.stat(f"{home}/.grove/{f}").st_mode) for f in ("state.json", "config.toml", "stats.json", "state.lock", "grove.log") if os.path.exists(f"{home}/.grove/{f}")}
        self.log.append((f"disk after {label}", {"state": read("state.json"), "config": read("config.toml"), "stats": read("stats.json"), "git": git, "files": trees, "modes": modes}))

def lifecycle(w):
    for n in ("api", "web", "lib"): w.repo(n)
    w.run("create", "x", "-r", "api", "-b", "b"); w.run("repos"); w.run("add-dir", "repos")
    w.run("init"); w.run("init", "nope"); w.run("init", "repos"); w.run("init", "repos"); w.disk("init")
    w.run("repos"); w.run("repos", "-j"); w.run("repos", "-o", "tsv")
    w.run("create", "one", "-r", "api,web", "-b", "feat/x"); w.run("create", "one", "-r", "api", "-b", "z")
    w.run("create", "-r", "lib", "-b", "/a b/c/"); w.run("create", "two", "-r", "nope", "-b", "b"); w.run("create", "two", "-r", "api"); w.run("create", "two", "-r", "api", "-b", "feat/x")
    w.disk("create")
    w.run("create", "cd", "-r", "lib", "-b", "cd", GROVE_CD_FILE=f"{home}/cd"); w.log.append(("cd file", open(f"{home}/cd").read()))
    w.run("add-repo", "one", "-r", "lib, api"); w.run("add-repo", "one", "-r", "lib"); w.run("add-repo", "one", "-r", "zzz"); w.run("add-repo", "one", "--repos", f"file://{home}/remotes/web.git")
    w.run("remove-repo", "one", "-r", "lib", stdin="n\n"); open(f"{w.ws('one')}/api/dirt", "w").write("x")
    w.run("remove-repo", "one", "-r", "lib,api", stdin="y\n"); w.run("remove-repo", "one", "-r", "lib", stdin="yes\n"); w.run("remove-repo", "one", "-r", "api", "-f"); w.disk("repos")
    w.run("rename", "one", "--to", "uno"); w.run("rename", "uno"); w.run("rename", "uno", "--to", "cd"); w.run("rename", "nope", "--to", "q"); w.disk("rename")
    w.run("go", "uno"); w.run("go", "nope"); w.run("go", "-b"); w.run("go", "-b", cwd=w.ws("uno")); w.run("go", "cd", "-d", cwd=w.ws("uno")); w.run("go", "cd", "-d", cwd=w.ws("cd")); w.run("go", "-c")
    w.disk("go"); w.run("delete", "nope"); w.run("delete", "cd", "--yes"); w.run("delete", "--stdin"); w.run("delete", "--stdin", "--yes"); w.run("delete", "--stdin", "--yes", stdin="cd\n\n cd \n"); w.disk("delete")
    w.run("delete"); w.run("stats"); w.run("create", "all", "--all", "-b", "all"); w.run("create", "new", "--all", "-b", "new", "--replace", "-f", cwd=f"{w.ws('all')}/api"); w.run("create", "n2", "--all", "-b", "n2", "--replace"); w.disk("replace")
    w.run("bug-report", "--print") if False else None

def cloning(w):
    w.repo("api"); w.sh("git init -q -b main --bare remotes/far.git"); w.advance("far"); w.run("init", "repos")
    url = f"file://{home}/remotes/far.git"
    w.run("create", "c", "-r", f"api,{url}", "-b", "c"); w.run("add-repo", "c", "-r", url); w.disk("clone")
    os.makedirs(f"{home}/repos/bad"); w.run("create", "d", "-r", f"file://{home}/remotes/bad.git", "-b", "d")
    w.sh("git init -q repos/odd"); w.run("create", "d", "-r", f"file://{home}/remotes/odd.git", "-b", "d")
    w.sh(f"git -C repos/odd remote add origin {home}/remotes/api.git"); w.run("create", "d", "-r", f"file://{home}/remotes/odd.git", "-b", "d"); w.disk("bad clones")

def rollback(w):
    w.repo("api"); w.repo("web"); w.repo("lib"); w.run("init", "repos")
    w.sh("git worktree add -q ../../taken -b busy", f"{home}/repos/web")
    w.run("create", "r", "-r", "api,web", "-b", "busy"); w.run("create", "r", "-r", "api", "-b", "bad..name"); w.run("create", "r", "-r", "api", "-b", "main"); w.disk("rollback")
    w.run("create", "ok", "-r", "api", "-b", "busy"); w.run("add-repo", "ok", "-r", "lib,web"); w.disk("add rollback")
    w.sh("git branch keep", f"{home}/repos/lib"); w.run("create", "k", "-r", "lib", "-b", "keep"); w.run("delete", "k"); w.disk("existing branch")
    w.sh("git checkout -q --detach", f"{home}/repos/api"); w.run("create", "m", "-r", "api", "-b", "main"); w.run("delete", "m"); w.disk("base branch kept")

def tracking(w):
    w.repo("api"); w.repo("web"); w.run("init", "repos"); w.advance("api", "pr", "pr-1")
    w.run("create", "t", "-r", "api,web", "-b", "pr-1", "--track", "--source-provider", "github", "--source-url", "https://x/1?a&b", "--source-ref", "1", "--source-title", "It's <new>"); w.disk("track"); w.run("status", "t"); w.run("ws", "show", "t", "-j")

def syncing(w):
    w.repo("api", {".grove.toml": 'pre_sync = "echo pre >> $HOME/log"\npost_sync = "echo post >> $HOME/log"\n'}); w.repo("web"); w.repo("lib"); w.repo("dirty"); w.repo("loose")
    w.run("init", "repos"); w.run("create", "s", "--all", "-b", "s")
    for n in ("api", "lib", "dirty"): w.advance(n)
    open(f"{w.ws('s')}/dirty/x", "w").write("x"); open(f"{w.ws('s')}/lib/more", "w").write("clash"); w.sh("git add . && git commit -qm clash", f"{w.ws('s')}/lib")
    w.run("sync", "s", unordered=True); w.disk("sync"); w.log.append(("sync log", open(f"{home}/log").read())); w.run("sync", cwd=f"{w.ws('s')}/web", unordered=True); w.run("sync")
    w.sh("git checkout -q --detach", f"{w.ws('s')}/api"); w.sh("git checkout -q -b side", f"{w.ws('s')}/web"); w.sh("git checkout -q -b side && git add . ", f"{w.ws('s')}/dirty")
    w.run("reset", "s", unordered=True); w.run("reset", "s", "--discard", unordered=True); w.run("status", "s"); w.disk("reset")
    shutil.rmtree(f"{home}/remotes/loose.git"); w.run("sync", "s", unordered=True)

def hooks(w):
    w.repo("api", {".grove.toml": 'setup = ["echo setup; gw list -o name", "echo err >&2; exit 4", "gw rename h --to h2 ; gw rename h2 --to h"]\nteardown = "echo down >> $HOME/log; gw list -o name >> $HOME/log"\n'}); w.repo("web"); w.run("init", "repos")
    conf = open(f"{home}/.grove/config.toml").read()
    def set(text): open(f"{home}/.grove/config.toml", "w").write(conf + "\n[hooks]\n" + text)
    set('''post_create = "echo {name} {path} {branch} [{source_url}] {nope} >> $HOME/log"\npre_delete = "echo bye {name}; exit 3"\npost_add_repo = {command = "echo added; printf tail", stream = true}\n''')
    w.run("create", "h", "-r", "api", "-b", "it's/{path}", "--source-url", "u v"); w.run("add-repo", "h", "-r", "web"); w.run("delete", "h"); w.log.append(("hook log", open(f"{home}/log").read())); w.disk("hooks")
    set('post_create = {command = "echo out; exit 2", on_failure = "abort"}\npre_delete = {command = "sleep 30 & sleep 30", timeout = "300ms", on_failure = "ABORT"}\non_close = "echo closing; exit 9"\n')
    w.run("create", "h", "-r", "web", "-b", "h"); w.run("delete", "h"); w.run("go", "-c"); w.run("-n", "delete", "h"); w.run("go", "-c", "-n"); w.disk("abort")
    for cmd in ("echo team/{branch}", "true", "echo a; echo b", "echo 'bad name'", "echo oops >&2; exit 1", "echo -- -x", "echo noise >&2; echo quiet/{name}"):
        for stream in ("false", "true"):
            set(f"resolve_branch = {{command = {json.dumps(cmd)}, stream = {stream}, timeout = \"1m\"}}\n"); w.run("create", "q", "-r", "web", "-b", "t"); w.run("-n", "delete", "q") if os.path.exists(w.ws("q")) else None
    set('post_create = {command = "echo x", timeout = "soon"}\n'); w.run("create", "q", "-r", "web", "-b", "q"); w.disk("resolve")

def pruning(w):
    w.repo("api"); w.repo("web"); w.run("init", "repos")
    for n in ("old", "new", "gone", "part"): w.run("create", n, "-r", "api,web", "-b", n)
    p = f"{home}/.grove/state.json"; s = json.load(open(p)); s[0]["created_at"] = "2025-01-01T10:00:00.000000"; s[3]["created_at"] = "2025-06-01T10:00:00"; json.dump(s, open(p, "w")); shutil.rmtree(w.ws("gone")); shutil.rmtree(f"{w.ws('part')}/web")
    # Ages of old workspaces do not depend on the second the run happens in.
    for a in ("7d", "2w", "0h", "3", "-1d", "x", "5y", "", " 1d ", "12h"): w.run("prune", "--min-age", a)
    w.run("prune", "-j"); w.run("doctor"); os.makedirs(f"{w.ws('.trash')}/junk-1"); os.makedirs(f"{w.ws('.trash')}/old-1"); w.run("doctor", "--fix"); w.disk("fix"); w.run("doctor", "--fix"); w.run("doctor")
    w.run("prune", "--yes"); w.disk("prune"); w.run("prune", "--yes", "-j"); w.run("unlink-trash", home); w.run("unlink-trash", f"{home}/.trash/../repos")
    r = f"{home}/repos/api"
    w.sh("git branch merged-a; git branch merged-b; git branch ahead; git switch -q ahead; git commit -q --allow-empty -m z; git push -q -u origin ahead; git switch -q main; git push -q origin :ahead; git branch zz", r)
    w.run("prune", "branches"); w.run("prune", "branches", "-j", "--gone"); w.run("prune", "branches", "--gone", "--fetch", "--yes"); w.disk("prune branches"); w.run("prune", "branches")

def settings(w):
    w.repo("api"); w.repo("web"); os.makedirs(f"{home}/repos/deep/er"); w.sh("git init -q repos/deep/er/nested; git clone -q remotes/api.git repos/deep/api 2>/dev/null; git init -q repos/node_modules; git init -q repos/.hidden; git init -q -b main repos/deep/web"); w.run("init", "repos"); w.run("repos")
    for a in (("list",), ("list", "-j"), ("add", "p1", "-r", "api, web"), ("add", "bad name", "-r", "api"), ("add",), ("add", "p1", "-r", "web"), ("add", "a0", "-r", "x"), ("list", "-j"), ("show", "p1"), ("show", "p1", "-j"), ("show", "no"), ("remove", "no"), ("remove", "p1")): w.run("preset", *a)
    w.disk("preset"); w.run("create", "p", "-p", "a0", "-b", "p"); w.run("create", "p", "-p", "zz", "-b", "p"); w.run("preset", "remove", "a0"); w.disk("last preset"); w.run("preset", "remove", "a0")
    os.makedirs(f"{home}/more"); w.run("add-dir", "more"); w.run("add-dir", "more/../more/"); w.run("remove-dir", "x"); w.run("remove-dir", "more"); w.disk("dirs"); w.run("remove-dir", "repos"); w.run("repos"); w.run("create", "e", "-r", "a", "-b", "e")
    for a in ([], ["ls"], ["list", "-j"], ["search"], ["search", "CODE"], ["search", "zz"], ["search", "zz", "-j"], ["remove", "x"], ["remove", "../x"], ["install", "zz"], ["install", "a/"], ["upgrade", "x"], ["upgrade"]): w.run("plugin", *a)
    os.makedirs(f"{home}/.grove/plugins"); f = f"{home}/.grove/plugins/gw-hey"; open(f, "w").write('#!/bin/sh\necho "[$@]"; env | grep ^GROVE | sort; exit 5\n'); os.chmod(f, 0o755)
    shutil.copy(f, f"{home}/bin/gw-path"); w.run("hey", "a b", "--flag", "-x"); w.run("-n", "path"); w.run("plugin", "list"); w.run("plugin", "rm", "hey"); w.run("hey")
    for s in ("bash", "nu", "nushell", "zsh"): w.run("shell-init", "--shell", s)
    for c in ("init", "create", "ws delete", "delete", "prune", "prune branches", "go", "add-repo", "remove-repo", "repos", "rename", "sync", "reset", "stats", "shell-init", "preset", "preset add", "preset list", "preset show", "preset remove", "add-dir", "remove-dir", "plugin", "plugin install", "plugin search", "plugin list", "plugin remove", "plugin upgrade", "bug-report", "ws", "unlink-trash"): w.run(*c.split(), "--help")
    w.run(); w.run("help"); w.run("add-dir"); w.run("preset", "show"); w.run("plugin", "install")
    for t in (("",), ("st",), ("status", ""), ("ws", ""), ("create", "--p"), ("create", "-p", ""), ("create", "-b", ""), ("create", "-r", ""), ("create", "-"), ("plugin", "")):
        r = subprocess.run([w.gw, "__complete", *t], cwd=home, env=w.env, capture_output=True, text=True); w.log.append((f"__complete {t}", sorted(r.stdout.split("\n"))))

def menus(w):
    for n in ("api", "web", "lib"): w.repo(n)
    w.run("init", "repos"); up, down, left, right, esc = "\x1b[A", "\x1b[B", "\x1b[D", "\x1b[C", "\x1b"
    w.type("create", "m1", "-b", "m1", keys=("x", "\t", down, "\t", up, "/", "w", "e", "\r", "\t", "\r", "y", "\r", "best", "\r"))
    w.type("create", "m2", "-b", "m2", keys=(right, "l", left, "\r")); w.type("create", "m3", "-b", "m3", keys=(right, right, "\t", "\r")); w.type("create", keys=(right, down, "\r", "typed/name", "\r")); w.type("create", keys=(esc,)); w.type("create", keys=("\x03",))
    w.type("go", keys=("j", "j", "k", "\r")); w.type("go", keys=("/", "3", "\r")); w.type("go", keys=("/", "q", "q", "\x7f", esc, esc)); w.type("go", keys=("\x1b[F", "\r"), cwd=w.ws("m1"))
    w.type("remove-repo", "m3", keys=(down, "\t", "\r", "y", "\r")); w.type("add-repo", "m2", keys=("\t", "\r")); w.type("rename", "--to", "z9", keys=("\r",)); w.type("preset", "add", keys=("pp", "\r", "\t", "\r")); w.type("preset", "remove", keys=("\r",)); w.type("delete", keys=("\r",)); w.type("delete", keys=("\t", "\r")); w.disk("menus")

def broken(w):
    for n in ("api", "web"): w.repo(n)
    w.run("init", "repos"); w.run("create", "b", "-r", "api,web", "-b", "b"); open(f"{w.ws('b')}/api/work", "w").write("precious")
    # The source repo is gone, so deleting must fail and put everything back.
    os.rename(f"{home}/repos/web", f"{home}/hidden"); w.run("delete", "b"); w.run("prune", "--min-age", "0d", "--yes"); w.disk("failed delete"); w.log.append(("kept file", open(f"{w.ws('b')}/api/work").read()))
    os.rename(f"{home}/hidden", f"{home}/repos/web"); w.run("status", "b"); w.run("remove-repo", "b", "-r", "api,web", stdin="y\n"); w.run("delete", "b"); w.disk("retried delete")
    # Many at once: every record must survive.
    ps = [subprocess.Popen([w.gw, "create", f"p{i}", "-r", "api,web", "-b", f"p{i}"], env=w.env, cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(8)]
    codes = [p.wait(60) for p in ps]; names = sorted(x["name"] for x in json.load(open(f"{home}/.grove/state.json"))); w.log.append(("8 creates at once", (codes, names)))
    ps = [subprocess.Popen([w.gw, "delete", f"p{i}"], env=w.env, cwd=home, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) for i in range(8)]
    codes = [p.wait(60) for p in ps]; w.log.append(("8 deletes at once", (codes, open(f"{home}/.grove/state.json").read())))
    open(f"{home}/.grove/state.json", "w").write("[{"); w.run("create", "c", "-r", "api", "-b", "c"); w.run("delete", "x"); w.run("doctor", "--fix"); w.log.append(("corrupt state kept", open(f"{home}/.grove/state.json").read()))

stories = [lifecycle, cloning, rollback, tracking, syncing, hooks, pruning, settings, menus, broken]
only = sys.argv[3:]
bad = total = expected = 0
# The Go gw never sees the alphabetically last branch: trimming git's output eats that line's fields.
known = {"prune branches", "prune branches -j --gone", "prune branches --gone --fetch --yes", "disk after prune branches"}
for story in stories:
    if only and story.__name__ not in only: continue
    logs = []
    for gw in (go, blood):
        w = World(gw); story(w); logs.append(w.log)
    diffs = 0
    for (name, a), (_, b) in zip(*logs):
        total += 1
        if a == b: continue
        if name in known: expected += 1; continue
        diffs += 1; print(f"\nDIFF {story.__name__}: {name}")
        if isinstance(a, dict):
            for k in a:
                if a[k] != b[k]: print(f"  {k}\n    go    {a[k]!r}\n    blood {b[k]!r}")
        else: print(f"    go    {a!r}\n    blood {b!r}")
    if len(logs[0]) != len(logs[1]): diffs += 1; print(f"DIFF {story.__name__}: different number of steps")
    bad += diffs; print(f"{story.__name__}: {len(logs[0]) - diffs}/{len(logs[0])} steps identical", flush=True)
print(f"\n{total - bad - expected}/{total} steps identical, {expected} differ because of a known Go bug")
shutil.rmtree(base); sys.exit(bad > 0)
