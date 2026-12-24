"""Tests start.py without a network, a GPU or a real model:  python3 -m unittest discover tests -v"""
import contextlib, hashlib, io, json, math, os, re, shutil, struct, sys, tarfile, tempfile, threading, unittest, zipfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import start, tuning

GB = 10**9
NAMES = [f"{p}b1-bin-ubuntu-cuda-{v}-x64.tar.gz" for p in ("llama-", "cudart-llama-") for v in ("12.8", "13.5")] + ["llama-b1-bin-ubuntu-x64.tar.gz", "llama-b1-bin-ubuntu-arm64.tar.gz",
         "llama-b1-bin-ubuntu-vulkan-x64.tar.gz", "llama-b1-bin-ubuntu-rocm-10.0-x64.tar.gz", "llama-b1-bin-macos-arm64.tar.gz", "llama-b1-bin-win-cpu-x64.zip",
         "llama-b1-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip", "llama-b1-bin-win-vulkan-x64.zip"]

def computer(gpus=(), os="linux", arch="x64", ram=32000, free=26000, threads=16):
    return start.choose_device(dict(os=os, arch=arch, threads=threads, ram=ram, ram_free=free, gpus=list(gpus), notes=[]))
def card(total, used=300, vendor="nvidia", shared=False, cuda=(13, 0), old=False, **k): return dict(vendor=vendor, name="card", total=total, free=total - used, shared=shared, cuda=cuda, old=old, **k)

def model(name, family, sizes, moe=0, **k):
    m = dict(name=name, repo="x/" + name, family=family, max_context=131072, off_gpu=0, fixed_mib=300, mib_per_1k=10, quants=list(sizes), **k)
    if moe: m.update(moe_layers=moe, expert_share=.9)
    return m, {q: [(f"{name}-{q}.gguf", int(s * GB), name + q)] for q, s in sizes.items()}
MODELS = [model("big", "a", {"Q4_K_M": 20, "Q2_K": 12, "Q1": 9}, moe=40), model("dense", "b", {"Q4_K_M": 8, "Q2_K": 5}), model("small", "c", {"Q8_0": 4, "Q4_K_M": 2.5}), model("tiny", "a", {"Q4_K_M": 1})]

class Hardware(unittest.TestCase):
    def test_this_computer(self):
        hw = start.detect(); self.assertGreater(hw["ram"], 500); self.assertGreater(hw["ram_free"], 0); self.assertIn(hw["os"], ("linux", "macos", "win")); start.choose_device(hw)

    def test_nvidia(self):
        g = start.parse_nvidia("NVIDIA GeForce RTX 3060, 12288, 11819, 8.6\nNVIDIA GeForce GTX 1070, 8192, 8100, 6.1\n", "| Driver Version: 580.1   CUDA Version: 13.0 |")
        self.assertEqual([(x["total"], x["free"], x["old"], x["cuda"]) for x in g], [(12288, 11819, False, (13, 0)), (8192, 8100, True, (13, 0))])
        self.assertEqual(start.parse_nvidia("NVIDIA-SMI has failed", ""), [])

    def test_programs_on_the_card(self):
        with mock.patch.object(start, "run", return_value="/usr/bin/small, 100\nC:\\Games\\big.exe, 900\nhidden, [N/A]\n"), mock.patch.object(shutil, "which", return_value="x"):
            self.assertEqual(start.gpu_programs(), ["big.exe (900 MiB)", "small (100 MiB)"])
        rows = "/opt/app-1.0/Chat --type=renderer --user-data-dir=/home/me/x, 104\nC:\\Program Files\\My-App - Beta\\my app.exe -x C:\\y, 90\n"
        with mock.patch.object(shutil, "which", return_value="x"), mock.patch.object(start, "run", return_value=rows): self.assertEqual(start.gpu_programs(), ["Chat (104 MiB)", "my app.exe (90 MiB)"])

    def test_many_nvidia_cards(self):
        for name, total, cap, old in (("GeForce GTX 1050 Ti", 4096, 6.1, True), ("Tesla V100-SXM2-32GB", 32768, 7.0, True), ("GeForce GTX 1660", 6144, 7.5, False), ("GeForce RTX 4060 Laptop GPU", 8188, 8.9, False),
                                      ("GeForce RTX 4090", 24564, 8.9, False), ("GeForce RTX 5090", 32607, 12.0, False), ("RTX PRO 6000 Blackwell", 97887, 12.0, False)):
            g, = start.parse_nvidia(f"NVIDIA {name}, {total}, {total - 500}, {cap}\n", "CUDA Version: 13.0"); self.assertEqual((g["total"], g["old"]), (total, old), name)
            hw = computer([g]); self.assertEqual((hw["vendor"], hw["gpu"]), ("nvidia", total - 800), name); self.assertTrue(start.choose_models(MODELS, hw, 4, 500 * GB)[1], name)

    def test_shared_memory_chips(self):
        g = start.parse_nvidia("NVIDIA GB10, [N/A], [N/A], 12.1\n", "CUDA Version: 13.0", 122000, 110000); hw = computer(g, arch="arm64", ram=122000, free=110000)
        self.assertEqual((hw["vendor"], hw["gpu"], hw["cpu"]), ("nvidia", 109700, 0))

    @unittest.skipIf(os.name == "nt", "Linux only")
    def test_linux_cards(self):
        root = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, root, True); window = lambda size: f"0x0 0x0 0x0\n0x{2**36:x} 0x{2**36 + size - 1:x} 0x14220c\n"
        def add(n, slot, **files):
            d = os.path.join(root, "pci", slot); os.makedirs(d); os.makedirs(os.path.join(root, f"card{n}")); os.symlink(d, os.path.join(root, f"card{n}", "device"))
            for k, v in files.items():
                with open(os.path.join(d, k), "w") as f: f.write(str(v))
        add(0, "0000:00:02.0", vendor="0x8086", resource=window(2**28)); add(1, "0000:03:00.0", vendor="0x8086", resource=window(2**34))
        add(2, "0000:04:00.0", vendor="0x1002", mem_info_vram_total=16 * 2**30, mem_info_vram_used=2**30); add(3, "0000:05:00.0", vendor="0x1002", mem_info_vram_total=2**29, mem_info_vram_used=0, mem_info_gtt_total=96 * 2**30)
        add(4, "0000:06:00.0", vendor="0x1a03")
        with mock.patch.object(start, "run", return_value=""):
            g = start.linux_gpus(root, "AMD Ryzen 7 9700X", 60000); self.assertEqual([(x["vendor"], x["total"], x["free"], x["shared"]) for x in g],
                             [("intel", 0, 0, True), ("intel", 16384, 16384, False), ("amd", 16384, 15360, False), ("amd", 512, 512, True)])
            g = start.linux_gpus(root, "AMD RYZEN AI MAX+ 395", 60000)[3]; self.assertEqual((g["total"], g["free"], g["unified"]), (98304, 60000, True))
        self.assertEqual(computer([g])["vendor"], "amd")

    def test_device(self):
        self.assertEqual(computer()["vendor"], None); self.assertEqual(computer([card(0, 0, "intel", shared=True)])["gpu"], 0)
        self.assertEqual(computer([card(12288), card(12288)])["gpu"], 2 * (11988 - 300)); self.assertEqual(computer([card(16000, vendor="amd"), card(0, 0, "intel", shared=True)])["vendor"], "amd")
        self.assertEqual(computer([card(1000)])["vendor"], None)

    def test_gpu_memory_option(self):
        hw = dict(os="linux", arch="x64", threads=8, ram=16000, ram_free=12000, gpus=[card(12288)], notes=[])
        self.assertEqual(start.choose_device(dict(hw), 8)["gpu"], 8192); self.assertIsNone(start.choose_device(dict(hw), 0)["vendor"])

