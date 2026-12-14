import itertools,json,re,random,math,datetime as dt
from fractions import Fraction as Fr
from functools import lru_cache
A="\n\nThink it through, then end with one line: ANSWER: <value>"
def count(f,r): return sum(1 for x in r if f(x))
R=[]
def add(i,q,v): R.append((i,q+A,str(v)))
add("digits","How many integers from 1 to 1000 inclusive have a digit sum divisible by 7 but are not themselves divisible by 7?",count(lambda n:sum(map(int,str(n)))%7==0 and n%7,range(1,1001)))
add("modpow","What are the last three digits of 7^2026? Give a three-digit number.",f"{pow(7,2026,1000):03d}")
add("perm","How many distinct arrangements of the letters in BANANAS have no two A's next to each other?",len({p for p in itertools.permutations("BANANAS") if "AA" not in "".join(p)}))
add("dice","Three fair six-sided dice are rolled. What is the probability that the highest value shown is exactly one more than the lowest? Give a fraction in lowest terms.",Fr(count(lambda d:max(d)-min(d)==1,itertools.product(range(1,7),repeat=3)),216))
add("crt","What is the smallest positive integer that leaves remainder 3 when divided by 7, 4 when divided by 11 and 6 when divided by 13?",next(n for n in range(1,2000) if n%7==3 and n%11==4 and n%13==6))
add("date","What day of the week is 1 March 2100? Answer with the English day name.",dt.date(2100,3,1).strftime("%A"))
@lru_cache(None)
def g(x,y): return 0 if (x,y) in {(2,2),(4,3)} or x<0 or y<0 else 1 if (x,y)==(0,0) else g(x-1,y)+g(x,y-1)
add("paths","On a grid you walk from (0,0) to (6,5), each step going +1 in x or +1 in y. The points (2,2) and (4,3) are blocked. How many paths are there?",g(6,5))
add("tank","Pipe A fills a tank in 6 hours and pipe B in 4 hours, and drain C empties it in 12 hours. The tank starts empty. A and C run alone for the first 2 hours, then B is opened too. How many minutes from the start until the tank is full?",int(120+(1-Fr(2)*(Fr(1,6)-Fr(1,12)))/(Fr(1,6)+Fr(1,4)-Fr(1,12))*60))
names="Ava Ben Cleo Dan Eli".split()
sol=[p for p in itertools.permutations(range(1,6)) for a,b,c,d,e in [p] if a<b and c==d+1 and e not in(1,5) and b!=5 and d>e and abs(a-e)>1]
assert len(sol)==1,sol
add("order","Ava, Ben, Cleo, Dan and Eli finished a race in places 1 to 5 with no ties. Ava finished ahead of Ben. Cleo finished immediately after Dan. Eli was neither first nor last. Ben was not last. Dan finished behind Eli. Ava and Eli were not in neighbouring places. List the names from first to last, separated by commas without spaces.",",".join(n for _,n in sorted(zip(sol[0],names))))
code='''def f(n):
    out = []
    while n:
        n, r = divmod(n, 5)
        if r > 2:
            r -= 5
            n += 1
        out.append(r)
    return sum(x * (i + 1) for i, x in enumerate(out))
print(f(2026), f(99))'''
import io,contextlib
b=io.StringIO()
with contextlib.redirect_stdout(b): exec(code,{})
add("trace",f"What does this Python program print?\n\n```python\n{code}\n```\nGive the exact output line.",b.getvalue().strip())
add("price","A shop raises a price by 20%, then takes 15% off the new price, then adds 8% tax on the result. The final amount is 275.40. What was the original price?",250 if abs(250*1.2*.85*1.08-275.4)<1e-9 else 1/0)
kn=[p for p in itertools.product([0,1],repeat=4) for a,b,c,d in [p] if a==(b==0) and b==(c==d) and c==(a+b+c+d==2) and d==(a==1 or c==1)]
assert len(kn)==1,kn
add("knights","Each of A, B, C and D is either a knight (always tells the truth) or a knave (always lies). A says: 'B is a knave.' B says: 'C and D are the same kind.' C says: 'Exactly two of the four of us are knights.' D says: 'A or C is a knight, or both are.' Which of them are knights? List the letters in alphabetical order without spaces or commas.","".join(x for x,v in zip("ABCD",kn[0]) if v))
def rcheck(t,v):
    m=re.findall(r"ANSWER:\s*(.+)",t) or re.findall(r"(\\boxed\{.*\})",t)   # some models always box their final answer
    if not m: return False
    x=re.sub(r"[*`$\\.]+$|^[*`$\\]+","",m[-1].strip()).strip().strip("*`$ ")
    n=lambda z:re.sub(r"\s+"," ",z.lower().replace(", ",",")).strip()
    for _ in range(2): x=re.sub(r"^\\?(?:boxed|text)\{(.*)\}$",r"\1",x)
    m2=re.fullmatch(r"\\?d?frac\{(\d+)\}\{(\d+)\}",x)
    if m2: x=f"{m2[1]}/{m2[2]}"
    if n(x)==n(v): return True
    try: return float(re.sub(r"[£$€,]|\\text\{|\}|minutes?|min|hours?|euros?|eur|shutdowns?","",x.lower()).strip())==float(v)
    except ValueError: return False
W=lambda t:re.findall(r"[A-Za-z0-9'’-]+",t)
def jl(t):
    try: return json.loads(t)
    except Exception: return None
