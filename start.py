#!/usr/bin/env python3
"""Finds out what this computer can run, downloads several models that should suit it, tests them and tunes the best one.
Python 3.10+, no packages needed. It shows its plan and asks before downloading anything.

  python3 start.py            do everything
  python3 start.py --plan     only show the hardware and the plan
  python3 start.py --report   write bench/results/FULL-REPORT.md again from the results so far

If it is interrupted, run the same command again: it carries on where it stopped. Use --new to choose models again.
"""
import argparse, ctypes, glob, hashlib, json, math, os, platform, re, shutil, socket, subprocess, sys, tarfile, time, urllib.error, urllib.request, zipfile

ROOT = os.path.dirname(os.path.abspath(__file__)); BENCH = os.path.join(ROOT, "bench"); sys.path.insert(0, BENCH)
import bench, sandbox, tasks_tools, tuning

MIB = 2**20
HF = "https://huggingface.co"; RELEASES = "https://api.github.com/repos/ggml-org/llama.cpp/releases"
MIN_BUILD = 13171                               # older llama.cpp builds write about half as fast in long Qwen4 chats on NVIDIA cards
CONTEXTS = [131072, 65536, 32768, 16384, 8192]
OVERHEAD = 550                                  # MiB a GPU backend uses for itself. Measured with CUDA on an RTX 3060: 450 to 775
NEAR_MISS = 800                                 # MiB over the limit that is still worth trying: the 300 kept free, 400 that need() overestimated for Qwen4 on an RTX 3060, and 100 because the memory the desktop uses varies
MEMORY_ERROR = r"out of memory|unable to allocate|failed to allocate|alloc|doesn't fit|server crashed|not ready in time"

# ---------- hardware ----------
def run(*cmd, timeout=60):
    """Output of a command, or "" if it can't be run."""
    try: return subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired): return ""

def read(path):
    try:
        with open(path) as f: return f.read().strip()
    except OSError: return ""

def memory():
    """Total and available RAM in MiB."""
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "free", "a", "b", "c", "d", "e")]
        s = Status(); s.length = ctypes.sizeof(s); ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)); return s.total // MIB, s.free // MIB
    if sys.platform == "darwin":
        total = int(run("sysctl", "-n", "hw.memsize") or 0) // MIB; return total, max(0, total - max(4096, total // 5))   # macOS keeps memory full on purpose
    m = {k: int(v) // 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB", read("/proc/meminfo"), re.M)}
    return m.get("MemTotal", 0), m.get("MemAvailable", 0)

def parse_nvidia(text, banner, ram=0, ram_free=0):
    """Cards from nvidia-smi's CSV output (name, total, free, compute capability) and its normal output. Total minus used would be too high: the card keeps some for itself."""
    v = re.search(r"CUDA(?: \w+)? Version:\s*(\d+)\.(\d+)", banner); out = []
    for line in text.splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) < 4: continue
        if not p[1].isdigit():   # chips such as DGX Spark and Jetson report no memory of their own, because they share the computer's
            if "N/A" not in p[1] and "Not Supported" not in p[1]: continue
            out.append(dict(vendor="nvidia", name=p[0], total=ram, free=ram_free, shared=True, unified=True, cuda=(int(v[1]), int(v[2])) if v else None, old=False)); continue
        out.append(dict(vendor="nvidia", name=p[0], total=int(p[1]), free=int(p[2]) if p[2].isdigit() else int(p[1]), shared=False,
                        cuda=(int(v[1]), int(v[2])) if v else None, old=p[3].replace(".", "", 1).isdigit() and float(p[3]) < 7.5))
    return out

def linux_gpus(root="/sys/class/drm", cpu=None, ram_free=0):
    out = []; big_apu = "ryzen ai max" in (read("/proc/cpuinfo") if cpu is None else cpu).lower()   # fast graphics that use normal RAM
    for d in sorted(glob.glob(root + "/card[0-9]*/device")):
        if "-" in os.path.basename(os.path.dirname(d)): continue   # a monitor socket, not a card
        vendor = {"0x1002": "amd", "0x8086": "intel", "0x10de": "nvidia"}.get(read(d + "/vendor"))
        if not vendor: continue
        slot = os.path.basename(os.path.realpath(d)); name = re.sub(r"^.*?: ", "", run("lspci", "-s", slot).strip()) or f"{vendor} graphics"
        total = int(read(d + "/mem_info_vram_total") or 0) // MIB; used = int(read(d + "/mem_info_vram_used") or 0) // MIB
        if vendor == "intel":   # no memory counter, but the card's largest address window normally covers all of its memory
            sizes = [int(e, 16) - int(s, 16) + 1 for s, e, *_ in (l.split() for l in read(d + "/resource").splitlines()) if int(e, 16)]
            total = max(sizes, default=0) // MIB if not slot.startswith("0000:00:") else 0
        g = dict(vendor=vendor, name=name, total=total, free=total - used, shared=total < 3000)
        if vendor == "amd" and g["shared"] and big_apu:
            pool = int(read(d + "/mem_info_gtt_total") or 0) // MIB; g.update(total=pool, free=min(pool, ram_free), unified=True)
        out.append(g)
    return out