class Engines(unittest.TestCase):
    def first(self, hw): return start.engine_choices(NAMES, hw)[0]
    def test_choices(self):
        self.assertEqual(self.first(computer([card(12288)])), ("CUDA", ["llama-b1-bin-ubuntu-cuda-12.8-x64.tar.gz", "cudart-llama-b1-bin-ubuntu-cuda-12.8-x64.tar.gz"]))
        self.assertIn("13.5", self.first(computer([card(12288, cuda=(13, 5))]))[1][0]); self.assertIn("12.8", self.first(computer([card(12288, cuda=(13, 5), old=True)]))[1][0])
        self.assertEqual(self.first(computer([card(12288)], os="win"))[1], ["llama-b1-bin-win-cuda-12.4-x64.zip", "cudart-llama-bin-win-cuda-12.4-x64.zip"])
        self.assertEqual(self.first(computer())[1], ["llama-b1-bin-ubuntu-x64.tar.gz"]); self.assertEqual(self.first(computer(arch="arm64"))[1], ["llama-b1-bin-ubuntu-arm64.tar.gz"])
        self.assertEqual(self.first(computer(os="win"))[1], ["llama-b1-bin-win-cpu-x64.zip"])
        self.assertEqual(self.first(computer([card(32000, 9000, "apple", True, unified=True)], os="macos", arch="arm64"))[0], "Metal")
        self.assertEqual(start.engine_choices(NAMES, computer([card(16000, vendor="amd")]))[-1][0], "Vulkan")

    def test_build(self):
        """Stable releases only point to a build. One that is too old is replaced, a newer one is used."""
        for pointer, want in (("b12977", f"b{start.MIN_BUILD}"), ("b99999", "b99999")):
            asked = []
            def fetch(url): asked.append(url); return {"tag_name": url.split("/")[-1], "assets": [{"name": "nightly-tag.txt", "browser_download_url": "x"}]}
            with mock.patch.object(start, "fetch", fetch), mock.patch.object(start.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(pointer.encode() + b"\n")): self.assertEqual(start.release()[0], want)
            self.assertTrue(asked[-1].endswith("/tags/" + want))

    def test_old_build_is_noticed(self):
        for text, want in (("version: 1.1.1-dev (build 12977, commit 1579b0254)", 12977), ("version: 1.1.1-dev (build 13171, commit 88405c1af)", None), ("version: 8123 (abcdef1)", 8123), ("version: 1 (abcdef1)", None), ("", None)):
            with mock.patch.object(start.subprocess, "run", return_value=mock.Mock(stdout="", stderr=text)): self.assertEqual(start.old_build("x"), want, text)

