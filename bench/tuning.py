"""Looks for the fastest settings for one model on this computer. start.py uses it; `measure` runs the real speed test.
The order follows what worked on real 8, 12 and 20 GB cards: bigger reads, then experts in RAM with a cache on the card, then drafting."""
import math, struct

MIX = 5              # tokens read for every token written. Writing speed alone would favour settings that make long prompts slow
BETTER = .98         # a setup has to save 2% of the time to replace a simpler one, because speeds vary a little between runs
WORTH_IT = .97       # and 3% compared with the untuned model to be worth using at all
DRAFT_MIB = 1300     # GPU memory drafting needs at 128K. Measured: 800 to 1250
STEP = 256           # cache sizes are rounded down to this many MiB

def seconds(read, *write):
    """Time to read MIX tokens and write one, averaged over several kinds of writing."""
    return MIX / read + sum(1 / w for w in write) / len(write) if read and all(write) and write else math.inf

def merge(base, extra):
    """Options of `base` and `extra` together. Where both set the same one, `extra` wins. Every option in `extra` takes one value."""
    new = set(extra[::2]); out = []; skip = False
    for x in base:
        if skip: skip = False
        elif x in new: skip = True
        else: out.append(x)
    return out + extra

def has_mtp(paths):
    """Whether a GGUF model has a built-in layer for drafting (MTP). Reads only the start of each file."""
    size = {0: 1, 1: 1, 2: 2, 3: 2, 4: 4, 5: 4, 6: 4, 7: 1, 10: 8, 11: 8, 12: 8}
    def look(f):
        num = lambda c, n: struct.unpack("<" + c, f.read(n))[0]; text = lambda: f.read(num("Q", 8))
        def skip(kind):
            if kind == 8: f.seek(num("Q", 8), 1)
            elif kind == 9:
                kind, n = num("I", 4), num("Q", 8)
                if kind in size: f.seek(size[kind] * n, 1)
                else:
                    for _ in range(n): skip(kind)
            else: f.seek(size[kind], 1)
        if f.read(4) != b"GGUF": return False
        f.seek(4, 1); tensors, keys = num("Q", 8), num("Q", 8)
        for _ in range(keys): text(); skip(num("I", 4))
        for _ in range(tensors):
            if b".nextn." in text(): return True
            f.seek(8 * num("I", 4) + 12, 1)
        return False
    for p in paths:
        try:
            with open(p, "rb") as f:
                if look(f): return True
        except (OSError, struct.error, KeyError): pass
    return False

