"""Runs the whole kit against a fake server. No model, GPU or extra packages needed:  python3 -m unittest discover tests -v"""
import json, os, shutil, socket, subprocess, sys, tempfile, time, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, os.path.join(ROOT, "bench"))
from unittest import mock
import bench, quality, sandbox, tasks_tools
from tasks_text import rcheck

class Kit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.mkdtemp(prefix="kit-test-"); cls.bench = os.path.join(cls.dir, "bench")
        shutil.copytree(os.path.join(ROOT, "bench"), cls.bench, ignore=shutil.ignore_patterns("results", "config.json", "__pycache__"))
        model = os.path.join(cls.dir, "fake.gguf"); open(model, "w").close()
        with socket.socket() as s: s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
        with open(os.path.join(cls.bench, "config.example.json")) as f: c = json.load(f)
        c.update(server=[sys.executable, os.path.join(ROOT, "tests", "fake_server.py")], port=port, start_timeout=30, request_timeout=60,
                 models={"good": {"path": model, "args": []}, "broken": {"path": model, "args": ["--not-a-flag"]}}, contexts=[4096, 8192],
                 lanes=[[4, 2048, 128]], agent={"files": 3, "job_tokens": 6000, "context": 16384, "time_limit": 60},
                 quality={"lanes": 4, "context_per_lane": 16384, "long_context": 32768, "long_document_tokens": 6000},
                 tune={"context": 8192, "variants": [[], ["--not-a-flag"]]})
        with open(os.path.join(cls.bench, "config.json"), "w") as f: json.dump(c, f)
        cls.check = cls.run_bench("check"); cls.tune = cls.run_bench("tune", "--models", "good"); cls.all = cls.run_bench("all")
        cls.results = {}
        with open(os.path.join(cls.bench, "results", "results.jsonl"), encoding="utf-8") as f:
            for l in f: r = json.loads(l); cls.results[r["model"], r["test"], r["setup"]] = r

    @classmethod
    def tearDownClass(cls): shutil.rmtree(cls.dir, ignore_errors=True)

    @classmethod
    def run_bench(cls, *a): return subprocess.run([sys.executable, "bench.py", *a], cwd=cls.bench, capture_output=True, text=True, timeout=600)

    def test_commands_succeed(self):
        for p in (self.check, self.tune, self.all): self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_long_chat_finds_codes(self):
        for c in (4096, 8192): self.assertEqual(self.results["good", "long", c]["codes"], 3)

    def test_lanes(self):
        r = self.results["good", "lanes", "4x2048"]; self.assertEqual((r["short"]["fails"], r["full"]["fails"]), (0, 0))

    def test_agent(self):
        r = self.results["good", "agent", "3 files, 6000 tokens"]; self.assertTrue(r["bug_fixed"]); self.assertEqual(r["right"], 3)

    def test_quality(self):
        s = self.results["good", "quality", "short"]; self.assertEqual(s["errors"], 0); self.assertNotIn("tools/timer", s["failed"]); self.assertNotIn("reason/date", s["failed"])
        self.assertIn("reason/digits", s["failed"]); self.assertEqual(self.results["good", "quality", "long"]["score"]["long"], [1, 6])

    def test_failed_start_is_reported(self):
        for k in (("broken", "long", 4096), ("good", "tune", "--not-a-flag")): self.assertIn("invalid argument", self.results[k]["error"])

    def test_finished_tests_are_skipped(self):
        p = self.run_bench("all"); self.assertEqual(p.returncode, 0); self.assertNotIn("==", p.stdout)

    def test_report(self):
        with open(os.path.join(self.bench, "results", "REPORT.md"), encoding="utf-8") as f: t = f.read()
        for x in ("## Summary", "3 of 3 in", "| 8192 |", "invalid argument"): self.assertIn(x, t)

    def test_memory_is_recorded(self):
        self.assertGreater(self.results["good", "long", 8192]["ram_mib"], 0)

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_counters(self):
        m = bench.win_memory(os.getpid()); print(m); self.assertGreater(m["ram"], 0); self.assertEqual(set(m), {"ram", "own", "shared", "card"})
        o = subprocess.run(["powershell", "-NoProfile", "-Command", "foreach ($n in 'GPUProcessMemory','GPUAdapterMemory') { (Get-CimClass ('Win32_PerfFormattedData_GPUPerformanceCounters_'+$n)).CimClassProperties.Name }"],
                           capture_output=True, text=True); print(o.stdout.split(), o.stderr[:300])

    @unittest.skipUnless(os.name == "nt", "Windows only")
    def test_windows_fallback(self):
        with mock.patch.object(bench, "WIN_SCRIPTS", [bench.WIN_COUNTERS]): m = bench.win_memory(os.getpid())
        print(m); self.assertGreater(m["ram"], 0); self.assertEqual(set(m), {"ram", "own", "shared", "card"})

    def test_windows_memory_falls_back(self):
        blank, full = '{"ram":9,"own":null,"shared":null,"card":null}', '{"ram":9,"own":5,"shared":1,"card":7}'
        for first, calls in ((blank, 3), ("", 3), (full, 2)):   # two readings: the script that works is remembered
            def run(cmd, **k): return subprocess.CompletedProcess(cmd, 0, first if "Win32_" in cmd[-1] else full)
            with mock.patch.object(bench, "WIN_SCRIPTS", [bench.WIN_MEMORY, bench.WIN_COUNTERS]), mock.patch.object(bench.subprocess, "run", side_effect=run) as r:
                for _ in range(2): self.assertEqual(bench.win_memory(1), {"ram": 9, "own": 5, "shared": 1, "card": 7})
                self.assertEqual(r.call_count, calls)

    def test_spill_warning(self):
        self.assertIn("doesn't fit", bench.spill_note(11000, 3000, [])); self.assertIn("on purpose", bench.spill_note(11000, 3000, ["--n-cpu-moe", "12"]))
        for own, shared in ((11000, 200), (300, 9000), (None, None), (11000, None)): self.assertIsNone(bench.spill_note(own, shared, []))

    def test_exact_fahrenheit_is_accepted(self):
        check = next(c for i, _, c in tasks_tools.T if i == "weather3"); e = tasks_tools.Env()
        for c in ("Oslo", "Cairo", "Lima"): e.call("get_weather", {"city": c, "unit": "celsius"})
        for t, ok in (("Lima, 75.2 °F", True), ("Lima, about 75°F", True), ("Lima, 24 °C", False), ("Cairo, 75 °F", False)): self.assertEqual(bool(check(e, t)), ok, t)

    def test_answer_formats(self):
        for t in ("ANSWER: 250", "ANSWER: **250**", "ANSWER: 250 euros", r"so \boxed{250}"): self.assertTrue(rcheck(t, "250"), t)
        for t in ("ANSWER: 25", "250", r"\boxed{25}", r"ANSWER: 3 \boxed{250}"): self.assertFalse(rcheck(t, "250"), t)

    def test_sandbox(self):
        if sandbox.tool() in (None, sandbox.UNSAFE): self.skipTest("no sandbox here")
        self.assertEqual(quality.selftest(), [])
        self.assertFalse(sandbox.run("import socket; socket.create_connection(('1.1.1.1', 53), 3)")[0])
        self.assertFalse(sandbox.run(f"import os; assert os.path.exists({ROOT!r})")[0])

    def test_unsafe_local_limits(self):
        """No sandbox, but no secrets in its environment, its limits, and nothing it started is left running."""
        run = lambda code, timeout=20: sandbox._run(sandbox.UNSAFE, code, timeout)
        self.assertEqual("memory" in sandbox.WARNING, sys.platform.startswith("linux"))   # the warning only promises limits that are set
        ok, out = run("print('ok')"); self.assertEqual((ok, out.strip()), (True, "ok"))   # Windows ends the line with \r\n
        with mock.patch.dict(os.environ, LLMBENCH_TEST_SECRET="hunter2"):
            ok, out = run("import os, sys; print(sorted(os.environ), os.path.samefile(os.getcwd(), os.environ['HOME']), sys.flags.isolated)")
        self.assertTrue(ok, out); self.assertNotIn("LLMBENCH_TEST_SECRET", out); self.assertTrue(out.strip().endswith("True 1"), out)
        self.assertFalse(run("raise SystemExit(3)")[0])
        if os.name != "nt":
            self.assertFalse(run("open('big', 'wb').write(b'x' * 60_000_000)")[0])   # file size limit
            if sys.platform.startswith("linux"): self.assertFalse(run("x = bytearray(3_000_000_000)")[0])   # memory limit
        d = tempfile.mkdtemp(prefix="kit-test-"); self.addCleanup(shutil.rmtree, d, True); pid = os.path.join(d, "pid")
        child = f"import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); open({pid!r}, 'w').write(str(p.pid)); "
        for code, timeout in ((child + "time.sleep(60)", 3), (child, 20)):   # killed at the timeout, and left behind by a run that ended
            self.assertEqual(run(code, timeout)[0], timeout == 20)
            with open(pid) as f: n = int(f.read())
            for _ in range(50):
                if not alive(n): break
                time.sleep(.1)
            self.assertFalse(alive(n), code)

def alive(pid):
    if os.name == "nt": return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    try:
        with open(f"/proc/{pid}/stat") as f: return f.read().rsplit(")", 1)[1].split()[0] != "Z"   # a zombie has already ended
    except OSError: return True   # no /proc (macOS), and os.kill found it

if __name__ == "__main__": unittest.main()