class Choosing(unittest.TestCase):
    def names(self, hw, count=4, disk=500 * GB): return [(e["name"], e["moved"]) for e in start.choose_models(MODELS, hw, count, disk)[1]]
    def test_everything_fits_its_memory(self):
        for size in (4096, 8192, 12288, 16384, 24576):
            hw = computer([card(size)]); ctx, plan, _ = start.choose_models(MODELS, hw, 4, 500 * GB); self.assertTrue(plan)
            for e in plan: self.assertLessEqual(e["gpu"], hw["gpu"]); self.assertLessEqual(e["ram"], hw["cpu"])
            self.assertEqual(len({e["name"] for e in plan}), len(plan))

    def test_two_versions_of_the_best(self): self.assertEqual([n for n, _ in self.names(computer([card(24576)]))][:2], ["big-q4_k_m", "big-q2_k"])
    def test_second_version_may_be_a_near_miss(self):
        """The second version runs without layers in RAM, even if the estimate is slightly over the limit. A memory error then moves layers."""
        m, f = model("m", "a", {"Q3": 12, "Q2": 10.5, "Q1": 9}, moe=40); hw = computer([card(12288)]); over = start.need(m, f["Q2"], 131072)[0] - hw["gpu"]; self.assertTrue(0 < over < start.NEAR_MISS)
        ctx, plan, _ = start.choose_models([(m, f), *MODELS[1:3]], hw, 4, 500 * GB); self.assertEqual([e["name"] for e in plan[:2]], ["m-q3", "m-q2"]); self.assertGreater(plan[0]["moved"], 0); self.assertEqual(plan[1]["moved"], 0)
        n = start.next_step(dict(plan[1], retries=0, smaller=0), f, hw, ctx); self.assertEqual(n["quant"], "Q2"); self.assertLessEqual(n["gpu"], hw["gpu"])
        with mock.patch.object(start, "NEAR_MISS", over - 1): self.assertEqual(start.choose_models([(m, f), *MODELS[1:3]], hw, 4, 500 * GB)[1][1]["name"], "m-q1")

    def test_tight_fit_on_a_busy_12_gb_card(self):
        """Qwen4 IQ1_M ran well on an RTX 3060, but is estimated at 701 MiB over the limit when the card is busy and 512 MiB is assumed to stay in use."""
        m = next(m for m in start.catalog() if m["name"] == "qwen4-35b"); f = {q: [(q, w * start.MIB, q), ("table", GB, "table")] for q, w in (("UD-IQ2_XXS", 11326), ("UD-IQ1_M", 10324), ("UD-IQ1_S", 9300))}
        hw = computer([card(12288, 512)]); self.assertEqual(start.need(m, f["UD-IQ1_M"], 131072)[0] - hw["gpu"], 701)
        self.assertEqual(start.second_version(m, f, start.options(m, f, hw, 131072), hw, 131072), ("UD-IQ1_M", 0))

    def test_layers_move_to_ram(self): self.assertGreater(dict(self.names(computer([card(12288)])))["big-q2_k"], 0)
    def test_layers_stay_when_moving_them_is_useless(self):
        m, f = MODELS[0]; m = dict(m, keep_on_gpu=True); hw = computer([card(12288)]); self.assertEqual(start.options(m, f, hw, 32768), [("Q1", 0)])
        self.assertIsNone(start.next_step(dict(start.entry(m, f, "Q1", 0, 32768, hw["gpu"]), retries=0, smaller=0), f, hw, 32768))
    def test_disk_limit(self): self.assertLessEqual(start.download_size(start.choose_models(MODELS, computer([card(24576)]), 4, 10 * GB)[1]), 10 * GB)
    def test_files_already_here_need_no_space(self):
        hw = computer([card(24576)]); pick = lambda disk, have=None: start.choose_models(MODELS, hw, 4, disk, have)[1]; ideal = pick(500 * GB); have = {sha: size for e in ideal for _, size, sha in e["files"]}
        self.assertNotEqual([e["name"] for e in pick(GB)], [e["name"] for e in ideal]); self.assertEqual([e["name"] for e in pick(GB, have)], [e["name"] for e in ideal]); self.assertEqual(start.download_size(ideal, have), 0)
        self.assertEqual(start.download_size([dict(files=[("a", 10, "x"), ("b", 5, "y")])], {"x": 4, "y": 9}), 6)   # an unfinished file only needs the rest

    def test_says_what_the_disk_left_out(self):
        hw = computer([card(24576)]); ideal = start.choose_models(MODELS, hw, 4, 500 * GB)[1]; plan = start.choose_models(MODELS, hw, 4, 10 * GB)[1]; t = start.disk_note(plan, ideal, 10 * GB)
        for e in ideal: self.assertEqual(e["name"] in t.partition(" Chosen instead")[0], e["name"] not in [x["name"] for x in plan])
        more = int(re.search(r"about (\d+) GB more", t)[1]); self.assertEqual([e["name"] for e in start.choose_models(MODELS, hw, 4, (10 + more) * GB)[1]], [e["name"] for e in ideal]); self.assertIsNone(start.disk_note(ideal, ideal, 500 * GB))

    def test_count(self): self.assertEqual(len(self.names(computer([card(24576)]), 1)), 1)
    def test_cpu(self):
        hw = computer(free=8000); ctx, plan, _ = start.choose_models(MODELS, hw, 4, 500 * GB); self.assertLessEqual(ctx, 32768); self.assertNotIn("small-q8_0", [e["name"] for e in plan])
        self.assertEqual(start.choose_models(MODELS, computer(free=500), 4, 500 * GB)[1], [])

    def test_shared_files_count_once(self):
        a = dict(files=[("a", 5, "x"), ("t", 10, "table")]); b = dict(files=[("b", 6, "y"), ("t2", 10, "table")]); self.assertEqual(start.download_size([a, b]), 21)

    def test_after_a_memory_error(self):
        hw = computer([card(12288)]); m, f = MODELS[0]; e = dict(start.entry(m, f, "Q2_K", 4, 131072, hw["gpu"]), retries=0, smaller=0)
        n = start.next_step(e, f, hw, 131072); self.assertEqual((n["quant"], n["moved"]), ("Q2_K", 9)); n = start.next_step(dict(n, retries=2), f, hw, 131072); self.assertEqual(n["quant"], "Q1")
        self.assertIsNone(start.next_step(dict(n, retries=2), f, hw, 131072))

    def test_settings_fit_the_context(self):
        for ctx in start.CONTEXTS:
            c = start.settings(computer(), ctx, "server", ""); self.assertEqual(max(c["contexts"]), ctx); self.assertLess(c["agent"]["job_tokens"], ctx * .75); self.assertEqual(c["common_args"][1], "0")
            q = c["quality"]; self.assertLess(q["long_document_tokens"], q["long_context"] * .75); self.assertTrue(all(n * each <= ctx for n, each, _ in c["lanes"]))

    def test_catalog(self):
        ms = start.catalog(); self.assertEqual(len({m["name"] for m in ms}), len(ms))
        for m in ms: self.assertTrue(m["quants"]); self.assertTrue({"repo", "family", "max_context", "off_gpu", "fixed_mib", "mib_per_1k"} <= set(m), m["name"]); self.assertEqual("moe_layers" in m, "expert_share" in m)

