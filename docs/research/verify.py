"""Verify outcomes in the saved benchmark without loading the application."""
import json,sys,random,statistics
from pathlib import Path
src=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name('paired-results.jsonl')
rows=[json.loads(line) for line in src.read_text().splitlines()]
index={(r['lang'],r['task'],r['frame']):r for r in rows}
assert len(index)==len(rows)==500
for mode,both in [('native',6),('retry',7)]:
    matches={}
    for lang in ('EN','BN'):
        result=[]
        for task in range(1,26):
            group=[index[lang,task,i] for i in range(10)]
            gold=index['EN',task,0]['reference']
            assert gold and all(r['reference']==gold and r[mode] in (None,gold) for r in group)
            result.append([int(r[mode]==gold) for r in group])
        counts=list(map(sum,zip(*result)))
        expected=[5,1,1,0,0,0,0,0,0,0] if lang=='BN' else (
            [25,9,0,0,0,0,0,0,9,0] if mode=='native' else [25,25,25,0,0,0,0,0,9,0])
        assert counts==expected
        matches[lang]=sum(result,[])
        rng=random.Random(73)
        sims=sorted(sum(rng.choices(list(map(sum,result)),k=25))*100/250 for _ in range(10000))
        print(mode,lang,sum(counts),sims[249],sims[9749])
    assert sum(a*b for a,b in zip(matches['EN'],matches['BN']))==both
    print('Both languages',both)
