import json,sys
W=int(sys.argv[2]) if len(sys.argv)>2 else 700
lo=float(sys.argv[3]) if len(sys.argv)>3 else -1
for l in open(sys.argv[1]+'/events.jsonl'):
    e=json.loads(l)
    if e['t']<lo: continue
    k=e.pop('kind');t=e.pop('t')
    if k=='command': print(f"\n[{e['start']}→{t}] $ {e['command'][:W*2]}\n   => exit {e['exit']}: {e['said'][:W]}")
    else: print(f"\n[{t}] {k}: {json.dumps(e,ensure_ascii=False)[:W*2]}")
