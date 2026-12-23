"""Runs model-written code with no network and no access to your files.
Uses bubblewrap (bwrap) on Linux, else Docker or Podman. With none of them, run() is not used and coding tasks are skipped."""
import functools, os, shutil, subprocess, tempfile, uuid

def _bwrap(d):
    c = ["bwrap", "--unshare-all", "--die-with-parent", "--new-session", "--clearenv", "--setenv", "PATH", "/usr/bin", "--ro-bind", "/usr", "/usr"]
    for p in ("/lib", "/lib64", "/bin"):   # layout differs between distributions
        if os.path.islink(p): c += ["--symlink", os.readlink(p), p]
        elif os.path.exists(p): c += ["--ro-bind", p, p]
    c += ["--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp", "--ro-bind", d, "/w", "--chdir", "/tmp"]
    if os.path.exists("/usr/bin/prlimit"): c += ["/usr/bin/prlimit", "--as=2000000000", "--cpu=15", "--nproc=200", "--fsize=50000000"]
    return c + ["/usr/bin/python3", "-I", "/w/t.py"], None

def _container(tool, d):
    n = "llmbench-" + uuid.uuid4().hex[:12]
    return [tool, "run", "--rm", "--name", n, "--network", "none", "--read-only", "--tmpfs", "/tmp", "--memory", "2g", "--cpus", "1",
            "--pids-limit", "200", "--cap-drop", "ALL", "-v", f"{d}:/w:ro", "-w", "/tmp", "python:3-slim", "python", "-I", "/w/t.py"], [tool, "kill", n]

def _run(tool, code, timeout):
    with tempfile.TemporaryDirectory(prefix="llmbench-") as d:
        os.chmod(d, 0o755)
        with open(os.path.join(d, "t.py"), "w", encoding="utf-8") as f: f.write(code)
        cmd, kill = _bwrap(d) if tool == "bwrap" else _container(tool, d)
        try: p = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            if kill: subprocess.run(kill, capture_output=True)
            return False, "timeout"
        return p.returncode == 0, (p.stdout[-200:] + p.stderr[-400:]).decode("utf8", "replace")

@functools.lru_cache(None)
def tool():
    """Name of the first sandbox that really works here, or None.
    start.py sets LLMBENCH_SANDBOX to one answer for a whole run: a sandbox's name, or none. Then every model's quality is out of the same points."""
    want = os.environ.get("LLMBENCH_SANDBOX")
    if want == "none": return None
    for t in [want] if want else ("bwrap", "docker", "podman"):
        if shutil.which(t):
            try:
                if _run(t, "print('ok')", 300)[0]: return t   # 300 s: a container image may need downloading
            except OSError: pass
    if want: raise RuntimeError(f"the coding tasks ran in {want} for the earlier models, but {want} isn't working now. Start it again, then run this again")
    return None

def run(code, timeout=20): return _run(tool(), code, timeout)
