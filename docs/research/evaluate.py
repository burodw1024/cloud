"""Run from repository root using python docs/research/evaluate.py."""
import json, os, sys, subprocess
from pathlib import Path

folder = Path('examples/semantics')
if __name__ == '__main__' and len(sys.argv)==1:
    for mode in ['default', 'extended']:
        env = dict(os.environ)
        env.pop('HR_REPORT_CATALOG', None)
        if mode == 'extended':
            env['HR_REPORT_CATALOG'] = str((folder/'hr-catalog.json').resolve())
        subprocess.run([sys.executable, __file__, mode], env=env, check=True)
    sys.exit()

sys.path.insert(0, str(Path.cwd()))
from agentic_ai.hr_intent import requested_plan

base = {'overall':'employee_total', 'gender':'employee_gender_summary',
        'employment_status':'employee_status_summary'}
samples = json.loads((folder/'hr-prompts.json').read_text())
def route(q):
    try:
        p = requested_plan(q)
    except ValueError:
        return None
    if not p:
        return None
    return (p.get('report') or base[p['dimension']], p)

print(sys.argv[1], len(set(k for k,q in samples)), 'unique operations')
for label, transform in [
    ('original',str), ('space',lambda q:'  '+'   '.join(q.split())+'  '),
    ('please',lambda q:'Please '+q), ('polite',lambda q:'Could you please '+q),
    ('branch',lambda q:q.rstrip('?.!')+' for branch 0253')]:
    hits = wrong = same = 0
    for key,q in samples:
        p = route(transform(q))
        if p:
            hits += p[0]==key
            wrong += p[0]!=key
            same += p==route(q)
    print(label, 'target',hits,'other',wrong,'no plan',len(samples)-hits-wrong,'unchanged',same)
for lang,qs in [('English',['Total employees','Employee count by gender','Employee count by employment status']),
                ('Bangla',['মোট কর্মী কতজন','লিঙ্গভিত্তিক কর্মী সংখ্যা কত','চাকরির অবস্থা অনুযায়ী কর্মী সংখ্যা কত'])]:
    print(lang,[route(q) for q in qs])
import re
for prefix in ['Please ', 'Could you please ']:
    def retry(q):
        first = route(q)
        if first:
            return first
        return route(re.sub(r'^(?:could you please|please) +', '', q, count=1, flags=re.I))
    print(prefix, 'complete plan recovered', sum(
        route(q) is not None and retry(prefix+q)==route(q) for _,q in samples),
        'qualified plans returned', sum(
        retry(prefix+q.rstrip('?.!')+' for branch 0253') is not None for _,q in samples))
