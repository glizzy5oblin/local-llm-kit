#!/usr/bin/env python3
"""Tests local models one by one on this machine, under the same conditions. Python 3.10+, no packages needed.

  python3 bench.py check              check the config, the sandbox and the memory reading
  python3 bench.py all                long, lanes, agent and quality for every model, then the report
  python3 bench.py long|lanes|agent|quality
  python3 bench.py tune --models X    compare the speed settings in the config's "tune" section
  python3 bench.py report             rebuild results/REPORT.md

Options: --config FILE (default config.json)   --models a,b   --redo (repeat tests that already have a result)
Finished tests are skipped, so an interrupted run can be continued with the same command.
"""
import argparse, atexit, glob, json, os, platform, random, re, shutil, signal, statistics, subprocess, sys, threading, time, urllib.error, urllib.request
import agent, quality, sandbox

HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "results")
CFG = {}; SRV = None; LOG = ""; ARGV = []

# ---------- server and measurements ----------
def server():
    """The server command. A list in the config allows a wrapper, such as ["python3", "server.py"]."""
    s = CFG["server"]; return [os.path.expanduser(x) for x in (s if isinstance(s, list) else [s])]

def url(): return f"http://127.0.0.1:{CFG['port']}"

def http(path, body=None, timeout=None):
    q = urllib.request.Request(url() + path, None if body is None else json.dumps(body).encode(), {"Content-Type": "application/json"})
    try: return urllib.request.urlopen(q, timeout=timeout or CFG["request_timeout"])
    except urllib.error.HTTPError as e: raise RuntimeError(f"HTTP {e.code}: {e.read().decode(errors='replace')[:200]}") from None

def healthy():
    try:
        with http("/health", timeout=3) as r: return r.status == 200
    except Exception: return False

def count_tokens(text):
    with http("/tokenize", {"content": text}) as r: return len(json.load(r)["tokens"])

def chat(messages, **k):
    with http("/v1/chat/completions", dict(model="local", messages=messages, **k)) as r: return json.load(r)

WIN_MEMORY = """$ErrorActionPreference='SilentlyContinue'; $c='Win32_PerfFormattedData_GPUPerformanceCounters_'
$p=@(Get-CimInstance ($c+'GPUProcessMemory') | Where-Object { $_.Name -like 'pid_@PID_*' }); $a=@(Get-CimInstance ($c+'GPUAdapterMemory'))
function Total($x,$n) { if ($x.Count) { [math]::Floor(($x | Measure-Object $n -Sum).Sum / 1MB) } else { $null } }
ConvertTo-Json -Compress @{ ram=[math]::Floor((Get-Process -Id @PID).WorkingSet64 / 1MB); own=(Total $p 'DedicatedUsage'); shared=(Total $p 'SharedUsage'); card=(Total $a 'DedicatedUsage') }"""
# For PCs that lack those classes. Second choice, because the counter names can be translated on Windows in other languages.
WIN_COUNTERS = """$ErrorActionPreference='SilentlyContinue'
$s=@((Get-Counter -Counter '\\GPU Process Memory(pid_@PID_*)\\Dedicated Usage','\\GPU Process Memory(pid_@PID_*)\\Shared Usage','\\GPU Adapter Memory(*)\\Dedicated Usage').CounterSamples)
function Total($like) { $x=@($s | Where-Object { $_.Path -like $like }); if ($x.Count) { [math]::Floor(($x | Measure-Object CookedValue -Sum).Sum / 1MB) } else { $null } }
ConvertTo-Json -Compress @{ ram=[math]::Floor((Get-Process -Id @PID).WorkingSet64 / 1MB); own=(Total '*gpu process memory*dedicated usage'); shared=(Total '*gpu process memory*shared usage'); card=(Total '*gpu adapter memory*dedicated usage') }"""
WIN_SCRIPTS = [WIN_MEMORY, WIN_COUNTERS]
def win_memory(pid):
    """Windows' own counters, in MiB: the process's RAM, its dedicated and shared GPU memory, and all dedicated GPU memory in use."""
    m = {}
    for s in list(WIN_SCRIPTS):
        try:
            o = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", s.replace("@PID", str(pid))], capture_output=True, text=True, timeout=60).stdout
            m = {k: None if v is None else int(v) for k, v in json.loads(o).items()}
        except (OSError, ValueError, subprocess.TimeoutExpired): continue
        if m.get("card") is not None: WIN_SCRIPTS[:] = [s]; break   # it works here, so use only this one from now on
    return m

