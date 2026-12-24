"""54 tasks with answers that are checked automatically: coding, tools, reasoning, instructions, long document."""
import json, re, time, threading
from concurrent.futures import ThreadPoolExecutor
from tasks_code import C
from tasks_tools import T, TOOLS, Env
from tasks_text import R, I, rcheck, longdoc
import sandbox

def code_body(p, tests):
    def b(ask, st):
        t = ask([{"role": "user", "content": p}]).get("content") or ""
        m = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", t, re.S)
        if not m: return False, t
        ok, e = sandbox.run(max(m, key=len) + "\n" + tests)
        return ok, t + ("\n### TEST: " + e if not ok else "")
    return b

def tool_body(u, check):
    def b(ask, st):
        env = Env()
        ms = [{"role": "system", "content": "You are a helpful assistant with tools. Today is Sunday 13 December 2026. Use tools when needed, then answer briefly."},
              {"role": "user", "content": u}]
        for _ in range(16):
            m = ask(ms, tools=TOOLS); tc = m.get("tool_calls") or []
            if not tc:
                t = m.get("content") or ""
                return check(env, t), t + "\n### CALLS: " + json.dumps(env.calls)
            ms.append({k: v for k, v in m.items() if v is not None})
            for c in tc:
                st["calls"] += 1
                try: r = env.call(c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
                except ValueError: r = {"error": "arguments were not valid JSON"}
                ms.append({"role": "tool", "tool_call_id": c.get("id") or "x", "content": json.dumps(r)})
        return False, "too many turns ### CALLS: " + json.dumps(env.calls)
    return b

def text_body(p, check):
    def b(ask, st):
        t = ask([{"role": "user", "content": p}]).get("content") or ""
        return check(t), t
    return b

def run(chat, save, lanes, long_tokens=None):
    """chat(messages, **options) -> response dict; save(record) stores one answer.
    With long_tokens, asks about one long document instead of running the short tasks."""
    jobs = []
    if long_tokens:
        d, qs = longdoc(long_tokens)
        for i, q, v in qs: jobs.append(("long", i, text_body("Maintenance log:\n\n" + d + "\n\nQuestion: " + q, lambda t, v=v: rcheck(t, v))))
    else:
        if sandbox.tool():
            for i, p, t, _ in C: jobs.append(("code", i, code_body(p, t)))
        for i, u, c in T: jobs.append(("tools", i, tool_body(u, c)))
        for i, q, v in R: jobs.append(("reason", i, text_body(q, lambda t, v=v: rcheck(t, v))))
        for i, q, c in I: jobs.append(("instruct", i, text_body(q, c)))
    lock = threading.Lock()
    def one(job):
        cat, i, body = job; t0 = time.time(); st = dict(tok=0, fin="", calls=0)
        def ask(m, **k):
            d = chat(m, seed=1000 + len(i), max_tokens=14000, **k); c = d["choices"][0]
            st["tok"] += d["usage"]["completion_tokens"]; st["fin"] = c["finish_reason"]
            return c["message"]
        try: (ok, text), err = body(ask, st), ""
        except Exception as e: ok, text, err = False, "", f"{type(e).__name__}: {e}"[:300]
        r = dict(cat=cat, id=i, ok=bool(ok), sec=round(time.time() - t0, 1), **st, err=err, text=(text or "")[-3000:])
        with lock: save(r)
        return r
    with ThreadPoolExecutor(lanes) as ex: res = list(ex.map(one, jobs))
    score = {}
    for r in res:
        s = score.setdefault(r["cat"], [0, 0]); s[0] += r["ok"]; s[1] += 1
    return dict(score=score, cut_off=sum(r["fin"] == "length" for r in res), errors=sum(bool(r["err"]) for r in res),
                failed=[f"{r['cat']}/{r['id']}" for r in res if not r["ok"]], **({"sandbox": sandbox.tool()} if "code" in score else {}))

def selftest():
    """Checks the coding tasks against their own reference solutions."""
    return [i for i, _, t, ref in C if not sandbox.run(ref + "\n" + t)[0]]