class Files(unittest.TestCase):
    def setUp(self): self.dir = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, self.dir, True)

    def test_finds_model_files(self):
        f = lambda p: {"path": p, "size": 5, "lfs": {"oid": p}}
        tree = [f("UD-Q4/m-UD-Q4-00001-of-00002.gguf"), f("UD-Q4/m-UD-Q4-00002-of-00002.gguf"), f("UD-Q3/m-UD-Q3-00001-of-00002.gguf"), f("MTP/mtp-m-Q8_0.gguf"), f("m-Q8_0.gguf"), {"path": "README.md", "size": 1}]
        with mock.patch.object(start, "fetch", return_value=tree): r = start.model_files(dict(repo="x/m", quants=["Q8_0", "UD-Q4", "UD-Q3", "Q2_K"]))
        self.assertEqual({q: [p for p, *_ in v] for q, v in r.items()}, {"Q8_0": ["m-Q8_0.gguf"], "UD-Q4": [tree[0]["path"], tree[1]["path"]]})   # UD-Q3 is incomplete

    def test_files_on_the_disk(self):
        e = dict(model=dict(repo="x/m"), files=[("Q4/a.gguf", 10, "a"), ("Q4/b.gguf", 10, "b"), ("Q4/c.gguf", 10, "c")]); d = os.path.join(self.dir, "models", "x--m", "Q4"); os.makedirs(d)
        for n, size in (("a.gguf", 10), ("b.gguf.part", 4)):
            with open(os.path.join(d, n), "wb") as f: f.write(b"x" * size)
        self.assertEqual(start.on_disk([e], self.dir), {"a": 10, "b": 4})

    def test_download_resumes_and_checks(self):
        data = os.urandom(3_000_000); sha = hashlib.sha256(data).hexdigest(); ranges = []
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                r = self.headers.get("Range"); ranges.append(r); n = int(r[6:-1]) if r else 0
                self.send_response(206 if r else 200); self.send_header("Content-Length", str(len(data) - n)); self.end_headers(); self.wfile.write(data[n:])
        with mock.patch("socket.getfqdn", return_value="localhost"): s = ThreadingHTTPServer(("127.0.0.1", 0), H)   # the name lookup is very slow on GitHub's Macs
        threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        url = f"http://127.0.0.1:{s.server_address[1]}/x"; p = os.path.join(self.dir, "m", "x.gguf"); os.makedirs(os.path.dirname(p))
        with open(p + ".part", "wb") as f: f.write(data[:1_000_000])
        with contextlib.redirect_stdout(io.StringIO()):
            start.download(url, p, len(data), sha); start.download(url, p, len(data), sha); self.assertEqual(ranges, ["bytes=1000000-"])
            with open(p, "rb") as f: self.assertEqual(f.read(), data)
            with self.assertRaisesRegex(RuntimeError, "checksum"): start.download(url, p + "2", len(data), "0" * 64)
            self.assertEqual(os.listdir(os.path.dirname(p)), ["x.gguf"]); start.download("http://127.0.0.1:9/never-used", p + "3", len(data), sha, [p]); self.assertTrue(os.path.exists(p + "3"))

    def test_unsafe_archives_are_refused(self):
        t = os.path.join(self.dir, "a.tar.gz"); z = os.path.join(self.dir, "a.zip"); out = os.path.join(self.dir, "out"); os.makedirs(out)
        with tarfile.open(t, "w:gz") as f: i = tarfile.TarInfo("../evil"); i.size = 1; f.addfile(i, io.BytesIO(b"x"))
        with zipfile.ZipFile(z, "w") as f: f.writestr("../evil", "x")
        for a in (t, z):
            with self.assertRaisesRegex(RuntimeError, "unsafe"): start.unpack(a, out)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "evil")))

