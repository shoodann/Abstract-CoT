"""Measure repeated sampled code generation on fixed questions without adding a training loss.

Every repetition starts with a fresh prefix and answer cache. Full code sequences,
answers, timing and pairwise sequence similarities are saved for later analysis.
"""
import argparse,csv,itertools,json
from difflib import SequenceMatcher
from pathlib import Path
from .protocol import ABSTRACT,code_names,append_jsonl,read_jsonl,write_json

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--questions',type=int,default=5);p.add_argument('--repeats',type=int,default=3);a=p.parse_args()
    if a.questions<1 or a.repeats<2:p.error('Require questions >=1 and repeats >=2.')
    from .modeling import load_model,prompt_ids,decode,decode_masked_answer,blocked_prompt_indices
    from .runner import tokenizer_for,source_hash
    root=a.root;manifest=json.loads((root/'manifest.json').read_text(encoding='utf-8'));cfg=manifest['resolved_config'];latest=json.loads((root/'latest.json').read_text(encoding='utf-8'))
    if not latest['state']['complete'] or latest['state']['source_hash']!=source_hash():raise ValueError('Require a complete checkpoint with matching source.')
    questions=json.loads((root/'data/test.json').read_text(encoding='utf-8'))[:a.questions]
    output=root/'stability';output.mkdir(exist_ok=True)
    binding=dict(checkpoint=latest,manifest_hash=manifest['data_hash'],questions=questions,repeats=a.repeats,code_temperature=1.0,answer_sampling='greedy',source=source_hash())
    receipt=output/'manifest.json'
    if receipt.exists() and json.loads(receipt.read_text(encoding='utf-8'))!=binding:raise ValueError('Stability binding changed; use a separate output directory.')
    write_json(receipt,binding);tok=tokenizer_for(root);model,_=load_model(cfg,tok,adapter=root/latest['path']);model.eval()
    begin,end=tok.convert_tokens_to_ids(['<beginabstract>','<endabstract>']);vocab=tok.convert_tokens_to_ids(code_names(cfg['codebook_size']));normal=list(range(manifest['original_vocab_size']))
    done={(r['id'],r['repeat']) for r in read_jsonl(output/'answers.jsonl')}
    for q in questions:
        prefix=prompt_ids(tok,q['problem'],ABSTRACT)
        for rep in range(a.repeats):
            if (q['id'],rep) in done:continue
            seed=cfg['seed']+1009*rep
            raw,cm,_=decode(model,prefix+[begin],vocab+[end],cfg['max_abstract_tokens'],{end},sample=True,seed=seed,temperature=1.0)
            codes=raw[:-1] if raw and raw[-1]==end else raw
            blocked=blocked_prompt_indices(tok,q['problem'],cfg,prefix)
            if blocked:ans,am,_=decode_masked_answer(model,prefix+[begin]+codes,end,blocked,normal,cfg['max_answer_tokens'],{tok.eos_token_id})
            else:ans,am,_=decode(model,prefix+[begin]+codes+[end],normal,cfg['max_answer_tokens'],{tok.eos_token_id})
            append_jsonl(output/'answers.jsonl',dict(id=q['id'],repeat=rep,seed=seed,problem=q['problem'],gold=q['gold'],abstract_ids=codes,answer=tok.decode(ans,skip_special_tokens=True),code_metrics=cm,answer_metrics=am))
            print(f"[stability saved] {q['id']} repeat {rep+1}/{a.repeats}: {output}",flush=True)
    rows=read_jsonl(output/'answers.jsonl');pairs=[]
    for q in questions:
        for x,y in itertools.combinations([r for r in rows if r['id']==q['id']],2):
            pairs.append(dict(id=q['id'],repeat_a=x['repeat'],repeat_b=y['repeat'],sequence_similarity=SequenceMatcher(None,x['abstract_ids'],y['abstract_ids'],autojunk=False).ratio(),answer_identical=x['answer']==y['answer']))
    with (output/'pairs.csv').open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.DictWriter(f,fieldnames=list(pairs[0]));w.writeheader();w.writerows(pairs)
    write_json(output/'complete.json',dict(complete=len(rows)==len(questions)*a.repeats,records=len(rows),expected=len(questions)*a.repeats))
if __name__=='__main__':main()
