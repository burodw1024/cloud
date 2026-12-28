"""Run from repository root. Each output row represents one paired transformation."""
import os,sys,json,random,statistics,time,math
from pathlib import Path
from collections import Counter
sys.path.insert(0, str(Path.cwd()))
folder=Path('examples/semantics')
os.environ['HR_REPORT_CATALOG']=str((folder/'hr-catalog.json').resolve())
from agentic_ai.hr_intent import requested_plan
bn="""মোট কর্মী কতজন
কর্মী আইডি 1001 দেখান
কর্মী কোড EMP001 দেখান
যেসব কর্মীর নামে Rahman আছে তাঁদের দেখান
চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত
লিঙ্গভিত্তিক কর্মী সংখ্যা কত
পদবি অনুযায়ী কর্মী সংখ্যা কত
কর্মক্ষেত্র অনুযায়ী কর্মী সংখ্যা কত
শাখাভিত্তিক কর্মী সংখ্যা কত
সাইট 101 এর কর্মীদের তালিকা দিন
Manager পদবির কর্মীদের তালিকা দিন
Regular অবস্থায় কর্মী সংখ্যা কত
মহিলা কর্মী কতজন
সাইট 101 এ কতজন কর্মী আছেন
Manager পদবির কতজন কর্মী আছেন
শাখা ও লিঙ্গ অনুযায়ী কর্মী সংখ্যা কত
পদবি ও লিঙ্গ অনুযায়ী কর্মী সংখ্যা কত
শাখা ও চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত
সাইট 101 এ Regular Manager কতজন
কর্মী সংখ্যায় শীর্ষ 10 শাখা
কর্মী সংখ্যায় শীর্ষ 5 পদবি
কর্মীর প্রকারভেদ তালিকাভুক্ত করুন
কতজন কর্মীর প্রোফাইল আছে
কতজন কর্মীর প্রোফাইল নেই
মোট ঘটনা ও ঘটনা আছে এমন কর্মীর সংখ্যা কত""".splitlines()
frames=[('{}','{}'),('Please {}','অনুগ্রহ করে {}'),('Could you please {}','দয়া করে {}'),
('Kindly {}','দয়া করে বলুন {}'),('Can you tell me {}','বলতে পারেন {}'),
('I want to know {}','জানতে চাই {}'),('Please tell me {}','অনুগ্রহ করে বলুন {}'),
('Report on {}','প্রতিবেদন দিন {}'),('Show me {}','দেখান {}'),('{} please','{} দয়া করে')]
def route(q):
    try: return requested_plan(q) or None
    except ValueError: return None
def retry(q):
    p=route(q)
    if p: return p
    for prefix in ('please ','could you please '):
        if q.lower().startswith(prefix): return route(q[len(prefix):])
    return None
rows=[]
for i,(op,en) in enumerate(json.loads((folder/'hr-prompts.json').read_text())[:25]):
    gold=route(en)
    assert gold
    for j,frame in enumerate(frames):
        for lang,q in enumerate((en,bn[i])):
            prompt=frame[lang].format(q)
            rows.append(dict(task=i+1,frame=j,lang=['EN','BN'][lang],prompt=prompt,reference=gold,
                             native=route(prompt),retry=retry(prompt)))
print('Paired prompt evaluation')
for lang in ['EN','BN']:
    subset=[r for r in rows if r['lang']==lang]
    for mode in ['native','retry']:
        counts=[sum(r[mode]==r['reference'] for r in subset if r['frame']==i) for i in range(10)]
        print(lang,mode,counts,sum(counts),'different plan',sum(bool(r[mode]) and r[mode]!=r['reference'] for r in subset))
    for mode in ['native','retry']:
        vals=[sum(r[mode]==r['reference'] for r in subset if r['task']==i)/10 for i in range(1,26)]
        rng=random.Random(73)
        sims=sorted(round(100*statistics.mean(rng.choices(vals,k=25)),2) for _ in range(10000))
        print('cluster sensitivity',lang,mode,sims[249],sims[9749])
print('both exact',sum(a['native']==a['reference']==b['native'] for a,b in zip(rows[::2],rows[1::2])))
for mode in [route,retry]:
    samples=[]
    rng=random.Random(73)
    for i in range(6):
        work=rows.copy()
        rng.shuffle(work)
        for r in work:
            t=time.perf_counter_ns()
            mode(r['prompt'])
            if i: samples.append((time.perf_counter_ns()-t)/1e6)
    print(mode.__name__,'median/p95 ms',round(statistics.median(samples),3),round(sorted(samples)[2374],3))
if '--rows' in sys.argv:
    Path('paired-results.jsonl').write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