class Problems(unittest.TestCase):
    def test_command_finds_far_libraries(self):
        server = os.path.abspath(os.path.join("e", "bin", "llama-server")); near = os.path.dirname(server); far = os.path.abspath(os.path.join("e", "cudart"))
        with mock.patch.object(start.sys, "platform", "linux"):
            self.assertEqual(start.library_prefix(server, os.pathsep.join([far, near])), ["env", "LD_LIBRARY_PATH=" + far])
            self.assertEqual(start.library_prefix(server, near), []); self.assertEqual(start.library_prefix(server, None), [])
        with mock.patch.object(start.sys, "platform", "win32"): self.assertEqual(start.library_prefix(server, far), [])

    def test_memory_errors_are_recognised(self):
        d = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, d, True); p = os.path.join(d, "x.log")
        for text, memory in (("ggml-cuda.cu:117: CUDA error\n0.01 E CUDA error: the resource allocation failed\n", True), ("E CUDA error: out of memory", True), ("error: unknown model architecture: 'x'", False)):
            with open(p, "w") as f: f.write(text)
            with mock.patch.object(start.bench, "LOG", p): self.assertEqual(bool(re.search(start.MEMORY_ERROR, "did not start: " + start.bench.log_error(), re.I)), memory, text)

    def test_missing_sandbox_is_noticed(self):
        def check(system, found, works):
            with mock.patch.object(shutil, "which", lambda t: t if t in found else None), mock.patch.object(start.sandbox, "_run", lambda *a: (works, "")), mock.patch.object(start.subprocess, "run", return_value=mock.Mock(returncode=0 if works else 1)): return start.sandbox_problem(system)
        self.assertIn("install Docker Desktop", check("win", [], False)); self.assertIn("bwrap", check("linux", [], False)); self.assertIn("docker is installed but not working", check("win", ["docker"], False)); self.assertIn("one of them", check("linux", ["bwrap", "podman"], False))
        for t in ("bwrap", "docker", "podman"): self.assertIsNone(check("linux", [t], True))
        with mock.patch.object(shutil, "which", lambda t: t if t == "docker" else None), mock.patch.object(start.subprocess, "run", return_value=mock.Mock(returncode=0, stdout="windows\n")):
            self.assertIn("switch it to Linux containers", start.sandbox_problem("win"))   # docker info works in that mode, but python:3-slim can't run

    def test_sandbox_is_kept_for_the_whole_run(self):
        """Every model's quality has to be out of the same points, even if Docker is started or stopped during a run."""
        def choose(done, now):   # done: model -> did its quality test include coding
            c = dict(models={m: {} for m in done}); out = io.StringIO()
            with mock.patch.object(start, "scores", lambda m: ({"code": [1, 10]} if done[m] else {"tools": [1, 18]}) if done[m] is not None else {}), mock.patch.object(start.sandbox, "tool", lambda: now), \
                 mock.patch.object(start, "sandbox_problem", lambda s: "docker is installed but not working."), contextlib.redirect_stdout(out): return start.choose_sandbox(c, "config.json", "win"), out.getvalue()
        self.assertEqual(choose(dict(a=None, b=None), "docker")[0], "docker"); self.assertEqual(choose(dict(a=None), None), ("none", "Checking the sandbox for the coding tasks. The first time, Docker or Podman downloads a small Python image.\nNote: the coding tasks will be skipped, because docker is installed but not working.\n"))
        self.assertEqual(choose(dict(a=True, b=None), "docker")[0], "docker"); self.assertEqual(choose(dict(a=True, b=False), None)[0], "none")   # results from before this rule: nothing to keep
        r, said = choose(dict(a=False, b=None), "docker"); self.assertEqual(r, "none"); self.assertIn("skipped for every model, because a was tested without them", said)
        self.assertNotIn(start.sandbox.ALLOW, said)
        r, said = choose(dict(a=False, b=None), start.sandbox.UNSAFE); self.assertEqual(r, "none"); self.assertIn(f"{start.sandbox.ALLOW} set to 1", said)   # bench.py has no flag for it
        with self.assertRaises(SystemExit) as e: choose(dict(a=True, b=None), None)
        self.assertIn("ran for a, but now docker is installed but not working.", str(e.exception.code))
        tool = start.sandbox.tool; self.addCleanup(tool.cache_clear)
        for want, works, result in (("none", True, None), ("docker", True, "docker")):
            tool.cache_clear()
            with mock.patch.dict(os.environ, LLMBENCH_SANDBOX=want), mock.patch.object(shutil, "which", lambda t: t), mock.patch.object(start.sandbox, "_run", lambda *a: (works, "")): self.assertEqual(tool(), result)
        tool.cache_clear()
        with mock.patch.dict(os.environ, LLMBENCH_SANDBOX="docker"), mock.patch.object(shutil, "which", lambda t: t), mock.patch.object(start.sandbox, "_run", lambda *a: (False, "")), self.assertRaises(RuntimeError): tool()

    def test_unsafe_local_is_only_used_when_allowed(self):
        """Running model-written code with no sandbox is never picked on its own, and a real sandbox still wins when it is allowed."""
        tool = start.sandbox.tool; self.addCleanup(tool.cache_clear); U = start.sandbox.UNSAFE
        def pick(found, env, works=lambda t: True):
            tool.cache_clear(); tried = []
            def run(t, *a): tried.append(t); return works(t), ""
            with mock.patch.dict(os.environ, env, clear=False), mock.patch.object(shutil, "which", lambda t: t if t in found else None), mock.patch.object(start.sandbox, "_run", run), \
                 contextlib.redirect_stderr(io.StringIO()) as err:
                for k in ("LLMBENCH_SANDBOX", start.sandbox.ALLOW):
                    if k not in env: os.environ.pop(k, None)
                return tool(), tried, err.getvalue()
        r, tried, _ = pick([], {}); self.assertIsNone(r); self.assertNotIn(U, tried)
        r, tried, _ = pick(["docker"], {}, lambda t: False); self.assertIsNone(r); self.assertNotIn(U, tried)
        r, _, err = pick([], {start.sandbox.ALLOW: "1"}); self.assertEqual(r, U); self.assertIn("WARNING: no sandbox", err)
        self.assertEqual(pick(["bwrap"], {start.sandbox.ALLOW: "1"})[0], "bwrap")
        r, tried, _ = pick(["docker"], {start.sandbox.ALLOW: "1"}, lambda t: t == U); self.assertEqual((r, tried), (U, ["docker", U]))   # only once Docker fails
        self.assertEqual(pick([], {start.sandbox.ALLOW: "0"})[0], None)
        self.assertEqual(pick(["bwrap"], {"LLMBENCH_SANDBOX": U})[:2], (U, [U]))   # start.py pinned it for the whole run
        with self.assertRaises(RuntimeError): pick([], {"LLMBENCH_SANDBOX": U}, lambda t: False)

    def test_unsafe_local_flag(self):
        with mock.patch.object(shutil, "which", lambda t: None), mock.patch.dict(os.environ, clear=False):
            os.environ.pop(start.sandbox.ALLOW, None); os.environ.pop("LLMBENCH_SANDBOX", None)
            self.assertIn("--unsafe-local-code", start.sandbox_problem("win"))
            os.environ[start.sandbox.ALLOW] = "1"; self.assertIsNone(start.sandbox_problem("win"))
        with mock.patch.dict(os.environ, clear=False), mock.patch.object(start, "full_report", lambda *a: None), mock.patch.object(start.os.path, "exists", lambda p: False):
            os.environ.pop(start.sandbox.ALLOW, None)
            with self.assertRaises(SystemExit): start.main(["--report", "--unsafe-local-code"])   # no results: stops, but the flag is read first
            self.assertEqual(os.environ.get(start.sandbox.ALLOW), "1")

    def test_waits_are_timed_with_a_fine_clock(self):
        """time.time() can return the same value twice on Windows, which used to end in a division by zero."""
        lines = [b'data: {"choices": [{"delta": {"content": "hi"}}]}\n', b'data: {"choices": [], "usage": {"prompt_tokens": 5, "completion_tokens": 1}}\n']
        with mock.patch.object(start.bench, "http", lambda *a: contextlib.nullcontext(lines)), mock.patch.object(start.bench.time, "time", lambda: 1000.0): r = start.bench.stream("x", 5)
        self.assertGreater(r["first"], r["t0"])