def spill_note(own, shared, args):
    """Windows can quietly move GPU memory that doesn't fit into normal RAM, which is very slow. Integrated graphics always use shared memory, so they are left out."""
    if not shared or not own or shared < 512 or own < 2048: return None
    moved = any(a in ("--n-cpu-moe", "-ncmoe", "--cpu-moe", "-cmoe", "--override-tensor", "-ot") for a in args)
    return f"{shared} MiB of GPU memory is in normal RAM" + (", which may just be the layers moved there on purpose" if moved else ": this setup probably doesn't fit the card, so its speeds can't be trusted")

def gpu_mib():
    """Dedicated GPU memory in use, all cards together, or None if it can't be read (Apple, CPU, Intel on Linux)."""
    if shutil.which("nvidia-smi"):
        o = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"], capture_output=True, text=True).stdout
        v = [int(x) for x in o.split() if x.isdigit()]
        if v: return sum(v)
    v = []
    for f in glob.glob("/sys/class/drm/card*/device/mem_info_vram_used"):   # AMD on Linux
        with open(f) as h: v.append(int(h.read()) // 2**20)
    return sum(v) if v else None

def ram_mib():
    """Memory the server process holds. On Apple Silicon this may leave out part of what the GPU uses."""
    if not SRV: return None
    o = subprocess.run(["ps", "-o", "rss=", "-p", str(SRV.pid)], capture_output=True, text=True).stdout.strip()
    return int(o) // 1024 if o.isdigit() else None

class Peak:
    """Highest memory use while a test runs."""
    def __enter__(s):
        s.gpu = s.ram = s.own = s.shared = None; s.done = threading.Event(); s.t = threading.Thread(target=s._loop, daemon=True); s.t.start(); return s
    def _loop(s):
        while True:
            if os.name == "nt" and SRV:
                w = win_memory(SRV.pid); g = gpu_mib(); new = dict(gpu=w.get("card") if g is None else g, ram=w.get("ram"), own=w.get("own"), shared=w.get("shared"))
            else: new = dict(gpu=gpu_mib(), ram=ram_mib())
            for k, v in new.items():
                if v is not None: setattr(s, k, max(getattr(s, k) or 0, v))
            if s.done.wait(1): return
    def __exit__(s, *a): s.done.set(); s.t.join()
    def note(s):
        n = spill_note(s.own, s.shared, ARGV); return {"note": n} if n else {}

def stop():
    global SRV
    if SRV:
        SRV.terminate()
        try: SRV.wait(30)
        except subprocess.TimeoutExpired: SRV.kill(); SRV.wait()
        SRV = None; time.sleep(3)
atexit.register(stop)
for s in ("SIGTERM", "SIGBREAK"):   # SIGBREAK: the window was closed on Windows. Never leave the server running.
    if hasattr(signal, s): signal.signal(getattr(signal, s), lambda *a: sys.exit(1))

def start(model, name, lanes, ctx, ub=256, extra=()):
    """Starts the server. Returns an error message, or None when it is ready."""
    global SRV, LOG, ARGV
    if healthy(): sys.exit(f"Something is already answering on port {CFG['port']}. Stop it, or change the port in the config.")
    m = CFG["models"][model]; env = dict(os.environ)
    if CFG.get("library_path"):
        k = {"darwin": "DYLD_LIBRARY_PATH", "win32": "PATH"}.get(sys.platform, "LD_LIBRARY_PATH")
        env[k] = os.pathsep.join(filter(None, [os.path.expanduser(CFG["library_path"]), env.get(k)]))
    LOG = os.path.join(OUT, "logs", f"{model}-{name}.log")
    cmd = [*server(), "-m", os.path.expanduser(m["path"]), "--alias", "local", *CFG["common_args"], "-ub", str(ub),
           *m.get("args", []), *extra, "-np", str(lanes), "-c", str(ctx), "--host", "127.0.0.1", "--port", str(CFG["port"])]
    ARGV = cmd
    with open(LOG, "w") as f: SRV = subprocess.Popen(cmd, stdout=f, stderr=subprocess.STDOUT, env=env)
    for _ in range(CFG["start_timeout"]):
        if SRV.poll() is not None: SRV = None; return "did not start: " + log_error()
        if healthy(): return None
        time.sleep(1)
    stop(); return "not ready in time"

def log_error():
    with open(LOG, errors="replace") as f: T = f.read().splitlines()
    for pat in (r"out of memory|unable to allocate|failed to allocate|resource allocation failed", r"no such file|invalid argument|unknown argument|failed to open", r"failed to|error"):
        L = [x.strip() for x in T if re.search(pat, x, re.I)]
        if L: return L[0][:200]
    return "see " + os.path.basename(LOG)

def failure(e):
    """Says whether a failed request also took the server down."""
    time.sleep(1)
    return f"server crashed: {log_error()}" if SRV and SRV.poll() is not None else f"{type(e).__name__}: {e}"[:200]

def stream(prompt, max_tokens, **k):
    now = time.perf_counter; t0 = now(); first = last = None; text = ""; use = {}; fin = None   # time.time() can stand still for 16 ms on Windows
    with http("/v1/chat/completions", dict(model="local", stream=True, stream_options={"include_usage": True}, max_tokens=max_tokens,
              messages=[{"role": "user", "content": prompt}], **k)) as r:
        for l in r:
            if not l.startswith(b"data: ") or b"[DONE]" in l: continue
            d = json.loads(l[6:]); use = d.get("usage") or use
            if d.get("error"): raise RuntimeError(str(d["error"])[:200])
            for c in d.get("choices") or []:
                fin = c.get("finish_reason") or fin; x = c.get("delta", {})
                if x.get("content") or x.get("reasoning_content"): last = now(); first = first or last; text += x.get("content") or ""
    if first is None or not use: raise RuntimeError("no text came back")
    return dict(t0=t0, first=first, last=last, text=text, read=use["prompt_tokens"], wrote=use["completion_tokens"], finish=fin,
                write_tps=(use["completion_tokens"] - 1) / max(last - first, 1e-6))

# ---------- results ----------
def results():
    """Latest result of every test."""
    d = {}; p = os.path.join(OUT, "results.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for l in f: r = json.loads(l); d[r["model"], r["test"], r["setup"]] = r
    return d

def save(model, test, setup, **r):
    with open(os.path.join(OUT, "results.jsonl"), "a", encoding="utf-8") as f:
        f.write(json.dumps(dict(model=model, test=test, setup=setup, time=time.strftime("%Y-%m-%d %H:%M:%S"), **r)) + "\n")
    print("   ", r.get("error") or ", ".join(f"{k} {v}" for k, v in r.items()), flush=True)

def todo(model, test, setup):
    if not ARGS.redo and (model, test, setup) in results(): return False
    print(f"== {model}: {test} {setup}", flush=True); return True

# ---------- tests ----------
NOTE = "Background note {i}.{k}: the service handles uploads, retries, audit logs and nightly reports for team {i}. "
def notes(target, i=15):
    """Filler text of about `target` tokens."""
    per = count_tokens("".join(NOTE.format(i=i, k=k) for k in range(1000, 1400))) / 400
    return [NOTE.format(i=i, k=k) for k in range(1000, 1000 + max(0, int(target / per)))]

def test_long(m):
    """One chat filled to 93%, with codes hidden near the start, middle and end."""
    for ctx in CFG["contexts"]:
        if not todo(m, "long", ctx): continue
        err = start(m, f"long-{ctx}", 1, ctx)
        if err: save(m, "long", ctx, error=err); continue
        with Peak() as p:
            try:
                codes = {c: str(random.randint(10000, 99999)) for c in ("amber", "cobalt", "violet")}; parts = notes(ctx * .93 - 200); n = len(parts)
                for (c, v), d in zip(codes.items(), (.9, .5, .1)): parts.insert(int(n * d), f"Important: the {c} vault code is {v}. ")
                r = stream("".join(parts) + "\nWhat are the amber, cobalt and violet vault codes? Answer with the three codes.", 4000); err = None
            except Exception as e: err = failure(e)
        if err: save(m, "long", ctx, error=err)
        else:
            wait = r["first"] - r["t0"]
            save(m, "long", ctx, tokens=r["read"], wait_s=round(wait, 1), read_tps=round(r["read"] / wait), write_tps=round(r["write_tps"], 1),
                 codes=sum(v in r["text"].replace(",", "") for v in codes.values()), gpu_mib=p.gpu, ram_mib=p.ram, **p.note())
        stop()

TOPICS = ["a token-bucket rate limiter in Python", "a thread-safe LRU cache in Rust", "a B-tree insert in C++", "a Markdown table parser in TypeScript",
          "a retrying HTTP client in Go", "an arena allocator in C", "a topological sort with cycle reporting in Python", "a ring buffer in Rust",
          "a trie autocomplete in Java", "a SQL migration runner in Python", "a websocket chat server in Go", "an interval tree in C++",
          "a diff algorithm in TypeScript", "a job queue with priorities in Python", "a JSON tokenizer in Rust", "a consistent-hash ring in Go"]
def burst(lanes, fill, tokens):
    """Every lane sends its own chat at the same moment."""
    prompts = ["".join(notes(fill, 10 + i)) + f"\nWrite {TOPICS[i % len(TOPICS)]}, then explain how it works and show tests. Variant {i}, run {time.time_ns()}."
               for i in range(lanes)]
    out = [None] * lanes; gate = threading.Event()
    def one(i):
        gate.wait()
        try: out[i] = stream(prompts[i], tokens, temperature=1.0, ignore_eos=True)
        except Exception as e: out[i] = e
    ts = [threading.Thread(target=one, args=(i,)) for i in range(lanes)]; [t.start() for t in ts]; gate.set(); [t.join() for t in ts]
    ok = [o for o in out if isinstance(o, dict)]
    if not ok: raise out[0]
    wall = max(o["last"] for o in ok) - min(o["t0"] for o in ok)
    return dict(all_tps=round(sum(o["wrote"] for o in ok) / wall, 1), each_tps=round(statistics.median(o["write_tps"] for o in ok), 1),
                longest_wait_s=round(max(o["first"] - o["t0"] for o in ok), 1), fails=lanes - len(ok))

def test_lanes(m):
    """Several chats at once: all short, then all about 90% full."""
    for n, each, ub in CFG["lanes"]:
        s = f"{n}x{each}"
        if not todo(m, "lanes", s): continue
        err = start(m, f"lanes-{s}", n, n * each, ub); r = {}
        if not err:
            with Peak() as p:
                try: r["short"] = burst(n, min(300, each // 4), min(256, each // 4)); r["full"] = burst(n, each * .9 - 250, min(128, each // 16))
                except Exception as e: err = failure(e)
            r["gpu_mib"] = p.gpu; r.update(p.note())
        save(m, "lanes", s, **r, **({"error": err} if err else {})); stop()

def test_agent(m):
    a = CFG["agent"]; s = f"{a['files']} files, {a['job_tokens']} tokens"
    if not todo(m, "agent", s): return
    err = start(m, "agent", 1, a["context"])
    if err: save(m, "agent", s, error=err); return
    with Peak() as p:
        try: f = agent.fix(chat, a["time_limit"]); r = agent.read(chat, count_tokens, a["files"], a["job_tokens"], a["time_limit"]); err = None
        except Exception as e: err = failure(e)
    if err: save(m, "agent", s, error=err)
    else:
        with open(os.path.join(OUT, "answers", f"agent-{m}.json"), "w", encoding="utf-8") as h: json.dump(dict(fix=f, read=r), h, indent=1)
        save(m, "agent", s, bug_fixed=f["ok"], fix_s=f["sec"], right=r["right"], files=r["count"], read_s=r["sec"], steps=r["steps"],
             peak_tokens=r["peak_tokens"], ended=r["end"], gpu_mib=p.gpu, **p.note())
    stop()

def test_quality(m):
    q = CFG["quality"]; path = os.path.join(OUT, "answers", f"quality-{m}.jsonl")
    def keep(r):
        with open(path, "a", encoding="utf-8") as f: f.write(json.dumps(r) + "\n")
    for s, lanes, ctx, doc in (("short", q["lanes"], q["lanes"] * q["context_per_lane"], None), ("long", 1, q["long_context"], q["long_document_tokens"])):
        if not todo(m, "quality", s): continue
        err = start(m, f"quality-{s}", lanes, ctx)
        if err: save(m, "quality", s, error=err); continue
        t0 = time.time(); r = quality.run(chat, keep, lanes, doc)
        if r["errors"] and SRV.poll() is not None: r["error"] = "server crashed: " + log_error()
        save(m, "quality", s, minutes=round((time.time() - t0) / 60, 1), **r); stop()

JOBS = {"new code": "Ignore the notes. Write a Python class for a thread-safe priority job queue with retries, and explain it.",
        "planning": "Ignore the notes. Plan a move of a small web shop to a new server in detailed steps, with risks.",
        "rewriting": "Ignore the notes. Rewrite this file with type hints and change nothing else:\n\n" + agent.fix_files()["mod1.py"]}
def tune_one(m, v):
    """Measures one set of extra options and saves the result."""
    ctx = CFG["tune"]["context"]; s = " ".join(v) or "(baseline)"; err = start(m, "tune", 1, ctx, extra=v); w = {}; read = None
    if not err:
        with Peak() as p:
            try:
                head = "".join(notes(min(10000, ctx * .6)))
                for name, j in JOBS.items():
                    x = chat([{"role": "user", "content": head + "\n\n" + j}], max_tokens=min(700, ctx // 8))["timings"]
                    w[name] = round(x["predicted_per_second"], 1); read = read or round(x["prompt_per_second"])   # later jobs reuse the notes
            except Exception as e: err = failure(e)
    if err: save(m, "tune", s, error=err)
    else: save(m, "tune", s, write_tps=round(statistics.mean(w.values()), 1), **w, read_tps=read, gpu_mib=p.gpu, ram_mib=p.ram, **p.note())
    stop()

def test_tune(m):
    for v in CFG["tune"]["variants"]:
        if todo(m, "tune", " ".join(v) or "(baseline)"): tune_one(m, v)

# ---------- report ----------
def shards(path):
    p = os.path.expanduser(path); return sorted(glob.glob(re.sub(r"-\d{5}-of-", "-?????-of-", glob.escape(p)))) or [p]

def table(head, rows):
    cell = lambda x: "-" if x is None else str(x).replace("|", "/")
    return ["| " + " | ".join(head) + " |", "|" + " --- |" * len(head)] + ["| " + " | ".join(map(cell, r)) + " |" for r in rows] + [""]

def report():
    R = results(); g = lambda m, t: {k[2]: v for k, v in R.items() if k[0] == m and k[1] == t}
    ms = [m for m in CFG["models"] if any(k[0] == m for k in R)]; L = ["# Local model test results", ""]
    if not ms: sys.exit("No results yet.")
    L += [f"Machine: {platform.platform()}, {os.cpu_count()} CPU threads. Speeds are in tokens per second, memory in MiB.", "", "## Summary", ""]; rows = []
    for m in ms:
        good = [r for r in g(m, "long").values() if not r.get("error") and r["codes"] == 3 and "can't be trusted" not in r.get("note", "")]; b = max(good, key=lambda r: r["setup"], default={})
        a = next(iter(reversed(list(g(m, "agent").values()))), {}); q = [r for r in g(m, "quality").values() if r.get("score")]
        sc = [s for r in q for s in r["score"].values()]; f = [x for x in shards(CFG["models"][m]["path"]) if os.path.exists(x)]
        rows.append([m, f"{sum(map(os.path.getsize, f)) / 1e9:.1f} GB" if f else None, b.get("setup"), b.get("write_tps"), b.get("read_tps"), b.get("gpu_mib"), b.get("ram_mib"),
                     "failed" if a.get("error") else f"{a['right']} of {a['files']} in {a['read_s']} s" if a else None,
                     f"{sum(x[0] for x in sc)}/{sum(x[1] for x in sc)}" + ("" if len(q) == 2 else " (incomplete)") if sc else None])
    L += table(["Model", "Download", "Longest chat that passed", "Writing", "Reading", "GPU memory", "RAM", "Agent job", "Quality"], rows)
    L += ["A chat length passes when the model finds all three hidden codes. Setups that seem to spill out of GPU memory are left out. Writing, reading and memory are at that length.", "", "## One long chat", ""]
    L += table(["Model", "Context", "Wait (s)", "Reading", "Writing", "Codes", "GPU memory", "Problem"],
               [[m, r["setup"], r.get("wait_s"), r.get("read_tps"), r.get("write_tps"), r.get("codes"), r.get("gpu_mib"), r.get("error") or r.get("note")] for m in ms for r in g(m, "long").values()])
    L += ["## Agent jobs", ""] + table(["Model", "Bug fixed", "Files right", "Time (s)", "Largest chat", "Ended", "Problem"],
               [[m, r.get("bug_fixed"), r.get("right"), r.get("read_s"), r.get("peak_tokens"), r.get("ended"), r.get("error") or r.get("note")] for m in ms for r in g(m, "agent").values()])
    L += ["## Quality", ""]; rows = []
    for m in ms:
        s = {}
        for r in g(m, "quality").values(): s.update(r.get("score") or {})
        if s: rows.append([m] + [f"{s[c][0]}/{s[c][1]}" if c in s else "not run" for c in ("code", "tools", "reason", "instruct", "long")]
                          + [sum(r.get("cut_off", 0) for r in g(m, "quality").values())])
    L += table(["Model", "Coding", "Tools", "Reasoning", "Instructions", "Long document", "Answers cut off"], rows)
    L += ["## Several chats at once", ""] + table(["Model", "Lanes x context", "Short: all", "Short: each", "Full: all", "Full: each", "Full: longest wait (s)", "GPU memory", "Problem"],
               [[m, r["setup"], *(r.get(a, {}).get(b) for a, b in (("short", "all_tps"), ("short", "each_tps"), ("full", "all_tps"), ("full", "each_tps"), ("full", "longest_wait_s"))),
                 r.get("gpu_mib"), r.get("error") or r.get("note")] for m in ms for r in g(m, "lanes").values()])
    L += ["## Tuning", ""] + table(["Model", "Settings added", "Writing, average", *(j.capitalize() for j in JOBS), "Reading", "GPU memory", "RAM", "Problem"],
               [[m, r["setup"], r.get("write_tps"), *(r.get(j) for j in JOBS), r.get("read_tps"), r.get("gpu_mib"), r.get("ram_mib"), r.get("error") or r.get("note")] for m in ms for r in g(m, "tune").values()])
    p = os.path.join(OUT, "REPORT.md")
    with open(p, "w", encoding="utf-8") as f: f.write("\n".join(L))
    print("Wrote", p)

def check():
    bad = 0
    def say(ok, text):
        nonlocal bad; bad += not ok; print("ok     " if ok else "PROBLEM", text)
    s = server(); say(os.path.isfile(s[0]) or bool(shutil.which(s[0])), f"server: {' '.join(s)}")
    for m, c in CFG["models"].items():
        f = shards(c["path"]); n = re.search(r"-of-(\d{5})\.", f[0]); want = int(n[1]) if n else 1
        say(len(f) == want and all(map(os.path.isfile, f)), f"model {m}: {sum(map(os.path.isfile, f))} of {want} file(s)")
    g = gpu_mib(); print("ok     " if g is not None else "note   ", f"GPU memory in use: {g} MiB" if g is not None else "GPU memory can't be read here; watch it with your system's own tool")
    if os.name == "nt":
        if g is None: g = win_memory(os.getpid()).get("card"); print("note    Windows reports", g, "MiB of dedicated GPU memory in use")
        if shutil.which("nvidia-smi"): print("note    in NVIDIA Control Panel, set 'CUDA - Sysmem Fallback Policy' to 'Prefer No Sysmem Fallback' (see README)")
    if sandbox.tool():
        f = quality.selftest(); say(not f, f"sandbox for coding tasks: {sandbox.tool()}" + (f", reference solutions failing: {f}" if f else ""))
    elif os.environ.get("LLMBENCH_SANDBOX") == "none": print("note    the 10 coding tasks are skipped for this whole run, to match the models tested without them")
    else: print("note    no working sandbox (bwrap, docker or podman): the 10 coding tasks will be skipped. start.py --unsafe-local-code runs them with no sandbox (not recommended)")
    if CFG["quality"]["context_per_lane"] < 16384: print("note    quality.context_per_lane is under 16384, so long answers will be cut off and marked wrong")
    say(not healthy(), f"port {CFG['port']} is free"); return bad

if __name__ == "__main__":
    TESTS = dict(long=test_long, lanes=test_lanes, agent=test_agent, quality=test_quality, tune=test_tune)
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("command", choices=["check", "all", *TESTS, "report"]); ap.add_argument("--config", default=os.path.join(HERE, "config.json"))
    ap.add_argument("--models"); ap.add_argument("--redo", action="store_true"); ARGS = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")   # some Windows consoles can't print every character
    if not os.path.exists(ARGS.config): sys.exit(f"{ARGS.config} not found. Copy config.example.json to config.json and edit it.")
    with open(ARGS.config, encoding="utf-8") as f: CFG.update(json.load(f))
    for d in ("logs", "answers"): os.makedirs(os.path.join(OUT, d), exist_ok=True)
    chosen = ARGS.models.split(",") if ARGS.models else list(CFG["models"])
    for m in chosen:
        if m not in CFG["models"]: sys.exit(f"Unknown model '{m}'. The config has: {', '.join(CFG['models'])}")
    if ARGS.command in ("check", "all", "quality"):   # before any server starts
        try: sandbox.tool()
        except RuntimeError as e: sys.exit(f"Stopped: {e}.")
    if ARGS.command == "check": sys.exit(1 if check() else 0)
    if ARGS.command == "tune" and not ARGS.models: sys.exit("Name the model to tune: --models NAME")
    if ARGS.command != "report":
        for t in (["long", "lanes", "agent", "quality"] if ARGS.command == "all" else [ARGS.command]):
            for m in chosen: TESTS[t](m)
    report()