I=[("json","Return only a JSON object, no code fence and no other text, with keys \"city\", \"population_millions\" and \"landmarks\". city is Paris, population_millions is the number 2.1, and landmarks is an array of exactly three strings in alphabetical order.",lambda t:(lambda d:isinstance(d,dict) and set(d)=={"city","population_millions","landmarks"} and d["city"]=="Paris" and d["population_millions"]==2.1 and len(d["landmarks"])==3 and d["landmarks"]==sorted(d["landmarks"]))(jl(t.strip()))),
("stairs","Write five lines about the sea. Line 1 must have exactly 1 word, line 2 exactly 2 words, and so on up to line 5 with exactly 5 words. Output only the five lines.",lambda t:[len(x.split()) for x in t.strip().splitlines() if x.strip()]==[1,2,3,4,5]),
("no_the","Describe how a bicycle works in 40 to 60 words, as one paragraph, without using the word \"the\" anywhere.",lambda t:40<=len(t.split())<=60 and "\n" not in t.strip() and "the" not in [w.lower() for w in W(t)]),
("csv_extract","Turn this into CSV with the header name,age,city, sorted by age from youngest to oldest. Output only the CSV, no code fence.\n\nMarta (41) lives in Porto. Ines, who is 29, is from Braga. Joao is 35 and moved from Braga to Faro last year.",lambda t:[x.strip() for x in t.strip().splitlines()]==["name,age,city","Ines,29,Braga","Joao,35,Faro","Marta,41,Porto"]),
("bullets","List exactly four benefits of regular sleep. Use a bullet starting with '- ' for each, keep each under 8 words, and end none of them with a full stop. Output only the bullets.",lambda t:(lambda L:len(L)==4 and all(x.startswith("- ") and len(x[2:].split())<8 and not x.endswith(".") for x in L))([x.strip() for x in t.strip().splitlines() if x.strip()])),
("upper","In one sentence, written entirely in capital letters and without any commas, say why the sky is blue.",lambda t:t==t.upper() and "," not in t and len(W(t))>5 and len(re.findall(r"[.!?]",t.strip()))<=1),
("rule","Sort these words by their last letter, A to Z; break ties by word length, shortest first: lemon, kiwi, banana, plum, cherry, fig, melon, pea. Reply with only the words, separated by single spaces.",lambda t:t.strip().strip(".").replace("melon lemon","lemon melon").split()==sorted("lemon kiwi banana plum cherry fig melon pea".split(),key=lambda w:(w[-1],len(w)))),
("quote","Copy the third sentence of this text exactly, and output nothing else: The kiln was cold. Nobody had lit it since Tuesday. Rafe's glaze, still wet, had begun to crack at the rim! He blamed the draught. Then it rained.",lambda t:t.strip().strip('"')=="Rafe's glaze, still wet, had begun to crack at the rim!")]
def longdoc(words_target):
    r=random.Random(11); sites=[f"Site {a}{n}" for a in "ABCDEF" for n in range(1,7)]; staff="Imani Tomas Wen Greta Luis Noor Pavel Sade".split()
    part="valve seal filter belt rotor sensor gauge coil".split(); L=[]; day=dt.date(2025,1,1); price={}; seals=0; lead={s:r.choice(staff) for s in sites}; nl=0
    target="Site C4"; moves=[]; reps=[]
    while nl<words_target:
        day+=dt.timedelta(days=r.choice([0,0,0,1])); s0=r.choice(sites); k=r.random(); w=r.choice(staff)
        if k<.06: n=r.choice([x for x in staff if x!=lead[s0]]); lead[s0]=n; x=f"{day}: {n} takes over as lead of {s0}."; 
        elif k<.10: p=r.choice(part); price[p]=r.randint(20,400); x=f"{day}: The unit price of a {p} is now {price[p]} euros."
        elif k<.115:
            q=r.randint(2,9); reps.append((day.year,day.month,s0,q)); x=f"{day}: Emergency shutdown at {s0}; it lasted {q} hours."
        else: x=f"{day}: {w} inspected the {r.choice(part)} at {s0} and noted {r.choice(['no faults','light wear','a small leak, fixed','dust, cleaned','a loose bolt, tightened'])} after {r.randint(10,90)} minutes."
        L.append(x); nl+=len(x)/3.6
    s1=max(sites,key=lambda s:(sum(q for *_,t,q in reps if t==s),s)); tot={s:sum(q for *_,t,q in reps if t==s) for s in sites}
    top=[s for s in sites if tot[s]==max(tot.values())]
    qs=[("lead_c4","Who is the current lead of Site C4 (the latest change counts)? One name.",lead["Site C4"]),
        ("price","What is the current unit price of a rotor in euros (the latest entry counts)?",price["rotor"]),
        ("shut_hours","How many hours did emergency shutdowns last in total at Site B2?" if tot["Site B2"] else "How many hours did emergency shutdowns last in total at "+top[0]+"?",tot["Site B2"] or tot[top[0]]),
        ("shut_count","How many emergency shutdowns are recorded in the whole log?",len(reps)),
        ("absent","Which date was Site G9 closed? If the log doesn't say, answer NOT FOUND.","NOT FOUND"),
        ("hop","Find the site of the last emergency shutdown in the log. Who is the current lead of that site? One name.",lead[reps[-1][2]])]
    return "\n".join(L),[(i,q+A,str(v)) for i,q,v in qs]