def machine(total, gpu, write, read, layer=0, moved=0, layers=0, draft=1.3, used=150):
    """A made-up computer whose speeds and memory follow the pattern measured on real cards. Returns (Search, list of tried options)."""
    tried = []
    def measure(args):
        tried.append(args); o = dict(zip(args[::2], args[1::2])); n = int(o.get("--n-cpu-moe", moved)); c = int(o.get("--moe-cache-mib", 0)); ub = int(o.get("-ub", 256)); d = int(o.get("--spec-draft-n-max", 0))
        mib = gpu - (n - moved) * layer + c + (1200 if d else 0) + (ub - 256) // 4; bad = dict(seconds=math.inf, gpu=None, error="out of memory", memory=True)
        if used + mib > total: return bad
        cost = lambda n, c: 1 + .02 * n * (1 - min(1, 2 * c / (n * layer)) ** .5 if n and layer else 0)   # a cache of half the experts catches nearly every use
        w = write * cost(moved, 0) / cost(n, c) * ({1: .93, 2: 1, 3: .97}[d] * draft if d else 1)
        r = read * min(2, (ub / 256) ** .5) * (1 - .008 * (n - moved)) * (.85 if d else 1)
        return dict(seconds=tuning.seconds(r, w), gpu=used + mib, error=None, memory=False)
    return tuning.Search(measure, moved=moved, layers=layers, layer_mib=layer, mtp=True, limit=total - 300), tried

class Tuning(unittest.TestCase):
    def best(self, s): found = s.run(); self.assertTrue(found); a = found[0][0]; return dict(zip(a[::2], a[1::2]))
    def test_small_card(self):
        """Layers are in RAM already, so a cache and bigger reads help."""
        s, tried = machine(8192, 7500, 50, 460, layer=210, moved=28, layers=40); o = self.best(s)
        self.assertGreaterEqual(int(o["-ub"]), 1024); self.assertGreaterEqual(int(o["--moe-cache-mib"]), 512); self.assertLessEqual(len(tried), 24)
    def test_drafting_needs_room(self):
        """On the 12 GB card drafting only fits once more layers are in RAM, and moving those without drafting looks worse."""
        s, tried = machine(12288, 11500, 74, 1130, layer=210, moved=5, layers=40); o = self.best(s)
        self.assertEqual(o["--spec-draft-n-max"], "2"); self.assertGreater(int(o["--n-cpu-moe"]), 5); self.assertGreater(int(o["--moe-cache-mib"]), 0); self.assertLessEqual(len(tried), 24)
    def test_big_card(self):
        """Everything fits, so no layers are moved."""
        s, tried = machine(20480, 16000, 100, 1550, layer=400, layers=40); o = self.best(s); self.assertEqual(o["--spec-draft-n-max"], "2"); self.assertNotIn("--n-cpu-moe", o); self.assertGreaterEqual(int(o["-ub"]), 1024); self.assertLessEqual(len(tried), 12)
    def test_dense_model(self):
        s, tried = machine(12288, 11000, 40, 900); o = self.best(s); self.assertFalse({"--n-cpu-moe", "--moe-cache-mib"} & {x for t in tried for x in t}); self.assertIn("-ub", o)
    def test_never_fills_the_card(self):
        for used in (150, 1200):
            for size in range(7000, 12000, 500):
                s, _ = machine(12288, size, 70, 1000, layer=210, moved=5, layers=40, used=used)
                for _, r in s.run(): self.assertLessEqual(r["gpu"], max(s.limit, used + size))
    def test_nothing_helps(self):
        same = lambda args: dict(seconds=.02, gpu=5000, error=None, memory=False); self.assertEqual(tuning.Search(same, mtp=True, limit=12000).run(), [])
        self.assertEqual(tuning.Search(lambda a: dict(seconds=math.inf, gpu=None, error="broken", memory=False)).run(), [])
    def test_options_replace_earlier_ones(self):
        self.assertEqual(tuning.merge(["--min-p", "0", "--n-cpu-moe", "5"], ["-ub", "1024", "--n-cpu-moe", "12"]), ["--min-p", "0", "-ub", "1024", "--n-cpu-moe", "12"])
    def test_reads_model_files(self):
        s = lambda t: struct.pack("<Q", len(t)) + t.encode(); tensor = lambda n: s(n) + struct.pack("<I2QIQ", 2, 8, 8, 0, 0); d = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, d, True)
        keys = s("a.name") + struct.pack("<I", 8) + s("x") + s("a.layers") + struct.pack("<II", 4, 3) + s("a.words") + struct.pack("<IIQ", 9, 8, 2) + s("one") + s("two") + s("a.numbers") + struct.pack("<IIQ3f", 9, 6, 3, 1, 2, 3)
        for names, want in ((["blk.0.attn.weight", "blk.1.nextn.eh_proj.weight"], True), (["blk.0.attn.weight"], False)):
            p = os.path.join(d, "m.gguf")
            with open(p, "wb") as f: f.write(b"GGUF" + struct.pack("<IQQ", 3, len(names), 4) + keys + b"".join(map(tensor, names)))
            self.assertEqual(tuning.has_mtp([p]), want)
        open(p, "w").close(); self.assertFalse(tuning.has_mtp([p, p + "x"]))

