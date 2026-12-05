"""Select inspectable paired examples and retain the full source answers and labels."""
import argparse,csv,json,pathlib
p=argparse.ArgumentParser();p.add_argument('--root',type=pathlib.Path,default=pathlib.Path('.'));args=p.parse_args();R=args.root.resolve()
def rows(v,where):
 p=R/f'experiments/abstract-cot-qwen3-4b-{v}/vllm/{where}'
 data=[json.loads(x) for x in (p/'answers.jsonl').read_text(encoding='utf-8').splitlines()]
 labels={(r['id'],r['mode']):r['correct_manual']=='true' for r in csv.DictReader((p/'manual-review.csv').open(encoding='utf-8-sig',newline=''))}
 return {(r['id'],r['condition']):dict(r,saved_label=labels.get((r['id'],r['condition']))) for r in data}
a=rows('v6','full');b=rows('v7','full');b.update(rows('v7','interventions'))
cases=[('text_recovery',a,'trained_direct',b,'trained_direct',False,True),('abstract_regression',a,'trained_abstract',b,'trained_abstract',True,False),('repeated_beats_original',b,'trained_abstract',b,'repeated',False,True),('abstract_beats_random',b,'trained_abstract',b,'random',True,False)]
out=[]
for title,x,xc,y,yc,lx,ly in cases:
 candidates=[(r,y[(i,yc)]) for (i,c),r in x.items() if c==xc and (i,yc) in y and r['saved_label']==lx and y[i,yc]['saved_label']==ly]
 z=min(candidates,key=lambda pair:len(pair[0]['problem'])+len(pair[0]['answer'])+len(pair[1]['answer']))
 out.append({'type':title,'left':z[0],'right':z[1]})
 print('\nCASE',title,'ID',z[0]['id'],'GOLD',z[0]['gold'],'\nPROBLEM',z[0]['problem'])
 for r in z:print('COND',r['condition'],'LABEL',r['saved_label'],'SEC',round(r['seconds'],3),'ABS',r['abstract_code_tokens'],'\nANSWER',repr(r['answer'][-2000:]))
(R/'reports/project-xray-20261205/data/paired_examples.json').write_text(json.dumps(out,ensure_ascii=False,indent=2),encoding='utf-8')
