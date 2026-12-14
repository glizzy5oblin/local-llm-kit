# (id, prompt, hidden tests, reference solution). Tests run in a sandbox after the model's code.
H="Write Python 3 code. Reply with one ```python code block containing the complete solution (standard library only, no example usage).\n\n"
C=[]
def add(i,p,t,r): C.append((i,H+p,t,r))
add("duration","`parse_duration(s)` converts strings like '1h30m15s', '45m', '2d4h' to seconds (int). Units d,h,m,s may each appear at most once and only in that order; each number is a non-negative integer. Raise ValueError for anything else, including empty strings, spaces, signs and wrong order.",
"""
assert parse_duration('1h30m15s')==5415; assert parse_duration('45m')==2700; assert parse_duration('2d4h')==187200; assert parse_duration('0s')==0; assert parse_duration('90m')==5400
for b in ['','5','m','1m1h','1h1h',' 1h','1h ','-1h','1.5h','1H','1h 2m','+1s','1h\\n']:
    try: parse_duration(b)
    except ValueError: continue
    raise AssertionError(b)
""","""
import re
def parse_duration(s):
    m=re.fullmatch(r'(?:([0-9]+)d)?(?:([0-9]+)h)?(?:([0-9]+)m)?(?:([0-9]+)s)?',s)
    if not s or not m: raise ValueError(s)
    return sum(int(x or 0)*k for x,k in zip(m.groups(),(86400,3600,60,1)))
""")
add("ttl_lru","Class `TTLCache(capacity, ttl, clock)`: `clock()` returns the current time as a float. `get(key)` returns the value or None; `put(key, value)` inserts or updates. An entry expires when clock() - time_of_last_put >= ttl. `get` refreshes recency but not expiry. When inserting a new key at capacity, first drop all expired entries; if still full, evict the least recently used entry (put and successful get both count as use). `len(cache)` is the number of unexpired entries.",
"""
t=[0.0]; c=TTLCache(2,10,lambda:t[0]); c.put('a',1); c.put('b',2); assert c.get('a')==1; c.put('c',3); assert c.get('b') is None; assert c.get('a')==1 and c.get('c')==3
t[0]=9.9; assert c.get('a')==1; t[0]=10; assert c.get('a') is None; assert len(c)==0
t[0]=20; c=TTLCache(2,10,lambda:t[0]); c.put('x',1); t[0]=25; c.put('y',2); c.get('x'); t[0]=31; c.put('z',3); assert c.get('y')==2 and c.get('z')==3 and c.get('x') is None
c=TTLCache(2,10,lambda:t[0]); c.put('a',1); c.put('b',2); c.put('a',5); c.put('c',3); assert c.get('b') is None and c.get('a')==5 and len(c)==2
t[0]=100; c=TTLCache(1,5,lambda:t[0]); c.put('k',None); assert len(c)==1; t[0]=104; c.put('k',7); t[0]=108; assert c.get('k')==7
""","""
from collections import OrderedDict
class TTLCache:
    def __init__(s,n,ttl,clock): s.n,s.ttl,s.c,s.d=n,ttl,clock,OrderedDict()
    def _p(s):
        now=s.c()
        for k in [k for k,(v,t) in s.d.items() if now-t>=s.ttl]: del s.d[k]
    def get(s,k):
        s._p()
        if k not in s.d: return None
        s.d.move_to_end(k); return s.d[k][0]
    def put(s,k,v):
        s._p()
        if k not in s.d and len(s.d)>=s.n: s.d.popitem(last=False)
        s.d[k]=(v,s.c()); s.d.move_to_end(k)
    def __len__(s): s._p(); return len(s.d)
""")
add("calc","`evaluate(expr)` evaluates an arithmetic expression string and returns a float, without using eval, exec or ast. Support + - * / ^, parentheses, decimals, whitespace and unary minus/plus. ^ is right-associative and binds tighter than unary minus on its left (so -2^2 is -4) but allows a unary minus on its right (2^-1 is 0.5). Raise ValueError for malformed input and ZeroDivisionError for division by zero.",
"""
def q(e,v): assert abs(evaluate(e)-v)<1e-9,(e,evaluate(e))
q('1+2*3',7); q('(1+2)*3',9); q('-2^2',-4); q('2^-1',.5); q('2^3^2',512); q('8/4/2',1); q('10-4-3',3); q(' 3.5 * -2 ',-7); q('--3',3); q('-(2+3)*2',-10); q('2*-3^2',-18); q('.5+.25',.75); q('(((4)))',4); q('2^-2^2',2**-4)
for b in ['','1+','(1','1)','1 2','*3','a+1','1..2','()']:
    try: evaluate(b)
    except ValueError: continue
    raise AssertionError(b)
try: evaluate('1/(2-2)'); raise AssertionError
except ZeroDivisionError: pass
""","""
import re
def evaluate(e):
    t=[];i=0
    while i<len(e):
        if e[i].isspace(): i+=1; continue
        m=re.compile(r'[0-9]+\\.?[0-9]*|\\.[0-9]+').match(e,i)
        if m: t.append(float(m.group())); i=m.end()
        elif e[i] in '+-*/^()': t.append(e[i]); i+=1
        else: raise ValueError(e)
    p=[0]
    def pk(): return t[p[0]] if p[0]<len(t) else None
    def nx(): p[0]+=1; return t[p[0]-1]
    def ex():
        v=te()
        while pk() in ('+','-'): v=v+te() if nx()=='+' else v-te()
        return v
    def te():
        v=un()
        while pk() in ('*','/'): v=v*un() if nx()=='*' else v/un()
        return v
    def un():
        if pk() in ('+','-'): return un() if nx()=='+' else -un()
        return po()
    def po():
        b=at()
        if pk()=='^': nx(); return b**un()
        return b
    def at():
        x=pk()
        if isinstance(x,float): return nx()
        if x=='(':
            nx(); v=ex()
            if pk()!=')': raise ValueError(e)
            nx(); return v
        raise ValueError(e)
    v=ex()
    if p[0]!=len(t): raise ValueError(e)
    return float(v)
""")
add("toposort","`build_order(deps)` takes a dict mapping a task name to a list of tasks it depends on; tasks that appear only as dependencies also count. Return the lexicographically smallest valid order (dependencies first). If there is a cycle, raise ValueError whose message contains the cycle's tasks joined by ' -> ', starting and ending with the cycle's alphabetically smallest task and following the 'depends on' direction. If several cycles exist, any one of them is fine.",
"""
assert build_order({})==[]; assert build_order({'c':['a'],'b':['a']})==['a','b','c']; assert build_order({'a':['z'],'b':[]})==['b','z','a']
assert build_order({'d':['b','c'],'b':['a'],'c':['a'],'e':[]})==['a','b','c','d','e']; assert build_order({'x':['y','y']})==['y','x']
for d,w in [({'b':['a'],'a':['c'],'c':['b'],'q':['a']},'a -> c -> b -> a'),({'s':['s'],'t':[]},'s -> s')]:
    try: build_order(d)
    except ValueError as e: assert w in str(e),str(e)
    else: raise AssertionError(d)
""","""
import heapq
def build_order(deps):
    d={k:set(v) for k,v in deps.items()}
    for v in list(d.values()):
        for x in v: d.setdefault(x,set())
    n={k:len(v) for k,v in d.items()}; r={k:[] for k in d}
    for k,v in d.items():
        for x in v: r[x].append(k)
    h=[k for k in d if n[k]==0]; heapq.heapify(h); o=[]
    while h:
        k=heapq.heappop(h); o.append(k)
        for x in r[k]:
            n[x]-=1
            if n[x]==0: heapq.heappush(h,x)
    if len(o)==len(d): return o
    left=set(d)-set(o); k=min(left); seen=[]
    while k not in seen: seen.append(k); k=min(x for x in d[k] if x in left)
    c=seen[seen.index(k):]; i=c.index(min(c)); c=c[i:]+c[:i]; raise ValueError(' -> '.join(c+[c[0]]))
""")
add("csv","`parse_csv(text)` returns a list of rows (lists of strings) without using the csv module. Fields are separated by commas and rows by \\n or \\r\\n. A field may be wrapped in double quotes, and then may contain commas, newlines and doubled quotes (\"\" means one quote). A trailing newline does not create an extra row. An empty string returns []. An empty line in the middle is a row with one empty field. Raise ValueError for an unclosed quote or for characters between a closing quote and the next separator.",
"""
P=parse_csv
assert P('')==[]; assert P('a,b\\n1,2\\n')==[['a','b'],['1','2']]; assert P('a,b\\r\\n1,2')==[['a','b'],['1','2']]; assert P('"a,b","c""d"\\n')==[['a,b','c"d']]
assert P('"x\\ny",z')==[['x\\ny','z']]; assert P('a,,\\n')==[['a','','']]; assert P('a\\n\\nb')==[['a'],[''],['b']]; assert P('""')==[['']]; assert P('"",""\\n')==[['','']]; assert P(',')==[['','']]; assert P('"a\\r\\nb"')==[['a\\r\\nb']]
for b in ['"abc','"a"b,c','"a" ,b']:
    try: P(b)
    except ValueError: continue
    raise AssertionError(b)
""","""
def parse_csv(t):
    rows=[];row=[];i=0;n=len(t)
    if not t: return []
    while True:
        if i<n and t[i]=='"':
            i+=1;b=''
            while True:
                if i>=n: raise ValueError('quote')
                if t[i]=='"':
                    if t[i+1:i+2]=='"': b+='"'; i+=2; continue
                    i+=1; break
                b+=t[i]; i+=1
            if i<n and t[i] not in ',\\n' and t[i:i+2]!='\\r\\n': raise ValueError('junk')
        else:
            b=''
            while i<n and t[i] not in ',\\n' and t[i:i+2]!='\\r\\n': b+=t[i]; i+=1
        row.append(b)
        if i<n and t[i]==',': i+=1; continue
        rows.append(row); row=[]
        if i>=n: return rows
        i+=2 if t[i]=='\\r' else 1
        if i>=n: return rows
""")
add("glob","`glob_match(pattern, path)` returns whether a whole '/'-separated path matches. `*` matches any run of characters except '/', `?` matches one character except '/', `[abc]`, `[a-z]` and `[!a-z]` match one character except '/', and `**` as a whole path segment matches zero or more whole segments. Other characters are literal. Do not use fnmatch, glob or pathlib.",
"""
G=glob_match
for p,s,w in [('*.py','a.py',1),('*.py','d/a.py',0),('**/*.py','a.py',1),('**/*.py','x/y/a.py',1),('src/**','src/a/b',1),('src/**/t.c','src/t.c',1),('src/**/t.c','src/a/b/t.c',1),('src/**/t.c','srcx/t.c',0),('a?c','abc',1),('a?c','a/c',0),('[a-c]x','bx',1),('[!a-c]x','bx',0),('[!a-c]x','dx',1),('[!a]b','/b',0),('a.b','axb',0),('**','a/b/c',1),('a/**/b/**/c','a/b/b/x/c',1),('a/*/c','a//c',1),('x+(y)','x+(y)',1),('*','',1),('a/**/z','a/q/zz',0)]: assert bool(G(p,s))==bool(w),(p,s)
""","""
import re
def glob_match(p,s):
    def seg(x):
        o='';i=0
        while i<len(x):
            c=x[i]
            if c=='*': o+='[^/]*'
            elif c=='?': o+='[^/]'
            elif c=='[' and ']' in x[i+2:]:
                j=x.index(']',i+2); b=x[i+1:j]; n=b[0]=='!'; b=b[1:] if n else b
                o+='(?!/)['+('^' if n else '')+b.replace('\\\\','\\\\\\\\')+']'; i=j
            else: o+=re.escape(c)
            i+=1
        return re.compile(o,re.S)
    P=p.split('/');S=s.split('/')
    def m(i,j):
        if i==len(P): return j==len(S)
        if P[i]=='**': return any(m(i+1,k) for k in range(j,len(S)+1))
        return j<len(S) and seg(P[i]).fullmatch(S[j]) is not None and m(i+1,j+1)
    return m(0,0)
""")
add("semver","`compare(a, b)` compares two SemVer 2.0.0 version strings and returns -1, 0 or 1, following the spec's precedence rules, including pre-release identifiers; build metadata is ignored. Raise ValueError if either is not valid SemVer (for example leading zeros in numeric parts, empty identifiers, or missing parts).",
"""
L=['1.0.0-alpha','1.0.0-alpha.1','1.0.0-alpha.beta','1.0.0-beta','1.0.0-beta.2','1.0.0-beta.11','1.0.0-rc.1','1.0.0','1.0.1','1.2.0','1.10.0','2.0.0']
for i,x in enumerate(L):
    for j,y in enumerate(L): assert compare(x,y)==(i>j)-(i<j),(x,y)
assert compare('1.0.0+a','1.0.0+b')==0; assert compare('1.0.0-1','1.0.0-a')==-1; assert compare('1.0.0-0a','1.0.0-0b')==-1
for b in ['1.0','01.0.0','1.0.0-01','1.0.0-','1.0.0-a..b','v1.0.0','1.0.0+','1.0.0.0',' 1.0.0','1.0.0\\n']:
    try: compare(b,'1.0.0')
    except ValueError: continue
    raise AssertionError(b)
""","""
import re
R=re.compile(r'(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)\\.(0|[1-9][0-9]*)(?:-((?:0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*)(?:\\.(?:0|[1-9][0-9]*|[0-9]*[a-zA-Z-][0-9a-zA-Z-]*))*))?(?:\\+([0-9a-zA-Z-]+(?:\\.[0-9a-zA-Z-]+)*))?')
def k(s):
    m=R.fullmatch(s)
    if not m: raise ValueError(s)
    p=m[4]
    return tuple(int(x) for x in m.groups()[:3]),(p is None,[(0,int(x),'') if x.isdigit() else (1,0,x) for x in p.split('.')] if p else [])
def compare(a,b): a,b=k(a),k(b); return (a>b)-(a<b)
""")
add("bugfix","This function should return the index of `x` in `a`, a sorted list of distinct integers that has been rotated by an unknown amount, or -1 if it is missing. It must stay O(log n). It has bugs. Return the corrected function.\n\n```python\ndef find(a, x):\n    lo, hi = 0, len(a)\n    while lo < hi:\n        mid = (lo + hi) // 2\n        if a[mid] == x:\n            return mid\n        if a[lo] < a[mid]:\n            if a[lo] < x < a[mid]:\n                hi = mid - 1\n            else:\n                lo = mid + 1\n        else:\n            if a[mid] < x < a[hi]:\n                lo = mid + 1\n            else:\n                hi = mid - 1\n    return -1\n```",
"""
for n in range(0,10):
    b=[3*i+1 for i in range(n)]
    for r in range(max(n,1)):
        a=b[r:]+b[:r]
        for x in range(-1,3*n+3): assert find(a,x)==(a.index(x) if x in a else -1),(a,x)
class L(list):
    n=0
    def __getitem__(s,i): L.n+=1; return list.__getitem__(s,i)
a=L(list(range(50000,100000))+list(range(50000))); assert find(a,49999)==99999 and L.n<400
""","""
def find(a,x):
    lo,hi=0,len(a)-1
    while lo<=hi:
        m=(lo+hi)//2
        if a[m]==x: return m
        if a[lo]<=a[m]:
            if a[lo]<=x<a[m]: hi=m-1
            else: lo=m+1
        elif a[m]<x<=a[hi]: lo=m+1
        else: hi=m-1
    return -1
""")
add("jsonpatch","`apply_patch(doc, ops)` applies a list of JSON Patch (RFC 6902) operations and returns the new document without modifying `doc`. Support add, remove, replace, move, copy and test, JSON Pointer escapes (~0, ~1), the '-' array index for add, and the empty path for the whole document. Raise ValueError if any operation is invalid or a test fails (missing paths, out-of-range or non-numeric indexes, unknown ops).",
"""
A=apply_patch; d={'a':[1,2,3],'b':{'c':1},'x/y':5,'m~n':6}
import copy; o=copy.deepcopy(d)
assert A(d,[{'op':'add','path':'/a/1','value':9}])['a']==[1,9,2,3]; assert A(d,[{'op':'add','path':'/a/-','value':4}])['a']==[1,2,3,4]
r=A(d,[{'op':'remove','path':'/x~1y'},{'op':'replace','path':'/m~0n','value':7}]); assert 'x/y' not in r and r['m~n']==7
assert A(d,[{'op':'move','from':'/a/0','path':'/a/2'}])['a']==[2,3,1]; assert A(d,[{'op':'copy','from':'/b','path':'/e'},{'op':'add','path':'/e/z','value':1}])['b']=={'c':1}
assert A(d,[{'op':'replace','path':'','value':[1]}])==[1]; assert A(d,[{'op':'test','path':'/b','value':{'c':1}}])==d; assert d==o
for p in [[{'op':'remove','path':'/zz'}],[{'op':'replace','path':'/zz','value':1}],[{'op':'add','path':'/a/5','value':1}],[{'op':'add','path':'/q/r','value':1}],[{'op':'test','path':'/b/c','value':2}],[{'op':'nope','path':'/a'}],[{'op':'remove','path':'/a/x'}],[{'op':'remove','path':'/a/-'}]]:
    try: A(d,p)
    except ValueError: continue
    raise AssertionError(p)
assert d==o
""","""
import copy
def apply_patch(doc,ops):
    doc=copy.deepcopy(doc)
    def ps(p):
        if p=='': return []
        if not isinstance(p,str) or p[0]!='/': raise ValueError(p)
        return [x.replace('~1','/').replace('~0','~') for x in p[1:].split('/')]
    def ix(k,n):
        if not (k.isascii() and k.isdigit()) or (len(k)>1 and k[0]=='0') or int(k)>=n: raise ValueError(k)
        return int(k)
    def step(o,k):
        if isinstance(o,list): return o[ix(k,len(o))]
        if isinstance(o,dict) and k in o: return o[k]
        raise ValueError(k)
    def get(p):
        o=doc
        for k in p: o=step(o,k)
        return o
    def add(p,v):
        nonlocal doc
        if not p: doc=v; return
        o=get(p[:-1]);k=p[-1]
        if isinstance(o,list): o.insert(len(o) if k=='-' else ix(k,len(o)+1),v)
        elif isinstance(o,dict): o[k]=v
        else: raise ValueError(p)
    def rem(p):
        nonlocal doc
        if not p: doc=None; return
        o=get(p[:-1]); step(o,p[-1])
        if isinstance(o,list): del o[int(p[-1])]
        else: del o[p[-1]]
    for q in ops:
        try:
            op=q['op'];p=ps(q['path'])
            if op=='add': add(p,copy.deepcopy(q['value']))
            elif op=='remove': rem(p)
            elif op=='replace':
                get(p); v=copy.deepcopy(q['value'])
                if p:
                    o=get(p[:-1]); o[int(p[-1]) if isinstance(o,list) else p[-1]]=v
                else: doc=v
            elif op=='move': f=ps(q['from']); v=get(f); rem(f); add(p,v)
            elif op=='copy': add(p,copy.deepcopy(get(ps(q['from']))))
            elif op=='test':
                if get(p)!=q['value']: raise ValueError('test')
            else: raise ValueError(op)
        except KeyError as e: raise ValueError(str(e))
    return doc
""")
add("rooms","`min_rooms(meetings, breaks)`: `meetings` is a list of (start, end) integer half-open intervals. Every room needs `breaks` minutes of cleaning after each meeting before its next one (no cleaning is needed after the last). Return (n, assignment): the minimum number of rooms, and a list giving each meeting's 0-based room number in input order. Process meetings by start time, then end time, then input index; always use the lowest-numbered room that is free. Zero-length meetings count as normal meetings.",
"""
M=min_rooms
assert M([],5)==(0,[]); assert M([(0,10),(10,20)],0)==(1,[0,0]); assert M([(0,10),(10,20)],1)==(2,[0,1]); assert M([(0,30),(5,10),(15,20)],5)==(2,[0,1,1]); assert M([(15,20),(0,30),(5,10)],6)==(3,[2,0,1])
assert M([(0,5),(0,3),(4,6),(5,7)],0)==(2,[1,0,0,1]); n,a=M([(i,i+10) for i in range(50)],0); assert n==10 and a==[i%10 for i in range(50)]; assert M([(3,3),(3,3)],0)==(1,[0,0]); assert M([(3,3),(3,3)],1)==(2,[0,1])
""","""
def min_rooms(ms,b):
    free=[];out=[0]*len(ms)
    for i in sorted(range(len(ms)),key=lambda i:(ms[i][0],ms[i][1],i)):
        s,e=ms[i]
        for r,f in enumerate(free):
            if f<=s: break
        else: r=len(free); free.append(0)
        free[r]=e+b; out[i]=r
    return len(free),out
""")