class CheckingSettings(unittest.TestCase):
    """What happens after the search: tests of the tuned model, and the order of close models."""
    ROW = dict(error=None, passed={1}, quality=46, quality_runs=1, seconds=1)
    def check(self, *after):
        """`after`: what the tuned model's results look like each time they are read."""
        rows = list(after); ran = []; c = dict(models=dict(m=dict(path="x", args=["--min-p", "0"])), tuning=dict(checked={})); last = {}
        def summary(m):
            if m == "m": return dict(self.ROW, quality_runs=1 + ran.count(("quality", "m")))
            if rows: last.update(dict(self.ROW, seconds=.8), **rows.pop(0))
            return dict(last)
        with mock.patch.multiple(start, summary=summary, history=dict, write_config=mock.Mock(), run_bench=lambda config, t, *m, redo=False: ran.append((t, *m))), mock.patch.dict(start.bench.CFG), contextlib.redirect_stdout(io.StringIO()):
            new, bad = start.check_settings(c, "config", "m", ["-ub", "512"])
        self.assertEqual((new, c["models"][new]["args"]), ("m-tuned", ["--min-p", "0", "-ub", "512"])); return bad, ran
    def test_good(self): bad, ran = self.check({}); self.assertIsNone(bad); self.assertEqual(ran, [("long", "m-tuned"), ("all", "m-tuned")])
    def test_crash(self): bad, ran = self.check(dict(error="server crashed: out of memory")); self.assertIn("crashed", bad); self.assertEqual(len(ran), 1)
    def test_misses_codes(self): self.assertIn("missed codes", self.check(dict(passed=set()))[0])
    def test_slower_in_a_full_chat(self): self.assertIn("isn't faster", self.check(dict(seconds=1.1))[0])
    def test_lower_quality_is_tested_again(self):
        low = dict(quality=40); bad, ran = self.check({}, low, low, low); self.assertIn("quality is lower", bad); self.assertEqual(ran[2:], [("quality", "m"), ("quality", "m-tuned")])
        self.assertIsNone(self.check({}, low, low, dict(quality=45))[0])

    def test_close_models(self):
        row = lambda n, **k: dict(dict(name=n, context=9, right=12, fixed=1, quality=46, write=50, seconds=1, runs=1), **k); ran = []
        def pick(*rows):
            ran.clear()
            with mock.patch.multiple(start, recommend=lambda c: list(rows), summary=lambda m: next(r for r in rows if r["name"] == m), run_bench=lambda config, t, m, redo: ran.append((t, m))), contextlib.redirect_stdout(io.StringIO()): return start.pick({}, "config")["name"]
        self.assertEqual(pick(row("a"), row("b", quality=40)), "a"); self.assertEqual(ran, []); self.assertEqual(pick(row("a"), row("b", quality=45, seconds=.7)), "b"); self.assertEqual(ran, [(t, m) for m in "ab" for t in ("agent", "quality")])
        self.assertEqual(pick(row("a", runs=2), row("b", quality=45, seconds=.99, runs=2)), "a"); self.assertEqual(ran, [])

