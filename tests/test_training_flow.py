"""Exercise the real four-phase training controller on a tiny CPU Qwen3, including interruption, optimizer/RNG reload and validation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from transformers import Qwen3Config, Qwen3ForCausalLM
from abstract_cot_pilot import runner, modeling
from abstract_cot_pilot.protocol import write_json, read_jsonl, code_names

class TinyTokenizer:
    eos_token_id = 0
    def __len__(self):
        return 300
    def convert_tokens_to_ids(self, names):
        mapping = {name:234+i for i,name in enumerate(code_names(64)+['<beginabstract>','<endabstract>'])}
        return [mapping[n] for n in names]
    def encode(self, text, **kw):
        return [102,103] if text.endswith('\n') else [104]
    def apply_chat_template(self, messages, **kw):
        return [100,101]
    def save_pretrained(self, path):
        (path/'tiny-tokenizer.json').write_text('{}')

class TrainingFlowTests(unittest.TestCase):
    def test_all_phases_resume_validation_and_completed_noop(self):
        import gc
        with tempfile.TemporaryDirectory() as temporary:
            root=Path(temporary)
            base_path=root/'base'
            base=Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                 num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                 head_dim=8, tie_word_embeddings=True))
            base.save_pretrained(base_path)
            del base
            cfg={'model':str(base_path), 'model_revision':'main', 'attention':'sdpa', 'seed':67,
                 'codebook_size':64, 'lora_rank':2, 'lora_alpha':4, 'max_length':64,
                 'supervise_delimiters':False, 'supervise_end':True, 'max_abstract_tokens':3,
                 'policy_iterations':2, 'epochs_per_phase':1, 'gradient_accumulation':2,
                 'lora_lr':.0001, 'token_lr':.001, 'max_grad_norm':1,
                 'checkpoint_every_updates':1, 'validation_probes':1}
            rows=[{'id':str(i), 'problem':'problem', 'solution':'solution', 'gold':'answer'} for i in range(8)]
            write_json(root/'data/train.json',rows)
            write_json(root/'data/validation.json',[dict(rows[0],id='validation')])
            write_json(root/'batch-profile.json',{'recommended':{'microbatch_size':1},
                        'profiles':[{'passed':True,'microbatch_size':1,'peak_reserved_bytes':0,'total_bytes':100}]})
            tokenizer=TinyTokenizer()
            original_loader=modeling.load_model
            real_checkpoint=runner.checkpoint
            def cpu_loader(config, tokenizer, adapter=None):
                return original_loader(config, tokenizer, device='cpu', adapter=adapter)
            def stop_after_checkpoint(*args):
                real_checkpoint(*args)
                raise RuntimeError('simulated interruption after durable checkpoint')
            with patch.object(runner,'assert_smoke'), \
                 patch.object(runner,'prepare',return_value={'resolved_config':cfg}), \
                 patch.object(runner,'tokenizer_for',return_value=tokenizer), \
                 patch.object(modeling,'load_model',side_effect=cpu_loader) as loader:
                with patch.object(runner,'checkpoint',side_effect=stop_after_checkpoint):
                    with self.assertRaisesRegex(RuntimeError,'simulated interruption'):
                        runner.train(cfg,root)
                initial=json.loads((root/'latest.json').read_text())
                self.assertEqual(initial['state']['cursor'],2)
                self.assertFalse(initial['state']['complete'])
                runner.train(cfg,root)
                final=json.loads((root/'latest.json').read_text())
                self.assertTrue(final['state']['complete'])
                self.assertEqual(final['state']['phase'],4)
                self.assertEqual(final['state']['updates'],4)
                self.assertTrue(any(call.kwargs.get('adapter') is not None for call in loader.call_args_list))
                self.assertEqual({r['phase'] for r in read_jsonl(root/'validation.jsonl')},{0,1,2,3})
                self.assertEqual(len(list((root/'traces').glob('phase-*.json'))),4)
                count=loader.call_count
                runner.train(cfg,root)
                self.assertEqual(loader.call_count,count)
            gc.collect()

if __name__ == '__main__':
    unittest.main()
