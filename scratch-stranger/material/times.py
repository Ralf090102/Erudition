import json,sys
for run in sys.argv[1:]:
    E=[json.loads(l) for l in open(run+'/events.jsonl')]
    s=next(i for i,e in enumerate(E) if e['kind']=='brief'); E=E[s:]
    first=next(e['start'] for e in E if e['kind']=='command')
    ends=[e['t'] for e in E if e['kind']=='stranger-ended']
    ok=next((e['t'] for e in E if e['kind'] in('person','client') and e['label']=='ask' and e['right']),None)
    c1=[e for e in E if e['kind']=='command' and e['t']<=ends[0]]; c2=[e for e in E if e['kind']=='command' and e['t']>ends[0]]
    b2=[e['t'] for e in E if e['kind']=='brief'][1:]
    print(f"\n== {run}: first command {first}, step 1 said done {ends[0]}, right answer {ok}, clock {ok-first:.1f}; step 2 {b2} → {ends[1:]} = {ends[1]-b2[0] if len(ends)>1 else None}")
    for name,cs in(('step1',c1),('step2',c2)):
        read=[e for e in cs if 'site-packages/erudition' in e['command'] or ('/erudition' in e['command'] and ('cat ' in e['command'] or 'sed -n' in e['command']) and '.py' in e['command'])]
        inst=[e for e in cs if any(w in e['command'] for w in('tool install','pip" install','pip install','pip download'))]
        print(f"  {name}: {len(cs)} commands, {sum(e['took'] for e in cs):.0f}s running; source-reading {len(read)}, {sum(len(e['said']) for e in read)//1000}k chars; install {[(e['start'],e['took']) for e in inst]}; failed {sum(1 for e in cs if e['exit'])}; fetches {sum(1 for e in E if e['kind']=='fetch' and (e['t']<=ends[0])==(name=='step1'))}")
