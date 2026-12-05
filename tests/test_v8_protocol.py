"""Regression checks for full judge evidence, reference integrity and HF evaluation wiring."""
import ast,json,tempfile,unittest
from pathlib import Path
from abstract_cot_pilot.judge import build_group_prompt
from abstract_cot_pilot.reference_cache import load_reference,save_reference

class ProtocolRepairTests(unittest.TestCase):
    def test_judge_keeps_every_character_and_reference(self):
        problem='p'*800+' QUESTION_END';answer='a'*600+' FINAL: 42';reference='r'*600+' REFERENCE_END'
        _,user=build_group_prompt(problem,reference,'42',[{'ans_text':answer,'ans_reason':'stop'}])
        self.assertIn(problem,user);self.assertIn(repr(answer),user);self.assertIn(reference,user)

    def test_real_judge_client_records_full_payload_without_secret(self):
        import os
        from unittest.mock import patch
        from abstract_cot_pilot.judge import score_group_with_groq
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ,{'GROQ_API_KEY':'unit-secret'}):
            path=Path(tmp)/'judge.jsonl';text='a'*700+' ANSWER_END'
            def post(url,headers,payload,timeout):
                self.assertIn(repr(text),payload['messages'][1]['content'])
                return {'choices':[{'message':{'content':'{"scores":[10]}'}}]}
            scores,meta=score_group_with_groq('p'*700,'reference','42',[{'ans_text':text,'ans_reason':'stop'}],{'grpo_judge_model':'unit-model','grpo_judge_audit_path':str(path)},request_fn=post)
            self.assertEqual(scores,[10.]);self.assertFalse(meta['input_truncated'])
            saved=path.read_text(encoding='utf-8');self.assertNotIn('unit-secret',saved)
            entries=[json.loads(x) for x in saved.splitlines()]
            self.assertEqual(entries[0]['request_id'],entries[1]['request_id'])

    def test_reference_cache_rejects_incomplete_and_tampered(self):
        with tempfile.TemporaryDirectory() as tmp:
            questions=[{'id':'q'}];rows=[{'id':'q','condition':'original_text','answer':'42'}]
            save_reference(tmp,'abc',rows,questions,'original_text')
            self.assertEqual(load_reference(tmp,'abc',questions,'original_text'),rows)
            with self.assertRaises(ValueError):save_reference(tmp,'bad',[],questions,'original_text')
            f=Path(tmp)/'abc.json';s=json.loads(f.read_text());s['rows'][0]['answer']='99';f.write_text(json.dumps(s))
            with self.assertRaises(ValueError):load_reference(tmp,'abc',questions,'original_text')

    def test_hf_evaluate_imports_both_mask_helpers(self):
        tree=ast.parse(Path('abstract_cot_pilot/runner.py').read_text(encoding='utf-8'))
        fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='evaluate')
        names={a.name for n in ast.walk(fn) if isinstance(n,ast.ImportFrom) for a in n.names}
        self.assertTrue({'blocked_prompt_indices','decode_masked_answer'}<=names)

    def test_exact_policy_rejects_sampling_mismatch(self):
        from abstract_cot_pilot.grpo import validate_sampling_contract
        cfg=dict(grpo_temp_abstract=1.,grpo_temp_answer=1.,grpo_repetition_penalty=1.,grpo_frequency_penalty=0.,grpo_no_repeat_ngram_size=0)
        validate_sampling_contract(cfg)
        with self.assertRaises(ValueError):validate_sampling_contract(dict(cfg,grpo_temp_answer=.5))

    def test_hf_full_runs_five_conditions_and_reuses_references(self):
        from unittest.mock import patch
        from contextlib import ExitStack
        from abstract_cot_pilot import runner, modeling
        from abstract_cot_pilot.protocol import digest
        class Tok:
            eos_token_id=0
            def convert_tokens_to_ids(self,names):return [10+i for i in range(len(names))]
            def decode(self,ids,**kw):return '42'
        class Model:
            def disable_adapter_layers(self):pass
        cfg=dict(seed=67,attention='sdpa',model='fake',model_revision='fixed',max_text_tokens=8,max_answer_tokens=8,codebook_size=64,diagnostic_samples=0,reuse_hf_references=True,export_after_hf_evaluation=False,answer_prompt_mask_mode='numbers')
        info=dict(seconds=.01,ttft_seconds=.001,generated_tokens=1,finish_reason='stop')
        with tempfile.TemporaryDirectory() as tmp, ExitStack() as stack:
            base=Path(tmp);manifest=dict(resolved_config=cfg,original_vocab_size=8,data_hash='fixed')
            for name,value in [('assert_smoke',lambda *a:None),('prepare',lambda *a:manifest),('tokenizer_for',lambda *a:Tok()),('environment',lambda:{}),('codes_for',lambda *a,**k:([12],info,[]))]:stack.enter_context(patch.object(runner,name,value))
            stack.enter_context(patch.object(runner,'ROOT',base))
            for name,value in [('load_model',lambda *a,**k:(Model(),None)),('prompt_ids',lambda *a:[1]),('decode',lambda *a,**k:([2],info,[])),('blocked_prompt_indices',lambda *a:[0])]:stack.enter_context(patch.object(modeling,name,value))
            masked=stack.enter_context(patch.object(modeling,'decode_masked_answer',return_value=([2],info,[])))
            for name in ['reset_peak_memory_stats','empty_cache','synchronize']:stack.enter_context(patch('torch.cuda.'+name,return_value=None))
            stack.enter_context(patch.object(modeling,'sync',lambda:None))
            for name in ['memory_allocated','memory_reserved','max_memory_allocated','max_memory_reserved']:stack.enter_context(patch('torch.cuda.'+name,return_value=0))
            for run in [1,2]:
                root=base/str(run);(root/'data').mkdir(parents=True)
                (root/'data/test.json').write_text(json.dumps([dict(id='q',problem='2+2?',gold='4',solution='4')]))
                (root/'latest.json').write_text(json.dumps(dict(path='checkpoint',state=dict(complete=True,source_hash=runner.source_hash(),config_hash=digest(cfg)))))
                runner.evaluate(cfg,root)
                records=[json.loads(x) for x in (root/'answers.jsonl').read_text().splitlines()]
                self.assertEqual(len(records),5)
                if run==2:self.assertEqual(sum(r.get('reference_cache_hit',False) for r in records),2)
            self.assertEqual(masked.call_count,2)
