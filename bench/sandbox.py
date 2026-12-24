"""Runs model-written code with no network and no access to your files.
Uses bubblewrap (bwrap) on Linux, else Docker or Podman. With none of them, run() is not used and coding tasks are skipped,
unless you allow running the code with no sandbox at all (UNSAFE below). That is never chosen on its own."""
import functools, os, shutil, signal, subprocess, sys, tempfile, uuid

UNSAFE = "unsafe-local"                   # not a sandbox: the code runs as you, with your network and your files
ALLOW = "LLMBENCH_ALLOW_UNSAFE_LOCAL"     # "1": use UNSAFE if no sandbox works. start.py --unsafe-local-code sets it
WARNING = ("WARNING: no sandbox. Model-written code runs on this computer as you, with your network and your files. "
           "Limits on time" + ("" if os.name == "nt" else ", CPU, memory and file size" if sys.platform.startswith("linux") else ", CPU and file size") + " make accidents less likely, not impossible.")

def allowed(): return os.environ.get(ALLOW) == "1" or os.environ.get("LLMBENCH_SANDBOX") == UNSAFE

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

# Unix: runs first in the child, sets the limits bwrap gets from prlimit, then becomes the real run. A wrapper rather than
# preexec_fn, which isn't safe with the threads the quality test runs in. No process limit: outside a sandbox it counts all
# of your own processes. macOS doesn't enforce a memory limit, so none is set there.
_LIMITS = """import os, resource, sys
for n, v in (("RLIMIT_CPU", 15), ("RLIMIT_FSIZE", 50000000), ("RLIMIT_CORE", 0)) + ((("RLIMIT_AS", 2000000000),) if sys.platform.startswith("linux") else ()):
    try: resource.setrlimit(getattr(resource, n), (v, v))
    except (AttributeError, ValueError, OSError): pass
os.execv(sys.executable, [sys.executable, "-I", "t.py"])"""

def _job(p):
    """Windows: puts a run that was started paused in a job, then lets it go on. Returns a function that closes the job, and Windows
    then kills everything in it, also what a run that has already ended left behind. Raises OSError if that can't be set up."""
    import ctypes as C
    H, N, D, Q = C.c_void_p, C.c_size_t, C.c_uint32, C.c_int64
    class Limits(C.Structure):   # JOBOBJECT_EXTENDED_LIMIT_INFORMATION
        _fields_ = [("process_time", Q), ("job_time", Q), ("flags", D), ("min_set", N), ("max_set", N), ("processes", D), ("affinity", N), ("priority", D), ("scheduling", D),
                    ("io", Q * 6), ("process_memory", N), ("job_memory", N), ("peak_process", N), ("peak_job", N)]
    k, nt = C.WinDLL("kernel32", use_last_error=True), C.WinDLL("ntdll")
    k.CreateJobObjectW.restype, k.CreateJobObjectW.argtypes = H, [H, H]; k.SetInformationJobObject.argtypes = [H, C.c_int, H, D]
    k.AssignProcessToJobObject.argtypes = [H, H]; k.CloseHandle.argtypes = [H]; nt.NtResumeProcess.argtypes = [H]
    job, run, limits = k.CreateJobObjectW(None, None), int(p._handle), Limits(flags=0x2000)   # 0x2000: kill everything when the job is closed
    if not job: raise C.WinError(C.get_last_error())
    if not (k.SetInformationJobObject(job, 9, C.byref(limits), C.sizeof(limits)) and k.AssignProcessToJobObject(job, run)):
        e = C.WinError(C.get_last_error()); k.CloseHandle(job); raise e
    if nt.NtResumeProcess(run): k.CloseHandle(job); raise OSError("the run couldn't be started")
    return lambda: k.CloseHandle(job)

def _kill_all(p, close_job):
    """Kills an UNSAFE run and what it started, also after the run itself has ended. Unix: its process group. Windows: its job.
    A process that detaches on purpose can survive."""
    try:
        if close_job: close_job()
        elif os.name != "nt": os.killpg(p.pid, signal.SIGKILL)
    except OSError: pass
    try: p.kill()
    except OSError: pass   # Windows refuses this while the run is already ending

def _run_unsafe(d, timeout):
    """No sandbox: an empty environment, so no keys or tokens reach the code, the temporary folder as its working folder,
    the limits above, no console window on Windows, and everything it started killed at the end."""
    env = dict(HOME=d, USERPROFILE=d, TMPDIR=d, TEMP=d, TMP=d, LANG="C.UTF-8", PATH=os.path.dirname(sys.executable) if os.name == "nt" else "/usr/bin:/bin")
    if os.name == "nt":   # Python on Windows needs SYSTEMROOT to start
        env["SYSTEMROOT"] = os.environ.get("SYSTEMROOT", r"C:\Windows")
        cmd, kw = [sys.executable, "-I", "t.py"], dict(creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | 4)   # 4: start paused, for _job()
    else: cmd, kw = [sys.executable, "-I", "-c", _LIMITS], dict(start_new_session=True)
    with subprocess.Popen(cmd, cwd=d, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kw) as p:   # closes the pipes
        close_job = None
        try:
            if os.name == "nt": close_job = _job(p)
            out, err = p.communicate(timeout=timeout)
        except subprocess.TimeoutExpired: return False, "timeout"
        finally: _kill_all(p, close_job)
    return p.returncode == 0, (out[-200:] + err[-400:]).decode("utf8", "replace")

def _run(tool, code, timeout):
    with tempfile.TemporaryDirectory(prefix="llmbench-", ignore_cleanup_errors=True) as d:
        os.chmod(d, 0o755)
        with open(os.path.join(d, "t.py"), "w", encoding="utf-8") as f: f.write(code)
        if tool == UNSAFE: return _run_unsafe(d, timeout)
        cmd, kill = _bwrap(d) if tool == "bwrap" else _container(tool, d)
        try: p = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            if kill: subprocess.run(kill, capture_output=True)
            return False, "timeout"
        return p.returncode == 0, (p.stdout[-200:] + p.stderr[-400:]).decode("utf8", "replace")

@functools.lru_cache(None)
def tool():
    """Name of the first sandbox that really works here, or None. UNSAFE only when allowed() and no sandbox works.
    start.py sets LLMBENCH_SANDBOX to one answer for a whole run: a sandbox's name, or none. Then every model's quality is out of the same points."""
    want = os.environ.get("LLMBENCH_SANDBOX")
    if want == "none": return None
    for t in [want] if want else ("bwrap", "docker", "podman") + ((UNSAFE,) if allowed() else ()):
        if t == UNSAFE or shutil.which(t):
            try:
                if _run(t, "print('ok')", 30 if t == UNSAFE else 300)[0]:   # 300 s: a container image may need downloading
                    if t == UNSAFE: print(WARNING, file=sys.stderr, flush=True)
                    return t
            except OSError: pass
    if want: raise RuntimeError(f"the coding tasks ran in {want} for the earlier models, but {want} isn't working now. Start it again, then run this again")
    return None

def run(code, timeout=20): return _run(tool(), code, timeout)
