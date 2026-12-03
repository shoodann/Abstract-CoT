"""Verify custom question validation, resumable inference without a GPU, review preservation and the saved output inventory."""

import contextlib
import json
import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch
from abstract_cot_pilot import inference
from abstract_cot_pilot.protocol import digest, write_json, read_jsonl


class InferenceTests(unittest.TestCase):
    def test_duplicate_question_ids_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'questions.json'
            write_json(path, [{'id': 'a', 'problem': 'x'}, {'id': 'a', 'problem': 'y'}])
            with self.assertRaises(ValueError):
                inference.questions(types.SimpleNamespace(question=None, questions=str(path)), Path(directory))

    def test_inference_resume_and_inventory_without_gpu(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            checkpoint = root/'checkpoints/final'
            checkpoint.mkdir(parents=True)
            for name in ['adapter_model.safetensors', 'adapter_config.json', 'token_rows.pt']:
                (checkpoint/name).write_bytes(b'fake-checkpoint-test-only')
            cfg = {'output': str(root), 'gpu_sample_seconds': 2, 'seed': 67, 'max_answer_tokens': 4}
            write_json(root/'config.json', cfg)
            write_json(root/'manifest.json', {'resolved_config': cfg, 'requested_config': cfg, 'original_vocab_size': 10})
            write_json(root/'latest.json', {'path': 'checkpoints/final', 'state': {'complete': True, 'config_hash': digest(cfg)}})
            write_json(root/'questions.json', [{'id': 'one', 'problem': 'What is six times seven?', 'gold': '42'}])
            tokenizer = types.SimpleNamespace(eos_token_id=0, convert_tokens_to_ids=lambda x: [11, 12],
                                              decode=lambda ids, **kw: '42' if ids == [4, 2] else '<token_1>')
            args = types.SimpleNamespace(config=str(root/'config.json'), model_dir=None, question=None,
                   questions=str(root/'questions.json'), mode='both', diagnostic_samples=1, output=str(root/'out'), test_limit=3)
            metrics = {'seconds': .01, 'ttft_seconds': .001, 'finish_reason': 'stop', 'generated_tokens': 2}
            with contextlib.ExitStack() as stack:
                load = stack.enter_context(patch('abstract_cot_pilot.modeling.load_model', return_value=(object(), None)))
                decoder = stack.enter_context(patch('abstract_cot_pilot.modeling.decode', return_value=([4, 2], metrics, [])))
                import torch
                stack.enter_context(patch('abstract_cot_pilot.modeling.replay_predictors', return_value=[torch.ones(2)]))
                prompt = stack.enter_context(patch('abstract_cot_pilot.modeling.prompt_ids', return_value=[1, 2]))
                stack.enter_context(patch('abstract_cot_pilot.modeling.sync'))
                stack.enter_context(patch.object(inference, 'codes_for', return_value=([13], metrics, [])))
                stack.enter_context(patch.object(inference, 'tokenizer_for', return_value=tokenizer))
                stack.enter_context(patch.object(inference, 'stage', return_value=contextlib.nullcontext()))
                for name in ['reset_peak_memory_stats', 'memory_allocated', 'memory_reserved',
                             'max_memory_allocated', 'max_memory_reserved']:
                    stack.enter_context(patch('torch.cuda.'+name, return_value=0))
                inference.run(args)
                inference.run(args)
                self.assertEqual(load.call_count, 1)
                self.assertTrue(all(not call.kwargs.get('capture', False) for call in decoder.call_args_list))
                self.assertTrue(all(call.args[1] != '42' for call in prompt.call_args_list))
            rows = read_jsonl(root/'out/answers.jsonl')
            self.assertEqual(len(rows), 2)
            self.assertTrue(all('diagnostic_seconds' in row for row in rows))
            self.assertEqual({r['mode'] for r in rows}, {'abstract', 'direct'})
            self.assertTrue(json.loads((root/'out/summary.json').read_text())['complete'])
            inventory = json.loads((root/'out/outputs.json').read_text())
            entry = next(r for r in inventory['files'] if r['path'] == 'answers.jsonl')
            self.assertEqual(entry['sha256'], inference.file_hash(root/'out/answers.jsonl'))
            self.assertTrue((root/'out/answers.md').exists())
            review = root/'out/manual-review.csv'
            import csv
            with review.open(encoding='utf-8-sig', newline='') as stream:
                reviewed = list(csv.DictReader(stream))
            reviewed[0]['correct_manual'] = 'true'
            with review.open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=reviewed[0].keys())
                writer.writeheader()
                writer.writerows(reviewed)
            inference.report(root/'out', 2)
            self.assertIn('true', review.read_text(encoding='utf-8-sig'))


if __name__ == '__main__':
    unittest.main()
