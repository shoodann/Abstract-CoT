"""Recompute longitudinal Abstract-CoT evidence from frozen records and saved review decisions.

This audit does not train a model or silently regrade answers. CSV review labels and
automatic labels remain distinguishable, and the original files are never modified.
"""
import argparse, ast, collections, csv, hashlib, json, math, statistics, subprocess
from pathlib import Path

VERSIONS=['pilot-002','v2','v3','v4','v5','v6','v6.5','v7']
def load(p): return json.loads(p.read_text(encoding='utf-8'))
def jl(p): return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()] if p.exists() else []
def mean(x): return statistics.mean(x) if x else None
def boolean(x):
    if str(x).strip().lower() in ['true','1','yes']: return True
    if str(x).strip().lower() in ['false','0','no']: return False
    return None
def wilson(k,n):
    z=1.95996398454; p=k/n; den=1+z*z/n
    c=(p+z*z/(2*n))/den; h=z*math.sqrt(p*(1-p)/n+z*z/(4*n*n))/den
    return [100*(c-h),100*(c+h)]
def paired(a,b):
    ids=sorted(set(a)&set(b)); win=sum(a[i] and not b[i] for i in ids); lose=sum(b[i] and not a[i] for i in ids)
    n=win+lose; p=min(1,2*sum(math.comb(n,i) for i in range(min(win,lose)+1))/2**n) if n else 1
    return dict(n=len(ids),a_only=win,b_only=lose,exact_two_sided_p=p)
def writecsv(p,rows):
    if not rows:return
    with p.open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
