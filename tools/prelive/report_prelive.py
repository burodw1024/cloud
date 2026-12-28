"""Build a local HTML report from synthetic CSV or staging JSONL."""
import csv,json,sys,html
from collections import Counter
from pathlib import Path
p=Path(sys.argv[1])
esc=lambda v:html.escape(str(v))
summary={}
rows=[]
if p.suffix=='.csv':
    rows=list(csv.reader(p.open(encoding='utf-8-sig')))[1:]
    banner='Synthetic component tests'
    note='HR uses the actual router with fixture data. Loans, savings and activity use predefined inputs and simulated rows. No live data or model calls. A pass does not certify the deployment.'
else:
    for line in p.read_text().splitlines():
        if not line.startswith('{'):continue
        data=json.loads(line)
        if 'summary' in data: summary=data
        elif 'topic' in data:
            rows.append([data['module'],data['tool']+' / '+data['topic'],data['question'],data['status'],
                         str(data['ms'])+' ms '+data.get('answer','')+' '+data.get('sample','')])
    banner='Staging · '+summary.get('summary','INTERRUPTED')
    note='RESPONDED means a fresh expected tool returned an answer. Compare the figures to your reference reports. Manual-only tools and disabled modules require separate review.'
counts=Counter(r[0] for r in rows)
print("""<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>BURO · Pre-live checks</title><style>
body{background:#f5f8f8;font:15px/1.5 system-ui;color:#173039;margin:3%}h1{font-size:32px;margin:8px 0}strong{color:#006b57}
table{width:100%;border-collapse:collapse;background:white}td,th{padding:13px;text-align:left;vertical-align:top;border-bottom:1px solid #dce6e6;overflow-wrap:anywhere}th{position:sticky;top:0;background:#153c44;color:white}td:first-child{width:23%}td:nth-child(2){width:31%}small{display:block;color:#506679}
button,input{padding:10px 14px;background:white;border:1px solid #b7cccd;color:#12454a;border-radius:7px;margin:4px;font-size:14px}button{cursor:pointer}button.active{background:#006b57;color:white}.bad{color:#9b351c}section{margin:16px 0}div{overflow:auto}tr:hover{background:#effaf5}</style>
<strong>BURO BANGLADESH &nbsp; / &nbsp; PRE-LIVE REVIEW</strong>""")
print('<h1>'+esc(banner)+'</h1><p>'+esc(note)+'</p><section><button class="active" onclick="pick(this)">All records · '+str(len(rows))+'</button>')
for label,n in counts.items():
    print('<button data-module="'+esc(label)+'" onclick="pick(this)">'+esc(label)+' · '+str(n)+'</button>')
print('<input id="term" placeholder="Find question or topic" oninput="filterRows()"><span id="total"></span></section><div><table><thead><tr><th>Module and topic</th><th>Question</th><th>Result</th><th>Output</th></tr></thead><tbody>')
for module,topic,q,state,answer in rows:
    css='' if state in ('PASS','RESPONDED') else 'bad'
    print(f'<tr data-module="{esc(module)}"><td>{esc(module)}<small>{esc(topic)}</small></td><td>{esc(q)}</td><td><strong class="{css}">{esc(state)}</strong></td><td>{esc(answer)}</td></tr>')
print("""</tbody></table></div><script>
let selected='';
function pick(b){document.querySelector('.active').classList.remove('active');b.classList.add('active');selected=b.dataset.module||'';filterRows()}
function filterRows(){let n=0;for(const r of document.querySelectorAll('tbody tr')){r.hidden=!!((selected&&selected!==r.dataset.module)||!r.textContent.toLowerCase().includes(document.querySelector('#term').value.toLowerCase()));if(!r.hidden)n++}document.querySelector('#total').textContent=' '+n+' shown'}
filterRows()</script></html>""")