class Search:
    """measure(args) tests the model with extra options and returns dict(seconds, gpu, error, memory); memory: whether the error is a lack of it.
    moved: layers whose experts are in RAM already; layers: how many could be; layer_mib: size of one layer's experts; limit: GPU memory that may be in use, or None."""
    def __init__(s, measure, moved=0, layers=0, layer_mib=0, mtp=False, limit=None, threads=(), gpu=True, context=131072):
        s.measure, s.moved, s.layers, s.layer_mib, s.mtp, s.limit, s.threads, s.gpu = measure, moved, layers, layer_mib, mtp, limit, threads, gpu
        s.draft = int(DRAFT_MIB * max(.5, context / 131072)); s.done = {}; s.best = dict(ub=0, moved=moved, cache=0, draft=0, threads=0)

    def args(s, x):
        a = ["-ub", str(x["ub"])] if x["ub"] else []
        if x["moved"] != s.moved: a += ["--n-cpu-moe", str(x["moved"])]
        if x["cache"]: a += ["--moe-cache-mib", str(x["cache"])]
        if x["draft"]: a += ["--spec-type", "draft-mtp", "--spec-draft-n-max", str(x["draft"]), "-ctkd", "q8_0", "-ctvd", "q8_0", "--spec-draft-n-ubatch", "32"]
        return a + (["-t", str(x["threads"])] if x["threads"] else [])

    def attempt(s, x):
        """Measures setup `x` and makes it the best one if it is clearly faster."""
        k = tuple(s.args(x))
        if k not in s.done:
            r = dict(s.measure(list(k)), setup=x); s.done[k] = r
            if not k and r.get("gpu") and s.limit: s.limit = max(s.limit, r["gpu"])   # what the untuned model already uses is fine
            if not r["error"] and s.limit and (r.get("gpu") or 0) > s.limit: r.update(error="leaves too little GPU memory free", memory=True)
            if not r["error"] and (not k or r["seconds"] < s.result()["seconds"] * BETTER): s.best = x
        return s.done[k]

    def result(s, x=None): return s.done[tuple(s.args(x or s.best))]
    def spare(s, x):
        g = s.result(x).get("gpu"); return s.limit - g - 100 if s.limit and g else 0
    def cache(s, n, x, need=0):
        """The largest cache that should fit with `n` layers' experts in RAM, judging by the memory that setup `x` used, while leaving `need` MiB for something else."""
        return max(0, int(min(x["cache"] + (n - x["moved"]) * s.layer_mib + s.spare(x) - need, n * s.layer_mib))) // STEP * STEP
    def attempt_cache(s, x):
        """Like attempt(), but with less cache if memory runs out."""
        r = s.attempt(x)
        if r["error"] and r["memory"] and x["cache"] >= 3 * STEP: r = s.attempt(dict(x, cache=x["cache"] - 2 * STEP))
        return r

    def run(s):
        """Returns the setups worth using as [(options, measurements)], fastest first."""
        base = s.attempt(s.best)
        if base["error"]: return []
        for t in s.threads: s.attempt(dict(s.best, threads=t))
        if s.gpu:
            for u in (512, 1024): s.attempt(dict(s.best, ub=u))
            if s.best["ub"] == 1024: s.attempt(dict(s.best, ub=2048))
            if s.moved and s.layers >= s.moved: s.experts()
        if s.mtp: s.drafting()
        if s.gpu and (s.best["cache"] or s.best["draft"]): s.bigger_reads()
        good = [(list(k), r) for k, r in s.done.items() if k and not r["error"] and r["seconds"] < base["seconds"] * WORTH_IT]
        return sorted(good, key=lambda g: g[1]["seconds"])

    def experts(s):
        """More layers' experts in RAM make room for a cache that keeps the busy ones on the card. Pointless if the model fits without that."""
        x = s.best; more = s.layers - s.moved
        for n in sorted({s.moved, s.moved + math.ceil(more / 3), s.moved + math.ceil(more * 2 / 3), s.layers}):
            c = s.cache(n, x)
            if c >= 2 * STEP: s.attempt_cache(dict(x, moved=n, cache=c))

    def drafting(s):
        x = s.best; y = None; r = dict(error="no room", memory=True)
        if not (s.gpu and s.limit) or s.spare(x) + x["cache"] >= 500:   # try it as it is, or with less cache
            y = dict(x, draft=2, cache=s.cache(x["moved"], x, s.draft) if x["cache"] else 0); r = s.attempt(y)
        if r["error"] and r["memory"] and s.layers > x["moved"] and s.layer_mib:   # make room by moving more experts, half of it for the cache that keeps them quick
            for need in (s.draft, s.draft * 1.5, s.draft * 2):
                n = min(s.layers, x["moved"] + math.ceil(2 * need / s.layer_mib)); c = s.cache(n, x, need)
                y = dict(x, draft=2, moved=n, cache=c); r = s.attempt(y)
                if not r["error"] or not r["memory"]: break
        elif r["error"] and r["memory"] and x["ub"] and not s.layers: y = dict(x, draft=2, ub=0); r = s.attempt(y)
        if r["error"]: return
        for n in (1, 3): s.attempt(dict(y, draft=n))
        x = s.best
        if x["draft"] and x["cache"]:   # use the memory that is left, then try a few more layers
            for n in (x["moved"], min(s.layers, x["moved"] + max(2, s.layers // 8))):
                c = s.cache(n, x)
                if c >= STEP: s.attempt(dict(x, moved=n, cache=c))

    def bigger_reads(s):
        """Layers in RAM make bigger reads matter more, and there may be room now."""
        while (x := s.best)["ub"] < 2048:
            u = max(x["ub"], 256) * 2; r = s.attempt(dict(x, ub=u))
            if r["error"] and r["memory"] and x["cache"] >= 3 * STEP: s.attempt(dict(x, ub=u, cache=x["cache"] - 2 * STEP))
            if s.best is x: return