def windows_gpus():
    """Reads the display drivers' registry entries, because the usual Windows query stops at 4 GB."""
    ps = r"""Get-ItemProperty 'HKLM:\SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}\0*' -ErrorAction SilentlyContinue |
      ForEach-Object { "$($_.DriverDesc)|$($_.'HardwareInformation.qwMemorySize')" }"""
    out = []
    for line in run("powershell", "-NoProfile", "-NonInteractive", "-Command", ps).splitlines():
        name, _, size = line.strip().partition("|"); total = int(size) // MIB if size.isdigit() else 0
        vendor = next((v for k, v in (("nvidia", "nvidia"), ("amd", "amd"), ("radeon", "amd"), ("intel", "intel")) if k in name.lower()), None)
        if vendor: out.append(dict(vendor=vendor, name=name, total=total, free=total - min(1024, total // 8), shared=total < 3000))
    return out

def detect():
    """What this computer has. Sizes are in MiB."""
    total, free = memory(); arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine().lower(), platform.machine())
    hw = dict(os={"win32": "win", "darwin": "macos"}.get(sys.platform, "linux"), arch=arch, threads=os.cpu_count() or 1, ram=total, ram_free=free, gpus=[], notes=[])
    if hw["os"] == "macos":
        if arch == "arm64":
            limit = int(run("sysctl", "-n", "iogpu.wired_limit_mb") or 0) or int(total * (.67 if total <= 36864 else .75))   # macOS's own cap on the GPU's share
            hw["gpus"] = [dict(vendor="apple", name=run("sysctl", "-n", "machdep.cpu.brand_string").strip(), total=total, free=min(limit, free), shared=True, unified=True)]
        return hw
    if shutil.which("nvidia-smi"):
        hw["gpus"] = parse_nvidia(run("nvidia-smi", "--query-gpu=name,memory.total,memory.free,compute_cap", "--format=csv,noheader,nounits"), run("nvidia-smi"), total, free)
    others = windows_gpus() if hw["os"] == "win" else linux_gpus(ram_free=free)
    if any(g["vendor"] == "nvidia" for g in others) and not hw["gpus"]:
        hw["notes"].append("There is an NVIDIA card, but its driver isn't working (nvidia-smi gave no answer). Install the driver to use it.")
    hw["gpus"] += [g for g in others if g["vendor"] != "nvidia"]; return hw

def busy_cards(hw):
    """Graphics cards whose memory is mostly taken by other programs. Choosing models around that would give a poor plan."""
    return [g for g in hw["gpus"] if not g["shared"] and g["total"] >= 3000 and g["free"] < g["total"] * .6]

def gpu_programs():
    """Programs using NVIDIA memory, largest first, such as "llama-server (11554 MiB)"."""
    rows = [[x.strip() for x in l.rsplit(",", 1)] for l in run("nvidia-smi", "--query-compute-apps=process_name,used_gpu_memory", "--format=csv,noheader,nounits").splitlines() if "," in l] if shutil.which("nvidia-smi") else []
    name = lambda n: re.split(r"\s+--?\w", n)[0].replace("\\", "/").split("/")[-1]   # browsers and Electron apps report their whole command line
    return [name(n) + f" ({m} MiB)" for n, m in sorted((r for r in rows if r[1].isdigit()), key=lambda r: -int(r[1]))]

def choose_device(hw, gpu_gb=None):
    """Adds what the models will run on: vendor, usable GPU memory ("gpu", 0 for CPU only) and usable RAM ("cpu")."""
    reserve = {"win": 800}.get(hw["os"], 300); hw["cpu"] = max(0, hw["ram_free"] - max(300, hw["ram"] // 20)); hw["vendor"] = None; hw["gpu"] = 0
    by = {}
    for g in hw["gpus"]:
        if g.get("unified") or not g["shared"]: by.setdefault(g["vendor"], []).append(g)
    if gpu_gb is not None:
        named = [g["vendor"] for g in hw["gpus"]]; hw["vendor"] = (next(iter(by), None) or next(iter(named), "other")) if gpu_gb > 0 else None; hw["gpu"] = int(gpu_gb * 1024)
    elif by:
        usable = {v: sum(max(0, g["free"] - reserve) for g in gs) for v, gs in by.items()}; v = max(usable, key=usable.get)
        if usable[v] >= 1500: hw["vendor"], hw["gpu"] = v, usable[v]
    if any(g.get("unified") for g in by.get(hw["vendor"], [])): hw["cpu"] = 0   # the same memory, so nothing extra to move layers to
    return hw

# ---------- choosing models ----------
def catalog():
    with open(os.path.join(BENCH, "models.json"), encoding="utf-8") as f: return json.load(f)["models"]

def fetch(url):
    q = urllib.request.Request(url, headers={"Accept": "application/json"})
    for wait in (2, 5, None):
        try:
            with urllib.request.urlopen(q, timeout=60) as r: return json.load(r)
        except (OSError, ValueError) as e:
            if wait is None or getattr(e, "code", 0) in (401, 403, 404): raise
            time.sleep(wait)

def model_files(m):
    """{quant: [(path, size, sha256), ...]} for the quants in the catalog that really exist."""
    tree = fetch(f"{HF}/api/models/{m['repo']}/tree/main?recursive=true"); out = {}
    for q in m["quants"]:
        fs = sorted((f["path"], f["size"], f["lfs"]["oid"]) for f in tree if f.get("lfs") and re.search(rf"-{re.escape(q)}(-\d{{5}}-of-\d{{5}})?\.gguf$", f["path"])
                    and not re.match(r"(mtp|mmproj|dflash|dspark|imatrix)", os.path.basename(f["path"]), re.I))
        n = re.search(r"-of-(\d{5})\.gguf$", fs[0][0]) if fs else None
        if fs and len(fs) == (int(n[1]) if n else 1): out[q] = fs
    return out

def need(m, files, ctx, moved=0, gpu=True):
    """(GPU MiB, RAM MiB) with the experts of `moved` layers kept in RAM. Without a GPU, the first number is RAM."""
    weights = sum(s for _, s, _ in (files[:-1] if m.get("table_shard") else files)) / MIB
    experts = weights * m.get("expert_share", 0) * moved / m.get("moe_layers", 1)
    return round(weights * (1 - m["off_gpu"] * gpu) - experts + m["fixed_mib"] + m["mib_per_1k"] * ctx / 1024 + OVERHEAD * gpu), round(experts)

def movable(m):
    """How many layers' experts can be moved to RAM to save GPU memory."""
    return 0 if m.get("keep_on_gpu") else m.get("moe_layers", 0)

def options(m, files, hw, ctx):
    """Ways to run one model here, best first, as (quant, layers moved to RAM)."""
    if ctx > m["max_context"]: return []
    if not hw["gpu"]:   # heavier versions and big dense models are too slow without a GPU
        qs = [q for q in files if not re.search(r"Q[568]_", q)] or list(files)
        return [(q, 0) for q in qs if need(m, files[q], ctx, gpu=False)[0] <= hw["cpu"] and (m.get("moe_layers") or need(m, files[q], 0, gpu=False)[0] < 8000)]
    light, heavy = [], []
    for q in files:
        for n in range(movable(m) + 1):
            g, r = need(m, files[q], ctx, n)
            if g <= hw["gpu"]:
                if r <= max(0, hw["cpu"] - 2048): (light if n <= movable(m) / 4 else heavy).append((q, n))
                break
    return light + sorted(heavy, key=lambda o: o[1])   # moving a few layers costs little speed, moving many costs more

def entry(m, files, q, n, ctx, gpu):
    g, r = need(m, files[q], ctx, n, bool(gpu))
    return dict(model=m, quant=q, files=files[q], moved=n, gpu=g, ram=r, size=sum(s for _, s, _ in files[q]), name=f"{m['name']}-{q.lower()}")

def download_size(plan, have=None):
    """Bytes to download. Files that several versions share are counted once. have: {checksum: bytes already here}."""
    return sum({sha: max(0, s - (have or {}).get(sha, 0)) for e in plan for _, s, sha in e["files"]}.values())

def second_version(m, files, o, hw, ctx):
    """Another compression level of the model whose best options are `o`, as (quant, layers moved to RAM), or None."""
    q0, n0 = o[0]
    if not n0: return next((x for x in o if x[0] != q0), None)
    # The first one keeps layers in RAM, so compare it with the least compressed one that may run without that. If it doesn't fit after all, next_step() moves layers.
    return next(((q, 0) for q in files if q != q0 and need(m, files[q], ctx)[0] <= hw["gpu"] + NEAR_MISS), None)

def choose_models(models, hw, count, disk, have=None):
    """Returns (context, plan, reserves). models: [(catalog entry, {quant: files})]; disk: bytes that may be used; have: see download_size."""
    ladder = CONTEXTS if hw["gpu"] else [c for c in CONTEXTS if c <= (32768 if hw["threads"] >= 16 else 16384)]; best = None
    for ctx in ladder:   # the longest context that gives a real choice
        opts = [(m, f, o) for m, f in models if (o := options(m, f, hw, ctx))]
        if best is None or len(opts) > len(best[1]): best = (ctx, opts)
        if len(opts) >= min(3, count): best = (ctx, opts); break
    ctx, opts = best; plan = []; families = set(); left = []
    opts.sort(key=lambda x: need(x[0], x[1][x[2][0][0]], ctx, x[2][0][1])[1] > 8192)   # models that keep a lot in RAM are slow, so they come last
    for m, f, o in opts:
        e = entry(m, f, *o[0], ctx, hw["gpu"])
        if m["family"] in families or len(plan) >= count: left.append(e)
        elif download_size(plan + [e], have) <= disk: plan.append(e); families.add(m["family"])
    if plan and count >= 4:   # a second compression level of the most promising model
        m, f, o = next(x for x in opts if x[0] is plan[0]["model"]); other = second_version(m, f, o, hw, ctx)
        if other:
            e = entry(m, f, *other, ctx, hw["gpu"]); keep = plan[:count - 1]
            if download_size(keep + [e], have) <= disk: left = plan[count - 1:] + left; plan = [keep[0], e, *keep[1:]]
    for e in list(left):
        if len(plan) < count and download_size(plan + [e], have) <= disk: plan.append(e); left.remove(e)
    return ctx, plan, left

def disk_note(plan, ideal, disk, have=None):
    """Says which models of the `ideal` plan are missing from `plan` because the disk is too full, or None."""
    out = [e["name"] for e in ideal if e["name"] not in {x["name"] for x in plan}]
    if not out: return None
    instead = [e["name"] for e in plan if e["name"] not in {x["name"] for x in ideal}]; more = max(1, math.ceil((download_size(ideal, have) - disk) / 1e9))
    return f"Left out because the disk is too full: {', '.join(out)}." + (f" Chosen instead: {', '.join(instead)}." if instead else "") + f" To test what was left out, free about {more} GB more or use --folder with a folder on another drive."

# ---------- downloads ----------
def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while b := f.read(8 * MIB): h.update(b)
    return h.hexdigest()

def download(url, path, size, sha, same=()):
    """Downloads to `path`, continuing a partial file, and checks the size and checksum. same: local files that may have identical contents."""
    if os.path.exists(path) and os.path.getsize(path) == size: return   # only complete, checked files get this name
    os.makedirs(os.path.dirname(path), exist_ok=True)
    for s in same:
        if s != path and os.path.exists(s) and os.path.getsize(s) == size:
            try: os.link(s, path)
            except OSError: shutil.copyfile(s, path)
            return
    part = path + ".part"; name = os.path.basename(path); shown = 0; failed = 0
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have > size: os.remove(part); have = 0
        if have == size: break
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": f"bytes={have}-"} if have else {}), timeout=60) as r:
                with open(part, "ab" if have and r.status == 206 else "wb") as f:
                    have = f.tell()
                    while b := r.read(MIB):
                        f.write(b); have += len(b); failed = 0
                        if time.time() - shown > (1 if sys.stdout.isatty() else 60):
                            shown = time.time(); print(f"   {name}: {have / 1e9:.1f} of {size / 1e9:.1f} GB", end="\r" if sys.stdout.isatty() else "\n", flush=True)
            if have < size: raise OSError("the connection closed early")
        except OSError as e:
            failed += 1
            if failed > 5 or getattr(e, "code", 0) in (401, 403, 404): raise RuntimeError(f"could not download {name}: {e}") from None
            time.sleep(5 * failed)
    print(f"   {name}: checking{' ' * 30}", flush=True)
    if sha256(part) != sha: os.remove(part); raise RuntimeError(f"{name} doesn't match its published checksum, so it was deleted")
    os.replace(part, path)

def unpack(archive, folder):
    """Unpacks into `folder`, refusing anything that would land outside it."""
    top = os.path.realpath(folder); inside = lambda p: os.path.commonpath([top, os.path.realpath(p)]) == top
    if archive.endswith(".zip"):
        with zipfile.ZipFile(archive) as z:
            if not all(inside(os.path.join(top, n)) for n in z.namelist()): raise RuntimeError("unsafe path in " + archive)
            z.extractall(top)
        return
    with tarfile.open(archive) as t:
        for x in t.getmembers():
            p = os.path.join(top, x.name); ok = x.isreg() or x.isdir() or x.issym() or x.islnk()
            if x.issym(): ok = not os.path.isabs(x.linkname) and inside(os.path.join(os.path.dirname(p), x.linkname))
            if x.islnk(): ok = inside(os.path.join(top, x.linkname))
            if not ok or not inside(p): raise RuntimeError("unsafe path in " + archive)
        t.extractall(top, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))

# ---------- llama.cpp ----------
def release():
    """The newest stable llama.cpp release that has programs attached, or MIN_BUILD if that is newer: (tag, {file name: asset})."""
    r = fetch(RELEASES + "/latest"); note = next((a for a in r["assets"] if a["name"] == "nightly-tag.txt"), None)
    if note:   # stable releases only name the build that holds their files
        with urllib.request.urlopen(note["browser_download_url"], timeout=60) as f: tag = f.read(100).decode().strip()
        if not re.fullmatch(r"b\d+", tag): raise RuntimeError(f"unexpected llama.cpp build name: {tag!r}")
        if int(tag[1:]) < MIN_BUILD: tag = f"b{MIN_BUILD}"
        r = fetch(f"{RELEASES}/tags/{tag}")
    return r["tag_name"], {a["name"]: a for a in r["assets"]}

def engine_choices(names, hw):
    """Builds to try, best first, as (backend, [file names])."""
    arch = hw["arch"]; out = []
    if hw["os"] == "macos": return [("Metal" if arch == "arm64" else "CPU", [n]) for n in names if re.fullmatch(rf"llama-b\d+-bin-macos-{arch}\.tar\.gz", n)]
    sysname, ext = ("win", r"\.zip") if hw["os"] == "win" else ("ubuntu", r"\.tar\.gz")
    find = lambda what: [n for n in names if re.fullmatch(rf"llama-b\d+-bin-{sysname}-{what}{arch}{ext}", n)]
    if hw["vendor"] == "nvidia":
        card = next((g for g in hw["gpus"] if g["vendor"] == "nvidia"), {}); have = card.get("cuda") or (12, 4); fits = []
        for n in find(r"cuda-[\d.]+-"):
            v = tuple(map(int, re.search(r"cuda-(\d+)\.(\d+)", n).groups()))
            if v[0] > have[0] or (card.get("old") and v[0] > 12): continue   # CUDA 13 dropped cards older than the GTX 16 series
            lib = [x for x in names if x.startswith("cudart-") and x.endswith(n[n.index(f"bin-{sysname}"):])]
            fits.append((v <= have, v, n, lib))
        out += [("CUDA", [n, *lib]) for *_, n, lib in sorted(fits, reverse=True)]
    if hw["vendor"] == "amd" and (hw["os"] == "win" or os.path.isdir("/opt/rocm")): out += [("ROCm", [n]) for n in find(r"rocm-[\d.]+-")]
    if hw["vendor"]: out += [("Vulkan", [n]) for n in find("vulkan-")]
    return out + ([("CPU", [n]) for n in find("cpu-" if sysname == "win" else "")] if not hw["vendor"] else [])

def install_engine(tag, assets, files, folder):
    """Downloads and unpacks one build. Returns (server path, library path)."""
    here = os.path.join(folder, "engines", re.sub(r"\.(zip|tar\.gz)$", "", files[0])); done = os.path.join(here, "installed")
    if not os.path.exists(done):
        shutil.rmtree(here, ignore_errors=True); os.makedirs(here)
        for n in files:
            a = assets[n]; kind, _, sha = (a.get("digest") or "").partition(":")
            if kind != "sha256": raise RuntimeError(f"{n} has no published checksum")
            p = os.path.join(folder, "downloads", tag, n); download(a["browser_download_url"], p, a["size"], sha); unpack(p, here); os.remove(p)
        open(done, "w").close()
    exe = "llama-server.exe" if os.name == "nt" else "llama-server"
    server = next(iter(glob.glob(os.path.join(glob.escape(here), "**", exe), recursive=True)), None)
    if not server: raise RuntimeError(f"no {exe} in {files[0]}")
    libs = {os.path.dirname(p) for e in ("*.dll", "*.so*", "*.dylib") for p in glob.glob(os.path.join(glob.escape(here), "**", e), recursive=True)}
    return server, os.pathsep.join(sorted(libs))

def engine_problem(server, libs, gpu):
    """Why this build can't be used here, or None."""
    k = {"darwin": "DYLD_LIBRARY_PATH", "win32": "PATH"}.get(sys.platform, "LD_LIBRARY_PATH")
    env = dict(os.environ, **{k: os.pathsep.join(filter(None, [libs, os.environ.get(k)]))})
    try: p = subprocess.run([server, "--list-devices"], capture_output=True, text=True, errors="replace", env=env, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as e: return str(e)[:200]
    if p.returncode: return ((p.stderr or p.stdout).strip().splitlines() or ["it doesn't start"])[-1][:200]
    devices = p.stdout.partition("Available devices:")[2].strip()
    if gpu and (not devices or "(none)" in devices): return "it doesn't see the graphics card"
    for l in devices.splitlines() if gpu else []: print("   found", l.strip())
    return None

def old_build(server):
    """The build number of a llama-server that is older than MIN_BUILD, else None."""
    try: p = subprocess.run([server, "--version"], capture_output=True, text=True, errors="replace", timeout=60)
    except (OSError, subprocess.TimeoutExpired): return None
    n = re.search(r"\bbuild:? (\d+)|^version: (\d+) \(", p.stdout + p.stderr, re.M); n = int(n[1] or n[2]) if n else None
    return n if n and 1000 < n < MIN_BUILD else None   # builds from source can report 0 or 1

def get_engine(hw, folder, skip=0):
    """Installs the first build that works. Returns (server, library path, position in the list), or None."""
    tag, assets = release(); choices = engine_choices(assets, hw)
    for i, (backend, files) in list(enumerate(choices))[skip:]:
        print(f"== llama.cpp {tag}, {backend}", flush=True)
        try: server, libs = install_engine(tag, assets, files, folder); bad = engine_problem(server, libs, bool(hw["gpu"]))
        except (RuntimeError, OSError) as e: bad = str(e)
        if not bad: return server, libs, i
        print("   can't use this build:", bad)
    return None

# ---------- test settings ----------
def settings(hw, ctx, server, libs):
    """The config for bench.py, scaled to this computer. Every model gets the same one."""
    with open(os.path.join(BENCH, "config.example.json"), encoding="utf-8") as f: c = json.load(f)
    with socket.socket() as s:
        try: s.bind(("127.0.0.1", c["port"]))
        except OSError:
            with socket.socket() as t: t.bind(("127.0.0.1", 0)); c["port"] = t.getsockname()[1]
    c.update(made_by="start.py", target_context=ctx, server=server, library_path=libs, models={})
    if not hw["gpu"]: c["common_args"][c["common_args"].index("-ngl") + 1] = "0"
    c["contexts"] = [x for x in c["contexts"] if x <= ctx] if ctx >= 65536 else [ctx // 2, ctx]
    lanes = [l for l in c["lanes"] if l[0] * l[1] <= ctx] if hw["gpu"] else []; c["lanes"] = lanes or [[4, ctx // 4, 256]]
    job = int(ctx * .687); c["agent"].update(context=ctx, job_tokens=job if ctx < 131072 else 90000, files=min(12, max(3, ctx // 10000)))
    if ctx < 131072:
        n = max(1, min(4, ctx * 3 // 4 // 24576))
        c["quality"] = dict(lanes=n, context_per_lane=min(ctx, 24576), long_context=ctx, long_document_tokens=max(4000, int(ctx * .42)))
    v = c["tune"]["variants"] if hw["gpu"] else [[], *(["-t", str(t)] for t in sorted({max(1, hw["threads"] // 2), hw["threads"]}))]
    c["tune"] = dict(context=ctx, variants=v); used = bench.gpu_mib() if hw["gpu"] else None
    c["gpu_limit_mib"] = used + hw["gpu"] if used is not None else None; return c   # for tuning: what other programs use now, plus what models may use

def write_config(c, path):
    with open(path + ".new", "w", encoding="utf-8") as f: json.dump(c, f, indent=2)
    os.replace(path + ".new", path)

# ---------- trying models ----------
def try_model(name, ctx, gpu=True):
    """Loads the model at full context, then checks reading, writing and a tool call. Returns (problem, measurements)."""
    err = bench.start(name, "try", 1, ctx); r = {}
    if err: return err, r
    print("   loaded; now reading a test message" + ("" if gpu else " (this can take a few minutes without a graphics card)"), flush=True)
    try:
        with bench.Peak() as p:
            text = "".join(bench.notes(min(3000 if gpu else 400, ctx // 4)))   # a long first message finds setups that load but crash when used
            t = bench.chat([{"role": "user", "content": text + "\nIgnore the notes. Explain in a few sentences how a bicycle stays upright."}], max_tokens=200)
            r.update(read=t["timings"]["prompt_per_second"], write=t["timings"]["predicted_per_second"])
            m = bench.chat([{"role": "user", "content": "Set a timer for an hour and 25 minutes."}], tools=[t for t in tasks_tools.TOOLS if t["function"]["name"] in ("set_timer", "get_weather")], max_tokens=1500)
            r["tools"] = any(c["function"]["name"] == "set_timer" for c in m["choices"][0]["message"].get("tool_calls") or [])
        r["gpu_mib"] = p.gpu; note = p.note().get("note", "")
        return ("doesn't fit: " + note if "can't be trusted" in note else None), r
    except Exception as e: return bench.failure(e), r
    finally: bench.stop()

def next_step(e, files, hw, ctx):
    """What to try after a memory problem: a few more layers in RAM, else a smaller version."""
    m = e["model"]; n = e["moved"] + max(2, movable(m) // 8)
    if hw["gpu"] and hw["cpu"] and n <= movable(m) and e["retries"] < 2 and need(m, e["files"], ctx, n)[1] <= hw["cpu"] - 2048:
        return dict(entry(m, files, e["quant"], n, ctx, hw["gpu"]), retries=e["retries"] + 1, smaller=e["smaller"])
    qs = list(files); smaller = qs[qs.index(e["quant"]) + 1:]
    if not smaller or e["smaller"] >= 2: return None
    q = smaller[0]; moved = next((n for q2, n in options(m, files, hw, ctx) if q2 == q), e["moved"])
    return dict(entry(m, files, q, moved, ctx, hw["gpu"]), retries=0, smaller=e["smaller"] + 1)

def hours(c, r):
    """A very rough time for all tests of one model."""
    a, q = c["agent"], c["quality"]; lanes = sum(n * each for n, each, _ in c["lanes"])
    reads = sum(c["contexts"]) + lanes + a["job_tokens"] + q["long_document_tokens"]; writes = 54 * 1500 + 5000 + sum(n * 384 for n, *_ in c["lanes"])
    return (reads / max(r["read"], .1) + writes / max(r["write"], .1)) / 3600

def room_to_move(e, hw):
    """What tuning needs to know about a mixture-of-experts model: how many layers' experts fit in RAM, and the size of one layer's."""
    m = e["model"]; fits = [n for n in range(movable(m) + 1) if hw["gpu"] and hw["cpu"] and need(m, e["files"], 0, n)[1] <= hw["cpu"] - 2048]
    return dict(movable_layers=max(fits), layer_mib=need(m, e["files"], 0, 1)[1]) if fits and max(fits) else {}

def where(e, p, folder): return os.path.join(folder, "models", e["model"]["repo"].replace("/", "--"), *p.split("/"))

def get_model(e, folder):
    for p, size, sha in e["files"]:
        same = glob.glob(os.path.join(glob.escape(os.path.dirname(os.path.dirname(where(e, p, folder)))), "**", "*.gguf"), recursive=True) if e["model"].get("table_shard") else []
        same = [s for s in same if os.path.getsize(s) == size and SHAS.get(s) == sha]
        download(f"{HF}/{e['model']['repo']}/resolve/main/{p}", where(e, p, folder), size, sha, same); SHAS[where(e, p, folder)] = sha
    return where(e, e["files"][0][0], folder)
SHAS = {}

def try_all(plan, reserves, files, hw, ctx, c, folder, config, engine):
    """Downloads and tries models until enough of them work. Returns {name: measurements}."""
    want = len(plan); queue = [dict(e, retries=0, smaller=0) for e in plan + reserves]; good, slow, seen, failed = {}, {}, set(), {}; floor = 3 if hw["gpu"] else 1.5
    while queue and len(good) < want:
        e = queue.pop(0); name = e["name"]
        if (name, e["moved"]) in seen or name in good: continue
        seen.add((name, e["moved"])); moved = f", {e['moved']} layers' experts in RAM" if e["moved"] else ""
        print(f"== Trying {name}{moved}", flush=True)
        have = dict(on_disk([e], folder), **{s: os.path.getsize(p) for p, s in SHAS.items() if os.path.exists(p)})
        if download_size([e], have) > shutil.disk_usage(folder).free - 2e9:
            print("   skipped: not enough disk space"); continue
        try: path = get_model(e, folder)
        except RuntimeError as x: print("   skipped:", x); continue
        bench.CFG["models"][name] = dict(path=path, args=[*e["model"].get("args", []), *(["--n-cpu-moe", str(e["moved"])] if e["moved"] else [])], **room_to_move(e, hw))
        err, r = try_model(name, ctx, bool(hw["gpu"]))
        if err and not good and not slow and not re.search(MEMORY_ERROR, err, re.I) and engine[2] is not None and hw["gpu"]:
            other = get_engine(hw, folder, engine[2] + 1)   # the first model failed for another reason, so suspect the build
            if other:
                engine[:] = other; bench.CFG.update(server=other[0], library_path=other[1]); c.update(server=other[0], library_path=other[1]); err, r = try_model(name, ctx, bool(hw["gpu"]))
        setup = bench.CFG["models"].pop(name)
        if err:
            print("   didn't work:", err); failed[name] = err
            step = next_step(e, files[e["model"]["name"]], hw, ctx) if re.search(MEMORY_ERROR, err, re.I) else None
            if step: queue.insert(0, step)
            continue
        print(f"   works: reads {r['read']:.0f} and writes {r['write']:.1f} tokens per second" + ("" if r["tools"] else "; it didn't use a tool when asked"), flush=True)
        if r["write"] < floor: print("   set aside: too slow to be useful"); slow[name] = (setup, r); continue
        good[name] = (setup, r); failed.pop(name, None)
    if not good and slow: print("Every model is slow here, so the fastest one is used."); k = max(slow, key=lambda n: slow[n][1]["write"]); good[k] = slow[k]
    c["models"] = {k: s for k, (s, _) in good.items()}; c["tried"] = {k: r for k, (_, r) in good.items()}; c["failed"] = failed
    if good: write_config(c, config)
    return c["tried"]

def on_disk(entries, folder):
    """{checksum: bytes} for the files of these models that are already here, finished or not."""
    have = {}
    for e in entries:
        for f, _, sha in e["files"]:
            p = where(e, f, folder); p = p if os.path.exists(p) else p + ".part"
            if os.path.exists(p): have[sha] = max(have.get(sha, 0), os.path.getsize(p))
    return have

# ---------- the result ----------
def history():
    """Every saved result, oldest first: {(model, test, setup): [results]}. A test that was repeated has several."""
    d = {}; p = os.path.join(bench.OUT, "results.jsonl")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            for l in f: r = json.loads(l); d.setdefault((r["model"], r["test"], r["setup"]), []).append(r)
    return d

def summary(m):
    """One model's results. Tests that ran more than once are averaged."""
    H = history(); mean = lambda v: sum(v) / len(v) if v else 0
    longs = {s: rs[-1] for (a, t, s), rs in H.items() if a == m and t == "long"}; good = [r for r in longs.values() if r.get("codes") == 3 and "can't be trusted" not in r.get("note", "")]
    top = max(good, key=lambda r: r["setup"], default={}); agent = next((rs for (a, t, _), rs in reversed(list(H.items())) if a == m and t == "agent"), []); done = [r for r in agent if not r.get("error")]
    scores = {s: [r["score"] for r in H.get((m, "quality", s), []) if r.get("score")] for s in ("short", "long")}; total = lambda i: sum(mean([sum(v[i] for v in x.values()) for x in xs]) for xs in scores.values())
    return dict(name=m, context=top.get("setup", 0), right=mean([r["right"] for r in done]), fixed=mean([bool(r["bug_fixed"]) for r in done]), agent_s=mean([r["read_s"] for r in done]), quality=total(0), tasks=round(total(1)),
                write=top.get("write_tps", 0), read=top.get("read_tps", 0), seconds=tuning.seconds(top.get("read_tps"), top.get("write_tps")), passed={r["setup"] for r in good},
                runs=min(len(done), *map(len, scores.values())), quality_runs=min(map(len, scores.values())), error=next((r["error"] for r in [*longs.values(), *agent[-1:], *(H[m, "quality", s][-1] for s in scores if (m, "quality", s) in H)] if r.get("error")), None))

def untuned(c): return [m for m, s in c["models"].items() if not s.get("tuned_from") and not m.endswith("-abliterated")]   # abliterated versions are added by hand (PROMPT.md, step 7)

def recommend(c):
    """Best model first, using the order in PROMPT.md: codes found, agent job, quality, writing speed."""
    return sorted(map(summary, untuned(c)), key=lambda r: (r["context"], r["right"] + r["fixed"], r["quality"], r["write"]), reverse=True)

def close_to_best(rows):
    """Models whose lead or lag on the best one is within normal variation, fastest first."""
    w = rows[0]; return sorted((r for r in rows[1:] if r["context"] == w["context"] and abs(r["right"] - w["right"]) <= 1 and abs(r["quality"] - w["quality"]) <= 2), key=lambda r: r["seconds"])

SANDBOX = None                                  # where the coding tasks run for this whole run, or "none": set by choose_sandbox()

def run_bench(config, command, *models, redo=False):
    cmd = [sys.executable, os.path.join(BENCH, "bench.py"), command, "--config", config, *(["--models", ",".join(models)] if models else []), *(["--redo"] if redo else [])]
    if subprocess.run(cmd, env=dict(os.environ, LLMBENCH_SANDBOX=SANDBOX) if SANDBOX else None).returncode: sys.exit(f"bench.py {command} stopped. Fix the problem above, then run this again.")

def pick(c, config):
    """The model to tune. If two are close, both repeat the tests that vary, and the faster one wins if they are still close."""
    rows = recommend(c); close = close_to_best(rows) if rows[0]["context"] else []
    if not close: return rows[0]
    pair = (rows[0]["name"], close[0]["name"]); print(f"\n{pair[0]} and {pair[1]} are close, so their agent and quality tests are repeated.", flush=True)
    for m in pair:
        if summary(m)["runs"] < 2:
            for t in ("agent", "quality"): run_bench(config, t, m, redo=True)
    rows = recommend(c); w = rows[0]; fast = next(iter(close_to_best(rows)), None)
    return fast if fast and fast["seconds"] < w["seconds"] * .95 else w

def find_settings(c, name):
    """Measures speed settings for one model. Returns the ones worth using as [(options, measurements)], fastest first."""
    since = c["tuning"]["since"]; m = c["models"][name]; old = {s: rs[-1] for (a, t, s), rs in history().items() if a == name and t == "tune" and rs[-1]["time"] >= since}
    def measure(args):
        setup = " ".join(args) or "(baseline)"; r = old.get(setup)
        if not r: print(f"== {name}: tune {setup}", flush=True); bench.tune_one(name, args); r = bench.results()[name, "tune", setup]
        err = r.get("error") or (r["note"] if "can't be trusted" in r.get("note", "") else None)
        return dict(seconds=math.inf if err else tuning.seconds(r["read_tps"], *(r[j] for j in bench.JOBS)), gpu=r.get("gpu_mib"), error=err, memory=bool(err and re.search(MEMORY_ERROR, err, re.I)))
    a = m["args"]; gpu = c["common_args"][c["common_args"].index("-ngl") + 1] != "0"
    s = tuning.Search(measure, moved=int(a[a.index("--n-cpu-moe") + 1]) if "--n-cpu-moe" in a else 0, layers=m.get("movable_layers", 0), layer_mib=m.get("layer_mib", 0), mtp=tuning.has_mtp(bench.shards(m["path"])),
                      limit=c.get("gpu_limit_mib"), threads=[] if gpu else [int(v[1]) for v in c["tune"]["variants"] if v[:1] == ["-t"]], gpu=gpu, context=c["tune"]["context"])
    return s.run()

def check_settings(c, config, name, args):
    """Runs every test with the tuned settings. Returns (name of the tuned entry, why it can't be used or None)."""
    T = c["tuning"]; new = next((n for n, a in T["checked"].items() if a == args), None)
    if not new:   # a name with older results would skip its tests
        used = {m for m, *_ in history()}; new = next(n for n in (f"{name}-tuned{i or ''}" for i in (None, *range(2, 999))) if n not in used and n not in c["models"])
        T["checked"][new] = args; c["models"][new] = dict(c["models"][name], args=tuning.merge(c["models"][name]["args"], args), tuned_from=name); write_config(c, config); bench.CFG.update(c)
    print(f"\nTesting {name} with {' '.join(args)}", flush=True); base = summary(name)
    run_bench(config, "long", new); r = summary(new)   # the fullest chat first: it finds settings that only just fit
    if r["error"] or base["passed"] - r["passed"]: return new, r["error"] or "it missed codes in a long chat that the untuned model found"
    if slower(base, r): return new, "it isn't faster in a full chat"
    run_bench(config, "all", new); r = summary(new)
    if r["error"]: return new, r["error"]
    if r["quality"] < base["quality"] - 2:
        print("\nQuality is lower than before tuning, so both versions are tested again.", flush=True)
        for m in (name, new):
            if summary(m)["quality_runs"] < 2: run_bench(config, "quality", m, redo=True)
        base, r = summary(name), summary(new)
        if r["quality"] < base["quality"] - 2: return new, f"its quality is lower: {r['quality']:g} against {base['quality']:g}, averaged over {r['quality_runs']} runs"
    return new, None

def slower(base, tuned): return tuned["seconds"] >= base["seconds"]

def tune(c, config):
    """Picks the best model, finds faster settings for it and checks them with every test. What is finished is kept in the config, so it can be continued."""
    T = c.setdefault("tuning", dict(since=time.strftime("%Y-%m-%d %H:%M:%S"), checked={}))
    if not T.get("model"):
        w = pick(c, config)
        if not w["context"]: return
        T["model"] = w["name"]; write_config(c, config)
    if T.get("best"): return
    name = T["model"]; print(f"\nLooking for faster settings for {name}. Each one takes a minute or more, and some will run out of memory. That is expected.\n", flush=True)
    found = find_settings(c, name); limit = math.inf; T["best"] = name; left = 3
    for args, r in found:
        if not left: break
        if (r["gpu"] or 0) >= limit: continue   # more memory than a setup that already ran out of it
        left -= 1; best = T.pop("best"); new, bad = check_settings(c, config, name, args); T["best"] = best
        if not bad: T["best"] = new; break
        print(f"\nNot using these settings: {bad}", flush=True); T.setdefault("rejected", {})[new] = bad
        if re.search(MEMORY_ERROR, bad, re.I) and r["gpu"]: limit = r["gpu"]
        elif "quality" in bad: break   # the other settings draft or move layers in much the same way
    write_config(c, config); run_bench(config, "report")

def library_prefix(server, libs):
    """What a command needs in front to find libraries that aren't next to the server, such as CUDA's on Linux."""
    folder = os.path.dirname(os.path.abspath(server)); far = [p for p in (libs or "").split(os.pathsep) if p and os.path.abspath(os.path.expanduser(p)) != folder]
    return ["env", "LD_LIBRARY_PATH=" + os.pathsep.join(map(os.path.expanduser, far))] if far and sys.platform == "linux" else []   # "env" works in every shell

def final_command(c, best, context):
    m = c["models"][best]; args = [c["server"] if isinstance(c["server"], str) else c["server"][0], "-m", m["path"], *c["common_args"], *([] if "-ub" in m["args"] else ["-ub", "256"]), *m["args"], "-np", "1", "-c", str(context), "--host", "127.0.0.1", "--port", "8080"]
    return library_prefix(args[0], c.get("library_path")) + args

def quote(args): return subprocess.list2cmdline(args) if os.name == "nt" else __import__("shlex").join(args)

def show_result(c, config):
    q = quote; T = c.get("tuning", {}); rows = recommend(c); w = next((r for r in rows if r["name"] == T.get("model")), rows[0])
    if not w["context"]: print("\nNo model found all the hidden codes, so none is recommended. See bench/results/REPORT.md."); return
    print(f"\nBest model here: {w['name']}. It passed a {w['context']}-token chat at {w['write']} tokens per second, got {w['right']:g} agent files right and scored {w['quality']:g}/{w['tasks']}.")
    best = T.get("best", w["name"])
    if best != w["name"]:
        t = summary(best); print(f"\nTuning helped, so use {best}:\n\n  {'':34}{'before':>10}{'after':>10}")
        for label, k, f in ((f"Writing, {w['context'] // 1024}K chat (tokens/s)", "write", ".1f"), (f"Reading, {w['context'] // 1024}K chat (tokens/s)", "read", ".0f"), ("Agent job (s)", "agent_s", ".0f"), ("Quality", "quality", "g")): print(f"  {label:34}{w[k]:>10{f}}{t[k]:>10{f}}")
        print("\nThe settings added: " + " ".join(T["checked"][best]))
    elif T.get("best"): print("\nNo other settings were clearly better, so it is used as it is.")
    elif close := close_to_best(rows):
        print(f"{close[0]['name']} is close behind. Each test ran once, so compare them again with:\n  {q([sys.executable, os.path.join(BENCH, 'bench.py'), 'all', '--redo', '--models', w['name'] + ',' + close[0]['name'], '--config', config])}")
    print("\nTo use it, run this and point your app at http://127.0.0.1:8080/v1:\n  " + q(final_command(c, best, w["context"])))
    if not T.get("best"): print("\nTo look for faster settings, run this again without --no-tune.")

# ---------- the full report ----------
CATEGORIES = (("code", "Coding"), ("tools", "Tools"), ("reason", "Reasoning"), ("instruct", "Instructions"), ("long", "Long document"))

def scrub(text):
    """Takes out what identifies the person or the computer: the home folder, the user name in paths, the computer's name, network addresses and keys."""
    home = os.path.expanduser("~")
    if len(home) > 3: text = re.sub(re.escape(home), "~", text, flags=re.I if os.name == "nt" else 0)
    try: user = __import__("getpass").getuser()
    except Exception: user = ""
    if user: text = re.sub(r"(?<=[/\\])" + re.escape(user) + r"(?=[/\\])", "USER", text, flags=re.I)
    host = socket.gethostname().split(".")[0]
    if len(host) > 2 and host.lower() != "localhost": text = re.sub(r"\b" + re.escape(host) + r"\b", "COMPUTER", text, flags=re.I)
    o = r"(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]?\d)"   # no leading zeros, so llama.cpp's log times such as 0.01.189.097 stay
    text = re.sub(rf"(?<![\d.])(?!127\.0\.0\.1(?![\d.]))(?:25[0-5]|2[0-4]\d|1\d\d|[1-9]\d?)(?:\.{o}){{3}}(?![\d.]*\d)", "ADDRESS", text)
    return re.sub(r"\b(?:hf|ghp|gho|github_pat|sk)_[A-Za-z0-9_-]{16,}", "KEY", text)

def engine_info(c):
    """llama.cpp's build and backend as text, such as "build 13171 (commit 88405c1af), CUDA 13.5"."""
    server = c["server"] if isinstance(c["server"], str) else None; libs = c.get("library_path") or ""; out = ""
    if server:
        env = dict(os.environ)
        if libs and sys.platform == "linux": env["LD_LIBRARY_PATH"] = os.pathsep.join([*map(os.path.expanduser, libs.split(os.pathsep)), env.get("LD_LIBRARY_PATH", "")])
        try: p = subprocess.run([server, "--version"], capture_output=True, text=True, errors="replace", timeout=60, env=env); out = p.stdout + p.stderr
        except (OSError, subprocess.TimeoutExpired): pass
    v = re.search(r"\(build (\d+), commit (\w+)\)|^version: (\d+) \((\w+)\)", out, re.M)
    build = f"build {v[1] or v[3]} (commit {v[2] or v[4]})" if v else "build unknown"
    where = (str(server) + os.pathsep + libs).lower(); cuda = re.search(r"cuda-(\d+\.\d+)", where)
    backend = (f"CUDA {cuda[1]}" if cuda else "CUDA" if "cuda" in where else "Vulkan" if "vulkan" in where else "ROCm" if "rocm" in where or "hip" in where else "SYCL" if "sycl" in where
               else "Metal" if "macos" in where else "CPU" if "cpu" in where else "built or installed separately")
    return f"{build}, {backend}"

def cpu_name():
    if sys.platform == "darwin": return run("sysctl", "-n", "machdep.cpu.brand_string").strip()
    m = re.search(r"^model name\s*:\s*(.+)$", read("/proc/cpuinfo"), re.M)
    return m[1].strip() if m else platform.processor() or platform.machine()

def drivers():
    """{card name: driver version}, for NVIDIA cards."""
    rows = run("nvidia-smi", "--query-gpu=name,driver_version", "--format=csv,noheader").splitlines() if shutil.which("nvidia-smi") else []
    return {l.rsplit(",", 1)[0].strip(): l.rsplit(",", 1)[1].strip() for l in rows if "," in l}

def upper(text): return text[:1].upper() + text[1:]   # str.capitalize() would also lower "Docker Desktop"

def scores(m):
    """Quality by category, from the latest run of each part: {"code": [6, 10], ...}."""
    s = {}
    for (a, t, _), rs in history().items():
        if a == m and t == "quality" and rs[-1].get("score"): s.update(rs[-1]["score"])
    return s

def compare(names, heads):
    """Markdown lines: the main results of some models side by side."""
    S = [summary(n) for n in names]; Q = [scores(n) for n in names]
    rows = [["Longest chat with all three codes found", *(f"{s['context']} tokens" if s["context"] else "none" for s in S)],
            ["Writing at that length (tokens/s)", *(f"{s['write']:.1f}" for s in S)], ["Reading at that length (tokens/s)", *(f"{s['read']:.0f}" for s in S)],
            ["Agent job: files right", *(f"{s['right']:g}" for s in S)], ["Agent job: bug fixed", *(f"{s['fixed']:.0%} of runs" for s in S)], ["Agent job: time (s)", *(f"{s['agent_s']:.0f}" for s in S)],
            ["Quality", *(f"{s['quality']:g}/{s['tasks']}" if s["tasks"] else "not run" for s in S)], *([label, *(f"{q[k][0]}/{q[k][1]}" if k in q else "not run" for q in Q)] for k, label in CATEGORIES),
            ["Runs averaged (agent and quality)", *(str(s["runs"]) for s in S)], ["Problem", *(s["error"] or "" for s in S)]]
    return bench.table(["", *heads], rows)

def full_report(c, config):
    """Writes bench/results/FULL-REPORT.md, laid out like the reports in examples/. It only reads results, so it can be written again at any time."""
    run_bench(config, "report"); T = c.get("tuning", {}); names = untuned(c); rows = recommend(c) if names else []; hw = detect(); drv = drivers()
    L = ["# Local model test results: full report", "", f"Written by start.py on {time.strftime('%Y-%m-%d')}. Folders under the home folder are shown as `~`, and the computer's name, network addresses and keys are taken out. Read it before sharing it anyway.", "",
         "## This computer", "", f"- System: {platform.platform()}, {hw['arch']}", f"- CPU: {cpu_name()}, {hw['threads']} threads", f"- RAM: {hw['ram'] / 1024:.1f} GB"]
    for g in hw["gpus"]: L.append(f"- Graphics: {g['name']}" + (", shares the computer's memory" if g["shared"] else f", {g['total'] / 1024:.1f} GB") + (f", driver {drv[g['name']]}" if g["name"] in drv else ""))
    gpu = c["common_args"][c["common_args"].index("-ngl") + 1] != "0" if "-ngl" in c["common_args"] else True
    L += [f"- llama.cpp: {engine_info(c)}", f"- Models ran on the {'graphics card' if gpu else 'CPU'}, with chats of up to {c.get('target_context', '?')} tokens",
          f"- Settings every model used: `{' '.join(c['common_args'])}`", *(f"- Note: {n}" for n in hw["notes"]), ""]

    L += ["## Which model won", ""]
    w = next((r for r in rows if r["name"] == T.get("model")), rows[0] if rows else None)
    if not w or not w["context"]: L += ["No model found all three hidden codes in any chat, so none is recommended.", ""]
    else:
        L += ["start.py ranks models by the longest chat in which all three hidden codes were found, then the agent job (files right, plus the bug fixed), then quality, then writing speed.", ""]
        L += bench.table(["Rank", "Model", "Longest chat passed", "Agent files right", "Bug fixed", "Quality", "Writing (tokens/s)", "Runs"],
                         [[i + 1, r["name"], r["context"] or "none", f"{r['right']:g}", f"{r['fixed']:.0%}", f"{r['quality']:g}/{r['tasks']}", f"{r['write']:.1f}", r["runs"]] for i, r in enumerate(rows)])
        close = [r for r in close_to_best(rows) if r["name"] != w["name"]] if rows[0]["name"] == w["name"] else [rows[0]]
        if w["name"] != rows[0]["name"]: L.append(f"{w['name']} was chosen over {rows[0]['name']}: they were within normal variation (agent job within 1 file, quality within 2 points), and {w['name']} was more than 5% faster over all the tests.")
        elif close:
            r = close[0]; L.append(f"{w['name']} won, but {r['name']} is within normal variation: {w['quality'] - r['quality']:+g} quality points and {w['right'] - r['right']:+g} agent files for the winner, "
                                   f"which writes at {w['write']:.1f} tokens/s against {r['write']:.1f}. " + ("Their agent and quality tests were repeated, and the results above are averages." if min(w["runs"], r["runs"]) > 1 else "Each test ran once."))
        elif len(rows) > 1:
            r = rows[1]; L.append(f"{w['name']} won clearly. Next was {r['name']}, with a {r['context'] or 'no'}-token chat passed, {r['right']:g} agent files right and {r['quality']:g}/{r['tasks']} on quality.")
        L.append("")

        L += ["## How the winner was tuned", ""]; best = T.get("best", w["name"])
        if not T.get("model"): L += ["start.py didn't tune it: it ran with --no-tune, or the tests were run without it.", ""]
        else:
            tried = sorted({s for (m, t, s), rs in history().items() if m == T["model"] and t == "tune" and rs[-1]["time"] >= T.get("since", "")})
            L += [(f"start.py measured {len(tried)} setups for {T['model']} (all of them are in the Tuning table at the end), then tested the most promising with every test:" if tried else f"Settings tested on {T['model']} with every test:"), ""]
            for new, args in T.get("checked", {}).items():
                why = "kept" if new == T.get("best") else "not kept: " + T["rejected"][new] if new in T.get("rejected", {}) else "still being tested" if "best" not in T else "not kept (the reason wasn't recorded)"
                L.append(f"- `{' '.join(args)}` ({new}): {why}")
            if not T.get("checked"): L.append("- none of them was worth testing further")
            L.append("")
            if "best" not in T: L += ["Tuning hasn't finished. Run start.py again to carry on.", ""]
            elif best != w["name"]: L += [f"The tuned version, {best}, added `{' '.join(T['checked'][best])}`. Before and after, on every test:", ""] + compare([w["name"], best], ["Untuned", "Tuned"])
            else: L += ["No setting was clearly better, so the model is used as it is.", ""]
        L += ["## Final command", "", "Point apps at http://127.0.0.1:8080/v1:", "", "```", quote(final_command(c, best, w["context"])), "```", ""]

    L += ["## Settings used for each model", ""] + bench.table(["Model", "File", "Download", "Settings added", "Note"],
        [[m, os.path.basename(s["path"]), (lambda f: f"{sum(map(os.path.getsize, f)) / 1e9:.1f} GB" if f else "not found")([x for x in bench.shards(s["path"]) if os.path.exists(x)]),
          " ".join(s["args"]) or "none", "abliterated, added by hand" if m.endswith("-abliterated") else f"tuned from {s['tuned_from']}" if s.get("tuned_from") else ""] for m, s in c["models"].items()])

    L += ["## Abliterated version", ""]; abl = [m for m in c["models"] if m.endswith("-abliterated")]
    if not abl: L += ["Not tested. This step is optional, and start.py doesn't do it, because the file comes from a community uploader you choose yourself (PROMPT.md, step 7). "
                      "To include it, add the model to bench/config.json as NAME-abliterated, run `python3 bench/bench.py all --models NAME-abliterated`, then `python3 start.py --report`.", ""]
    for a in abl:
        base = a[: -len("-abliterated")]; ref = next((x for x in (T.get("best") if T.get("model") == base else None, base + "-tuned", base) if x and x in c["models"]), None)
        if not ref: L += [f"{a}: no original named {base} to compare it with.", ""]; continue
        L += [f"{a} against {ref}:", ""] + compare([ref, a], ["Original", "Abliterated"])
        if "draft-mtp" in c["models"][ref]["args"] and "draft-mtp" not in c["models"][a]["args"]: L += ["The original uses MTP drafting and the abliterated version doesn't, so their speeds can't be compared directly.", ""]
    if abl: L += ["Refusals: " + ("see bench/results/refusals.md. It isn't copied here because it holds the prompts and replies." if os.path.exists(os.path.join(bench.OUT, "refusals.md")) else "not checked. There is no bench/results/refusals.md."), ""]

    L += ["## Failures, warnings and skipped tests", ""]; problems = []
    problems += [f"{m} didn't work when it was tried: {e}" for m, e in c.get("failed", {}).items()]
    no_code = [m for m in c["models"] if scores(m) and "code" not in scores(m)]
    if no_code: problems.append("The coding tasks were skipped for " + ", ".join(no_code) + ", so their quality is out of fewer points. " + upper(sandbox_problem(hw["os"]) or "a sandbox works now, so it didn't when they were tested, or they were skipped to match models tested earlier."))
    unsafe = [m for m in names + abl if any(r.get("sandbox") == sandbox.UNSAFE for (a, t, _), rs in history().items() if a == m and t == "quality" for r in rs)]
    if unsafe: problems.append("The coding tasks for " + ", ".join(unsafe) + " ran with no sandbox (--unsafe-local-code): model-written code ran on this computer as the user, with network and file access.")
    for m in names + abl:
        missing = [t for t in ("long", "lanes", "agent", "quality") if not any(k[:2] == (m, t) for k in history())]
        if missing: problems.append(f"{m}: {', '.join(missing)} not run")
    for (m, t, s), rs in history().items():
        for r in rs[-1:]:
            if r.get("error") or r.get("note"): problems.append(f"{m}, {t} {s}: {r.get('error') or r.get('note')}")
    L += [f"- {p}" for p in problems] or ["None."]; L.append("")

    with open(os.path.join(bench.OUT, "REPORT.md"), encoding="utf-8") as f: rep = f.read().splitlines()
    start_at = next((i for i, l in enumerate(rep) if l.startswith("## ")), len(rep))
    L += ["## All results", "", "Copied in full from REPORT.md.", ""] + ["#" + l if l.startswith("## ") else l for l in rep[start_at:]]
    p = os.path.join(bench.OUT, "FULL-REPORT.md")
    with open(p, "w", encoding="utf-8") as f: f.write(scrub("\n".join(L)).rstrip() + "\n")
    try: shown = os.path.relpath(p, ROOT)
    except ValueError: shown = p   # another drive on Windows
    print(f"\nThe full report is in {shown}. Read it before sharing it. If you agree to share it, the kit's author welcomes it as a GitHub issue.")
    return p

# ---------- main ----------
def show_hardware(hw):
    print(f"This computer: {platform.system()} {hw['arch']}, {hw['threads']} CPU threads, {hw['ram'] / 1024:.1f} GB RAM ({hw['ram_free'] / 1024:.1f} GB free)")
    for g in hw["gpus"]:
        size = "shares the computer's memory" if g["shared"] else f"{g['total'] / 1024:.1f} GB, {(g['total'] - g['in_use'] if 'in_use' in g else g['free']) / 1024:.1f} GB free"; print(f"Graphics: {g['name']} ({size})")
    for n in hw["notes"]: print("Note:", n)
    if hw["gpu"]: print(f"Models will run on the graphics card, using up to {hw['gpu'] / 1024:.1f} GB of its memory.")
    else: print(f"Models will run on the CPU, using up to {hw['cpu'] / 1024:.1f} GB of RAM. This is much slower than a graphics card." + (" If you have a suitable card, give its memory with --gpu-memory." if hw["gpus"] else ""))

def show_plan(ctx, plan, folder, fallback, have=None, gpu=0):
    print(f"\nPlan: try {len(plan)} model{'s' * (len(plan) != 1)} with chats of up to {ctx} tokens\n")
    for e in plan:
        where = f"{e['gpu'] / 1024:.1f} GB" + (f", plus {e['ram'] / 1024:.1f} GB RAM" if e["ram"] else "")
        tight = "   (a tight fit: if it fails, some of it moves to RAM)" if gpu and e["gpu"] > gpu else ""
        print(f"  {e['name']:34} {e['size'] / 1e9:6.1f} GB {'download    ' if download_size([e], have) else 'already here'}   needs about {where}{tight}")
    print(f"\nTo download: at most {download_size(plan, have) / 1e9:.1f} GB of models plus llama.cpp, from Hugging Face and GitHub, into {folder}")
    if fallback: print("If a model doesn't work, a smaller version or another model is downloaded instead, as long as there is disk space.")

def sandbox_problem(system):
    """Why the coding tasks would be skipped, or None. Quick, and downloads nothing: choose_sandbox() does the full test later."""
    if sandbox.allowed(): return None   # --unsafe-local-code: they run, with or without a sandbox
    found = [t for t in ("bwrap", "docker", "podman") if shutil.which(t)]; windows = False
    for t in found:
        try:
            if t == "bwrap":
                if sandbox._run(t, "print('ok')", 20)[0]: return None
                continue
            p = subprocess.run([t, "info", *(["--format", "{{.OSType}}"] if t == "docker" else [])], capture_output=True, text=True, timeout=30)
            if t == "docker" and not p.returncode and p.stdout.strip() == "windows": windows = True
            elif not p.returncode: return None
        except (OSError, subprocess.TimeoutExpired): pass
    if windows: return "Docker is set to Windows containers. To include them, switch it to Linux containers first: right-click the Docker icon in the taskbar." + UNSAFE_HINT
    if found: return f"{' and '.join(found)} {'is' if len(found) == 1 else 'are'} installed but not working. To include them, start or repair {'it' if len(found) == 1 else 'one of them'} first." + UNSAFE_HINT
    return "there is no sandbox to run model-written code in. To include them, " + ("install bubblewrap (bwrap), Docker or Podman first." if system == "linux" else "install Docker Desktop or Podman and start it first.") + UNSAFE_HINT

UNSAFE_HINT = " Or add --unsafe-local-code to run them on this computer with no sandbox, as you, with your network and your files (not recommended)."

def choose_sandbox(c, config, system):
    """Tests the sandbox once, as the coding tasks use it, and keeps that answer for the whole run, so that every model's quality is out of the same points."""
    tested = [m for m in c["models"] if scores(m)]; coded = [m for m in tested if "code" in scores(m)]
    print("Checking the sandbox for the coding tasks. The first time, Docker or Podman downloads a small Python image.", flush=True)
    now = sandbox.tool()
    if tested and not coded:
        if now: print(f"Note: the coding tasks are skipped for every model, because {', '.join(tested)} {'was' if len(tested) == 1 else 'were'} tested without them. "
                      f"To add them for all, run `python3 bench/bench.py quality --redo --config {config}`"
                      + (f" with the environment variable {sandbox.ALLOW} set to 1, because there is no sandbox" if now == sandbox.UNSAFE else "") + ", then this again.")
        return "none"
    if coded and len(coded) == len(tested) and not now:
        sys.exit(f"The coding tasks ran for {', '.join(coded)}, but now {sandbox_problem(system) or 'the sandbox test fails. Run python3 bench/bench.py check to see why.'} "
                 "Then run this again, so that every model's quality is out of the same points.")
    if not now: print("Note: the coding tasks will be skipped, because " + (sandbox_problem(system) or "the sandbox test failed. Run python3 bench/bench.py check to see why."))
    return now or "none"

def before_testing(system):
    """Things to put right before leaving the computer alone for hours."""
    bad = sandbox_problem(system)
    if bad: print("Note: the coding tasks will be skipped, because " + bad)
    print("Note: the tests take hours. Turn off automatic sleep until they finish, and keep a laptop plugged in.")

def ask(text, yes):
    if yes: return True
    if not sys.stdin.isatty(): print("Nothing was downloaded. Add --yes to go ahead without being asked."); return False
    return input(text + " [y/N] ").strip().lower() in ("y", "yes")

def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--plan", action="store_true", help="show the hardware and the plan, then stop"); ap.add_argument("--yes", action="store_true", help="don't ask before downloading")
    ap.add_argument("--new", action="store_true", help="choose models again instead of continuing"); ap.add_argument("--count", type=int, default=4, help="how many models to test (default 4)")
    ap.add_argument("--try-only", action="store_true", help="download and try the models, but don't run the long tests")
    ap.add_argument("--no-tune", action="store_true", help="stop after comparing the models, without looking for faster settings")
    ap.add_argument("--folder", default="~/local-llm", help="where engines and models go (default ~/local-llm)")
    ap.add_argument("--gpu-memory", type=float, metavar="GB", help="usable GPU memory, if it's detected wrongly; 0 means use the CPU")
    ap.add_argument("--server", help="use this llama-server instead of downloading one")
    ap.add_argument("--unsafe-local-code", action="store_true", help="if no sandbox works, run the coding tasks' model-written code on this computer with no isolation (not recommended)")
    ap.add_argument("--report", action="store_true", help="only write bench/results/FULL-REPORT.md again, from the results so far"); a = ap.parse_args(argv)
    if a.count < 1: ap.error("--count must be at least 1")
    if a.unsafe_local_code: os.environ[sandbox.ALLOW] = "1"   # bench.py inherits it; a real sandbox is still used if one works
    sys.stdout.reconfigure(errors="replace"); folder = os.path.abspath(os.path.expanduser(a.folder)); config = os.path.join(BENCH, "config.json"); c = None
    if os.path.exists(config):
        try:
            with open(config, encoding="utf-8") as f: c = json.load(f)
        except ValueError: c = {}
    if a.report:
        if not (c and c.get("models")): sys.exit("There are no results to report yet. Run start.py first.")
        full_report(c, config); return 0
    if c and c.get("made_by") == "start.py" and c.get("models") and not (a.new or a.plan):
        print("Continuing with the models chosen earlier:", ", ".join(untuned(c)), "(use --new to choose again)")
        if not a.try_only: before_testing({"Windows": "win", "Darwin": "macos"}.get(platform.system(), "linux"))
    else:
        hw = detect(); busy = busy_cards(hw) if a.gpu_memory is None else []
        for g in busy: g["in_use"] = g["total"] - g["free"]; g["free"] = g["total"] - min(512, g["total"] // 16)   # plan for an empty card
        show_hardware(choose_device(hw, a.gpu_memory))
        if busy:
            using = gpu_programs(); print(f"\nOther programs are using {sum(g['in_use'] for g in busy) / 1024:.1f} GB of the graphics card's memory" + (f": {', '.join(using[:4])}" if using else "") + ".")
            if not a.plan: sys.exit("Close them and run this again, or set how much memory to use with --gpu-memory.")
            print("This plan is for when they are closed.")
        print("\nLooking up models...", flush=True); models = []; files = {}; problem = None
        for m in catalog():
            try: f = model_files(m)
            except (OSError, ValueError) as e: problem = e; print(f"   {m['name']} left out: {e}"); continue
            if f: models.append((m, f)); files[m["name"]] = f
        if not models: sys.exit(f"Could not read the model list from Hugging Face: {problem}")
        base = folder
        while not os.path.exists(base): base = os.path.dirname(base)
        disk = shutil.disk_usage(base).free - 5e9; have = on_disk([dict(model=m, files=x) for m, f in models for x in f.values()], folder)
        ctx, plan, reserves = choose_models(models, hw, a.count, disk, have)
        if not plan: sys.exit("No model in bench/models.json fits the free memory and disk space. Close other programs or free up disk space, then try again.")
        show_plan(ctx, plan, folder, bool(reserves), have, hw["gpu"]); full = disk_note(plan, choose_models(models, hw, a.count, math.inf, have)[1], disk, have)
        if full: print(full)
        print()
        if not a.try_only: before_testing(hw["os"])
        if hw["os"] == "win" and hw["vendor"] == "nvidia": print("First, in NVIDIA Control Panel, set 'CUDA - Sysmem Fallback Policy' to 'Prefer No Sysmem Fallback' (see README).")
        if a.plan: return 0
        if not ask("\nDownload these and start?", a.yes): return 1
        os.makedirs(folder, exist_ok=True)
        if a.server:
            engine = [a.server, "", None]; n = old_build(a.server)
            if n: print(f"Note: this llama-server is build b{n}. Builds before b{MIN_BUILD} can be much slower in long chats.")
        else:
            found = get_engine(hw, folder)
            if not found: sys.exit("No llama.cpp build works here. Install or build llama-server yourself, then use --server PATH.")
            engine = list(found)
        if os.path.exists(config):
            old = time.strftime("config.%Y%m%d-%H%M%S.json"); shutil.copyfile(config, os.path.join(BENCH, old)); print(f"Your earlier config was kept as bench/{old}")
        c = settings(hw, ctx, engine[0], engine[1]); bench.CFG.clear(); bench.CFG.update(c, models={})
        for d in ("logs", "answers"): os.makedirs(os.path.join(bench.OUT, d), exist_ok=True)
        tried = try_all(plan, reserves, files, hw, ctx, c, folder, config, engine)
        if not tried: sys.exit("None of the models worked. The logs in bench/results/logs say why.")
        print(f"\n{len(tried)} model{'s work' if len(tried) != 1 else ' works'} here. Settings are in bench/config.json.")
    if a.try_only: return 0
    each = [hours(c, r) for r in c.get("tried", {}).values()]; h = sum(each) + (0 if a.no_tune else max(each, default=0) + .5)   # tuning: up to 20 short tests, then every test once more
    print(f"Testing them now{'' if a.no_tune else ', then tuning the best one'}. Very rough estimate: {max(1, round(h))} hour{'s' * (round(h) > 1)}. You can stop with Ctrl+C and run this again to carry on.\n", flush=True)
    global SANDBOX; SANDBOX = choose_sandbox(c, config, {"Windows": "win", "Darwin": "macos"}.get(platform.system(), "linux"))
    run_bench(config, "check"); run_bench(config, "all", *untuned(c)); bench.CFG.clear(); bench.CFG.update(c)
    if not a.no_tune: tune(c, config)
    show_result(c, config)
    try: full_report(c, config)
    except (OSError, ValueError, KeyError, IndexError) as e: print(f"\nCouldn't write the full report ({e!r}). The results are safe: try again with --report.")
    return 0

if __name__ == "__main__":
    try: sys.exit(main())
    except KeyboardInterrupt: print("\nStopped. Run the same command again to carry on."); sys.exit(130)
    except (RuntimeError, OSError) as e: sys.exit(f"Stopped: {e}")