def audit(root,out):
    out.mkdir(parents=True,exist_ok=True); data=out/'data';data.mkdir(exist_ok=True)
    result={'scope':'Saved records and review-label audit; not an independent human regrade of all answers.','versions':{},'metrics':[],'pairs':{},'code_findings':{}}
    labelmaps={}; hashrows=[]; integrity=[]
    for v in VERSIONS:
        d=root/'experiments'/('abstract-cot-qwen3-4b-'+v); info={};result['versions'][v]=info
        if (d/'manifest.json').exists():
            m=load(d/'manifest.json'); info['counts']=m['counts']; info['config']=m['resolved_config']; info['environment']=m['environment']
            sets={s:load(d/f'data/{s}.json') for s in ['train','validation','test']}
            ids=[r['id'] for r in sets['test']];info['test_ids']=ids
            info['test_order_sha256']=hashlib.sha256(json.dumps(ids).encode()).hexdigest()
            norm=lambda x:''.join(x.split())
            info['train_test_exact_overlap']=len({norm(r['problem']) for r in sets['train']}&{norm(r['problem']) for r in sets['test']})
            info['validation_test_exact_overlap']=len({norm(r['problem']) for r in sets['validation']}&{norm(r['problem']) for r in sets['test']})
        locations=[('vllm/full','main'),('vllm/interventions','intervention')]
        if v=='v6.5':locations=[('vllm/'+p.name,'diagnostic') for p in sorted((d/'vllm').iterdir()) if p.is_dir()]
        for relative,kind in locations:
            folder=d/relative; records=jl(folder/'answers.jsonl')
            if not records:continue
            review=folder/'manual-review.csv'; labels={}
            if review.exists():
                for r in csv.DictReader(review.open(encoding='utf-8-sig',newline='')):
                    labels[(r['id'],r.get('mode',r.get('condition')))]=boolean(r.get('correct_manual'))
            groups=collections.defaultdict(list)
            for r in records:groups[r.get('condition',r.get('mode'))].append(r)
            for c,rows in groups.items():
                valid={r['id']:labels.get((r['id'],c)) for r in rows}; nlabels=sum(x is not None for x in valid.values())
                source='saved_review_csv' if nlabels==len(rows) else 'unreviewed'
                # Pilot CSV was never populated. Retain report-level counts explicitly.
                if v=='pilot-002' and nlabels==0:
                    k={'original_direct':18,'original_text':20,'trained_abstract':7,'trained_direct':3}[c];source='legacy_report_count_only'
                elif nlabels==len(rows):k=sum(valid.values())
                else:k=None
                labelmaps[(v,c)]=valid
                counts=collections.Counter(t for r in rows for t in r.get('abstract_ids',[]))
                total=sum(counts.values()); entropy=-sum((n/total)*math.log2(n/total) for n in counts.values()) if total else 0
                row={'version':v,'kind':kind,'condition':c,'n':len(rows),'unique_ids':len(valid),'correct':k,'accuracy_pct':100*k/len(rows) if k is not None else None,'label_source':source,
                     'seconds_mean':mean([r['seconds'] for r in rows]),'tokens_mean':mean([r.get('total_generated_tokens',r.get('generated_tokens',0)) for r in rows]),
                     'abstract_mean':mean([r.get('abstract_code_tokens',0) for r in rows]),'answer_tokens_mean':mean([r.get('normal_generated_tokens',0) for r in rows]),
                     'ttft_mean':mean([r['question_to_first_answer_seconds'] for r in rows if r.get('question_to_first_answer_seconds') is not None]),
                     'answer_length_caps':sum(r.get('answer_metrics',{}).get('finish_reason')=='length' for r in rows),
                     'code_forced_closure':sum(bool(r.get('code_metrics',{}).get('forced_closure')) for r in rows),
                     'empty_codes':sum(not r.get('abstract_ids') for r in rows), 'active_codes':len(counts),'code_entropy_bits':entropy,
                     'shared_preparation_mean':mean([r.get('shared_preparation_seconds',0) for r in rows])}
                result['metrics'].append(row)
                integrity.append({'version':v,'group':relative+'/'+c,'rows':len(rows),'unique_ids':len(valid),'populated_review_labels':nlabels,'expected_per_condition':len(info.get('test_ids',valid))})
                for r in rows:
                    hashrows.append({'version':v,'condition':c,'id':r['id'],'answer_sha256':hashlib.sha256(r['answer'].encode()).hexdigest(),'saved_review_label':valid[r['id']],'source_file':str((folder/'answers.jsonl').relative_to(root))})
                if k is not None:row['wilson95_low_pct'],row['wilson95_high_pct']=wilson(k,len(rows))
        masked=d/'masked_eval'
        if masked.exists():
            for p in sorted(masked.glob('*.jsonl')):
                rows=jl(p);k=sum(r['auto_ok'] for r in rows);c='masked_'+p.stem
                labelmaps[(v,c)]={r['id']:r['auto_ok'] for r in rows}
                result['metrics'].append(dict(version=v,kind='masked_hf',condition=c,n=len(rows),unique_ids=len({r['id'] for r in rows}),correct=k,accuracy_pct=100*k/len(rows),label_source='masked_auto_ok_no_independent_review',seconds_mean=mean([r['seconds'] for r in rows]),tokens_mean=mean([len(r['abstract_ids'])+r['normal_generated_tokens'] for r in rows]),abstract_mean=mean([len(r['abstract_ids']) for r in rows]),answer_tokens_mean=mean([r['normal_generated_tokens'] for r in rows]),ttft_mean=None,answer_length_caps=sum(r.get('finish_reason')=='length' for r in rows),code_forced_closure=sum(r.get('code_metrics',{}).get('forced_closure',False) for r in rows) if p.stem=='trained_abstract' else None,empty_codes=sum(not r['abstract_ids'] for r in rows),active_codes=None,code_entropy_bits=None,shared_preparation_mean=None,wilson95_low_pct=wilson(k,len(rows))[0],wilson95_high_pct=wilson(k,len(rows))[1]))
                integrity.append({'version':v,'group':str(p.relative_to(d)),'rows':len(rows),'unique_ids':len({r['id'] for r in rows}),'populated_review_labels':0,'expected_per_condition':100})
        tr=jl(d/'training.jsonl'); gr=jl(d/'grpo.jsonl')
        info['sft']={'records':len(tr),'phases':{str(ph):{'updates':len(z:=[r for r in tr if r['phase']==ph]),'samples':sum(r.get('samples',0) for r in z),'loss_keys':list(z[0]['losses']) if z and isinstance(z[0]['losses'],dict) else 'per-batch list'} for ph in sorted({r['phase'] for r in tr})}}
        if gr:
            info['grpo']={'steps':len(gr),'skipped_rl':sum(bool(r['skipped']) for r in gr),'correct_rollouts':sum(r['correct_count'] for r in gr),'rollouts':sum(len(r['code_lengths']) for r in gr),'max_logged_kl':max(r['kl'] for r in gr),'last_logged_kl':gr[-1]['kl'],'judge_seconds':sum(r.get('judge_seconds',0) for r in gr),'elapsed_seconds':sum(r['seconds'] for r in gr),'cf_gains_mean':mean([x for r in gr for x in r.get('cf_gains',[])])}
        gpu=[]
        for r in jl(d/'gpu.jsonl'):
            if r.get('stage')!='train' or r.get('returncode')!=0:continue
            try:
                a=[x.strip() for x in r['csv'].split(',')];gpu.append([float(x) for x in a[2:]])
            except (ValueError,IndexError):pass
        info['gpu_train']={'n_samples':len(gpu),'util_mean_pct':mean([r[0] for r in gpu]),'max_memory_mib':max([r[1] for r in gpu],default=None),'peak_power_w':max([r[3] for r in gpu],default=None)}
        events=jl(d/'events.jsonl');info['stage_events']=events
        for f in [d/'manifest.json',d/'latest.json',d/'training.jsonl',d/'grpo.jsonl']:
            if f.exists():info.setdefault('source_hashes',{})[str(f.relative_to(root))]=hashlib.sha256(f.read_bytes()).hexdigest()
    for a,b in [('trained_direct','original_direct'),('trained_text','original_text'),('trained_abstract','repeated'),('trained_abstract','random'),('trained_abstract','shuffled'),('trained_abstract','other_question')]:
        if ('v7',a) in labelmaps and ('v7',b) in labelmaps:result['pairs'][a+'__'+b]=paired(labelmaps['v7',a],labelmaps['v7',b])
    code=root/'abstract_cot_pilot'
    tree=ast.parse((code/'runner.py').read_text(encoding='utf-8'))
    ev=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=='evaluate')
    imports={a.asname or a.name for x in ast.walk(ev) if isinstance(x,ast.ImportFrom) for a in x.names}
    result['code_findings']['evaluate_blocked_prompt_indices_imported']=('blocked_prompt_indices' in imports)
    result['code_findings']['evaluate_starts_at']=ev.lineno
    git=lambda *args:subprocess.check_output(['git',*args],cwd=root,text=True,encoding='utf-8').strip()
    result['git_head']=git('rev-parse','HEAD');result['timeline']=git('log','--reverse','--no-merges','--format=%h %s').splitlines()
    (out/'audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    fields=list(result['metrics'][0]);writecsv(data/'metrics.csv',[{k:r.get(k) for k in fields} for r in result['metrics']]);writecsv(data/'answer_label_provenance.csv',hashrows);writecsv(data/'integrity.csv',integrity)
    writecsv(data/'v7_paired_comparisons.csv',[dict(comparison=k,**v) for k,v in result['pairs'].items()])
    print('[audit] Saved',out/'audit.json')
    print('[audit] Conditions:',len(result['metrics']),'answer hashes:',len(hashrows))
    print('[audit] v7:',json.dumps(result['versions']['v7']['grpo']))
    print('[audit] v7 pairs:',json.dumps(result['pairs']))
    print('[audit] Missing evaluate import:',not result['code_findings']['evaluate_blocked_prompt_indices_imported'])
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();audit(a.root,a.output)