class WholeRun(unittest.TestCase):
    """Goes from detection to the recommendation with a fake server. The first model can't start, so a reserve has to step in."""
    def test_whole_run(self):
        d = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, d, True); b = os.path.join(d, "bench")
        shutil.copytree(os.path.join(ROOT, "bench"), b, ignore=shutil.ignore_patterns("results", "config*.json", "__pycache__")); shutil.copy(os.path.join(ROOT, "bench", "config.example.json"), b)
        bad = model("bad", "a", {"Q4_K_M": .001}, args=["--not-a-flag"]); good = [model(n, n, {"Q4_K_M": .001}) for n in ("one", "two", "three")]; models = dict((m["name"], (m, f)) for m, f in [bad, *good])
        hw = dict(os="linux", arch="x64", threads=4, ram=8000, ram_free=6000, gpus=[], notes=[])
        def fake_download(url, path, size, sha, same=()):
            os.makedirs(os.path.dirname(path), exist_ok=True); open(path, "w").close()
        out = io.StringIO(); out.reconfigure = lambda **k: None; real = start.settings
        def small(*a):   # shorter tests
            c = real(*a); c.update(start_timeout=30, request_timeout=60); return c
        server = [sys.executable, os.path.join(ROOT, "tests", "fake_server.py")]
        with mock.patch.object(shutil, "disk_usage", lambda p: mock.Mock(free=100 * GB)), mock.patch.multiple(start, slower=lambda *a: False, BENCH=b, CONTEXTS=[16384], detect=lambda: dict(hw), catalog=lambda: [m for m, _ in models.values()], model_files=lambda m: models[m["name"]][1],
                                 download=fake_download, get_engine=lambda *a: (server, "", 0), settings=small), mock.patch.object(start.bench, "OUT", os.path.join(b, "results")), contextlib.redirect_stdout(out):
            argv = ["--yes", "--count", "2", "--folder", os.path.join(d, "llm")]
            self.assertEqual(start.main(argv), 0, out.getvalue()); first = out.getvalue(); self.assertEqual(start.main(argv), 0)
        with open(os.path.join(b, "config.json")) as f: c = json.load(f)
        T = c["tuning"]; self.assertIn(T["model"], ["one-q4_k_m", "two-q4_k_m"]); self.assertEqual(T["best"], T["model"] + "-tuned"); self.assertEqual(list(c["models"]), ["one-q4_k_m", "two-q4_k_m", T["best"]])
        self.assertEqual(c["models"][T["best"]]["args"], ["-t", "4"]); self.assertIn("are close, so their agent and quality tests are repeated", first); self.assertIn(f"use {T['best']}", first); self.assertRegex(first, r"-t 4 .*--port 8080")
        with open(os.path.join(b, "results", "results.jsonl")) as f: R = [(r["model"], r["test"], r["setup"]) for r in map(json.loads, f)]
        runs = lambda m, t: sum(r[:2] == (m, t) for r in R); self.assertEqual([runs("one-q4_k_m", t) for t in ("long", "agent", "quality")], [2, 2, 4]); self.assertEqual([runs(T["best"], t) for t in ("long", "agent", "quality")], [2, 1, 2])
        self.assertEqual(runs(T["model"], "tune"), 3)   # so running it again repeated nothing
        self.assertIn("invalid argument", first); self.assertIn("Best model here: ", first); self.assertIn("--port 8080", first)
        for t in (first, out.getvalue()[len(first):]): self.assertIn("Turn off automatic sleep", t)
        self.assertIn("Continuing with the models chosen earlier", out.getvalue()[len(first):]); self.assertTrue(os.path.exists(os.path.join(b, "results", "REPORT.md")))
        with open(os.path.join(b, "results", "FULL-REPORT.md"), encoding="utf-8") as f: full = f.read()
        for h in ("## This computer", "## Which model won", "## How the winner was tuned", "## Final command", "## Settings used for each model", "## Abliterated version", "## Failures, warnings and skipped tests", "### Summary", "### Tuning"): self.assertIn(h, full)
        self.assertIn(f"`-t 4` ({T['best']}): kept", full); self.assertIn("Before and after, on every test", full); self.assertIn("Not tested. This step is optional", full)
        c["models"][T["model"] + "-abliterated"] = dict(c["models"][T["best"]]); start.write_config(c, os.path.join(b, "config.json"))   # as PROMPT.md step 7 adds it
        self.assertNotIn(T["model"] + "-abliterated", start.untuned(c))
        with mock.patch.multiple(start, BENCH=b, detect=lambda: dict(hw)), mock.patch.object(start.bench, "OUT", os.path.join(b, "results")), contextlib.redirect_stdout(out):
            start.run_bench(os.path.join(b, "config.json"), "long", T["model"] + "-abliterated"); self.assertEqual(start.main(["--report"]), 0)
        with open(os.path.join(b, "results", "FULL-REPORT.md"), encoding="utf-8") as f: full = f.read()
        self.assertIn(f"{T['model']}-abliterated against {T['best']}:", full); self.assertIn("Refusals: not checked", full); self.assertIn("abliterated, added by hand", full)

    def test_busy_card(self):
        """A card filled by another program must not turn into a CPU plan, and nothing may be downloaded."""
        hw = lambda: dict(os="linux", arch="x64", threads=16, ram=32000, ram_free=26000, gpus=[card(12288, 11562)], notes=[]); out = io.StringIO(); out.reconfigure = lambda **k: None
        never = mock.Mock(side_effect=AssertionError("must not download")); empty = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, empty, True); files = {m["name"]: f for m, f in MODELS}
        shutil.copy(os.path.join(ROOT, "bench", "config.example.json"), empty)
        with mock.patch.object(shutil, "disk_usage", lambda p: mock.Mock(free=500 * GB)), mock.patch.multiple(start, BENCH=empty, detect=hw, catalog=lambda: [m for m, _ in MODELS], model_files=lambda m: files[m["name"]],
                                 gpu_programs=lambda: ["llama-server (11554 MiB)"], download=never, get_engine=never), contextlib.redirect_stdout(out):
            self.assertEqual(start.main(["--plan"]), 0)
            with self.assertRaisesRegex(SystemExit, "Close them"): start.main(["--yes"])
        t = out.getvalue(); self.assertIn("0.7 GB free", t); self.assertIn("llama-server (11554 MiB)", t); self.assertIn("run on the graphics card", t); self.assertNotIn("run on the CPU", t)
        self.assertEqual(start.busy_cards(dict(gpus=[card(12288, 900), card(0, 0, "intel", True)])), [])

    def test_report_leaves_out_personal_details(self):
        home = os.path.expanduser("~"); host = start.socket.gethostname().split(".")[0]
        t = start.scrub(f"{home}/models/a.gguf on {host} at 192.168.1.20:8080, 127.0.0.1:8080, log 0.01.189.097 E, version 1.1.1, key hf_{'x' * 30}")
        self.assertNotIn(home, t); self.assertIn("~/models/a.gguf", t); self.assertIn("ADDRESS:8080", t); self.assertIn("127.0.0.1:8080", t); self.assertIn("0.01.189.097", t); self.assertIn("1.1.1", t); self.assertIn("key KEY", t)
        if len(host) > 2 and host.lower() != "localhost": self.assertNotIn(host, t)
        user = __import__("getpass").getuser(); self.assertEqual(start.scrub(f"/mnt/{user}/x"), "/mnt/USER/x")

    def test_report_needs_results(self):
        empty = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, empty, True)
        with mock.patch.object(start, "BENCH", empty), self.assertRaisesRegex(SystemExit, "no results"): start.main(["--report"])

    def test_nothing_happens_without_consent(self):
        with mock.patch.object(sys, "stdin", io.StringIO("")), contextlib.redirect_stdout(io.StringIO()): self.assertFalse(start.ask("?", False)); self.assertTrue(start.ask("?", True))

if __name__ == "__main__": unittest.main()
