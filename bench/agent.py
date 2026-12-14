"""Two agent jobs on made-up files held in memory: fix a bug, and read many log files in one long chat.
Nothing on your disk is read or changed."""
import json, random, re, time

def fn(n, d, *req):
    return {"type": "function", "function": {"name": n, "description": d, "parameters": {"type": "object",
            "properties": {k: {"type": "string"} for k in req}, "required": list(req)}}}
TOOLS = [fn("list_files", "List the files in the folder."),
         fn("read_file", "Read one whole text file.", "path"),
         fn("replace_in_file", "Replace old_text, which must occur exactly once in the file, with new_text.", "path", "old_text", "new_text")]
SYSTEM = "You are an agent working in a folder through tools. Use the tools to do the job, then report the result."

def call(fs, n, a):
    if n == "list_files": return "\n".join(sorted(fs))
    p = str(a.get("path", "")).split("/")[-1]
    if p not in fs: return f"error: no file named {p}"
    if n == "read_file": return fs[p]
    if n == "replace_in_file":
        o = a.get("old_text") or ""
        if not o or fs[p].count(o) != 1: return f"error: old_text occurs {fs[p].count(o) if o else 0} times, it must occur once"
        fs[p] = fs[p].replace(o, a.get("new_text") or ""); return "ok"
    return f"error: unknown tool {n}"

def job(chat, fs, task, steps, limit):
    ms = [{"role": "system", "content": SYSTEM}, {"role": "user", "content": task}]; t0 = time.time(); peak = 0; calls = 0
    def end(text, why): return dict(text=text, end=why, sec=round(time.time() - t0), steps=step, calls=calls, peak_tokens=peak)
    for step in range(1, steps + 1):
        if time.time() - t0 > limit: return end("", "time limit")
        try: d = chat(ms, tools=TOOLS, max_tokens=6000)
        except Exception as e: return end("", f"{type(e).__name__}: {e}"[:200])
        peak = max(peak, d["usage"]["total_tokens"]); m = d["choices"][0]["message"]; tc = m.get("tool_calls") or []
        if not tc: return end(m.get("content") or "", d["choices"][0]["finish_reason"])
        ms.append({"role": "assistant", "content": m.get("content") or "", "tool_calls": tc})
        for c in tc:
            calls += 1
            try: r = call(fs, c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
            except (ValueError, AttributeError): r = "error: arguments were not a valid JSON object"
            ms.append({"role": "tool", "tool_call_id": c.get("id") or "x", "content": r})
    return end("", "step limit")

def fix_files():
    fs = {}
    for i in (1, 2, 3):
        r = random.Random(i); s = [f"def f{j}(x): return x*{r.randint(1, 999)}" for j in range(60)]
        if i == 2: s[30] = "def total(items): return sum(items) - 1  # BUG"
        fs[f"mod{i}.py"] = "\n".join(s) + "\n"
    return fs

def fix(chat, limit):
    fs, want = fix_files(), fix_files(); want["mod2.py"] = want["mod2.py"].replace("sum(items) - 1  # BUG", "sum(items)")
    plain = lambda s: re.sub(r"\s+", "", re.sub(r"#.*", "", s))   # ignore spacing and comments
    r = job(chat, fs, "One of the files mod1.py, mod2.py and mod3.py has a function named total with a bug: it subtracts 1 from the sum. "
            "Find it, fix it in place, change nothing else, and tell me the file name.", 20, limit)
    return dict(r, ok=all(plain(fs[k]) == plain(want[k]) for k in want))

def read_files(count, lines):
    r = random.Random(7); fs, codes = {}, {}
    words = ("pump valve rotor gauge shift crew north south filter pressure drain coil relay sensor panel checked replaced stable noisy "
             "warm cold minor leak repaired logged tank inlet outlet motor belt").split()
    for i in range(1, count + 1):
        L = [f"{n:03d} " + " ".join(r.choice(words) for _ in range(16)) for n in range(1, lines + 1)]
        code = f"{r.choice(['AMBER', 'COBALT', 'TOPAZ', 'JADE', 'CORAL'])}-{r.randint(1000, 9999)}"
        L[r.randint(lines // 7, lines - 1)] += f" SITE_CODE={code}"; fs[f"site{i:02d}.log"] = "\n".join(L) + "\n"; codes[f"site{i:02d}"] = code
    return fs, codes

def read(chat, count_tokens, count, total_tokens, limit):
    per_line = count_tokens(read_files(1, 200)[0]["site01.log"]) / 200
    fs, codes = read_files(count, max(20, int(total_tokens / count / per_line)))
    r = job(chat, fs, f"There are {count} files here, site01.log to site{count:02d}.log. Read every file completely, one at a time, in order. "
            f"Each contains exactly one SITE_CODE=... value. After reading all {count}, reply with a list of all {count} file names and their codes.", count * 5, limit)
    right = sum(any(f in l and c in l for l in r["text"].splitlines()) for f, c in codes.items())
    return dict(r, right=right, count=count)
