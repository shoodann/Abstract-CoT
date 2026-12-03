"""Test vLLM streaming timing and token constraints without importing or loading a real engine."""
import types
import unittest
from unittest.mock import patch
from abstract_cot_pilot.vllm_backend import stream_decode

class StreamTests(unittest.IsolatedAsyncioTestCase):
    async def test_delta_ttft_skips_empty_updates(self):
        class Engine:
            async def generate(self, prompt, params, request_id):
                self.prompt, self.params = prompt, params
                for ids, reason in [([], None), ([2], None), ([3], 'stop')]:
                    yield types.SimpleNamespace(outputs=[types.SimpleNamespace(token_ids=ids, finish_reason=reason)])
        engine = Engine()
        with patch('abstract_cot_pilot.vllm_backend.time.perf_counter', side_effect=[10., 11., 13.]):
            tokens, metrics = await stream_decode(engine, [8,9], [2,3], 4, {3},
                                       params_type=lambda **kw: kw, delta='DELTA')
        self.assertEqual(tokens, [2,3])
        self.assertEqual(metrics['ttft_seconds'], 1.)
        self.assertEqual(metrics['seconds'], 3.)
        self.assertEqual(engine.prompt, {'prompt_token_ids': [8,9]})
        self.assertEqual(engine.params['temperature'], 0.)
        self.assertEqual(engine.params['allowed_token_ids'], [2,3])
        self.assertEqual(engine.params['stop_token_ids'], [3])
        self.assertEqual(engine.params['output_kind'], 'DELTA')

    async def test_bad_token_fails_instead_of_saving_success(self):
        class Engine:
            async def generate(self, *args, **kw):
                yield types.SimpleNamespace(outputs=[types.SimpleNamespace(token_ids=[99], finish_reason='stop')])
        with self.assertRaises(RuntimeError):
            await stream_decode(Engine(), [1], [2], 1, set(), params_type=lambda **kw: kw, delta='DELTA')

    async def test_incomplete_stream_fails(self):
        class Engine:
            async def generate(self, *args, **kw):
                yield types.SimpleNamespace(outputs=[types.SimpleNamespace(token_ids=[2], finish_reason=None)])
        with self.assertRaises(RuntimeError):
            await stream_decode(Engine(), [1], [2], 1, set(), params_type=lambda **kw: kw, delta='DELTA')

    async def test_worker_keeps_two_token_phases_and_shuts_down(self):
        import json
        import sys
        import tempfile
        from pathlib import Path
        from unittest.mock import AsyncMock, MagicMock
        from abstract_cot_pilot.vllm_backend import worker
        engine = types.SimpleNamespace(shutdown=MagicMock())
        modules = {}
        for name in ['vllm', 'vllm.engine', 'vllm.engine.arg_utils', 'vllm.v1', 'vllm.v1.engine', 'vllm.v1.engine.async_llm']:
            modules[name] = types.ModuleType(name)
            modules[name].__path__ = []
        modules['vllm.engine.arg_utils'].AsyncEngineArgs = lambda **kw: kw
        modules['vllm.v1.engine.async_llm'].AsyncLLM = types.SimpleNamespace(from_engine_args=lambda args: engine)
        tokenizer = types.SimpleNamespace(eos_token_id=0, decode=lambda ids, **kw: str(ids),
                  convert_tokens_to_ids=lambda names: [84,85] if names == ['<beginabstract>','<endabstract>'] else list(range(20,84)))
        metrics = {'seconds': .0, 'ttft_seconds': .0, 'generated_tokens': 2, 'finish_reason': 'stop'}
        job = {'condition': 'trained_abstract', 'model': 'fake-merged', 'revision': None,
               'cfg': {'seed':67, 'max_text_tokens':4096, 'max_answer_tokens':1024,
                       'max_abstract_tokens':128, 'codebook_size':64},
               'engine': {'gpu_memory_utilization':.8, 'max_model_len':8192, 'concurrency':1, 'eager':False},
               'original_vocab_size':20,
               'questions':[{'id':'x','problem':'Solve the task','gold':'SECRET_GOLD'}]}
        with tempfile.TemporaryDirectory() as directory, patch.dict(sys.modules, modules), \
             patch('transformers.AutoTokenizer.from_pretrained', return_value=tokenizer), \
             patch('abstract_cot_pilot.modeling.prompt_ids', return_value=[1,2]), \
             patch('abstract_cot_pilot.modeling.load_model', side_effect=AssertionError('No HF model during vLLM generation')), \
             patch('abstract_cot_pilot.vllm_backend.stream_decode', new_callable=AsyncMock) as decode:
            decode.side_effect = [([4],metrics), ([20,85],metrics), ([4,2],metrics)]
            await worker(job, Path(directory))
            calls = decode.await_args_list
            self.assertEqual(calls[1].args[1], [1,2,84])
            self.assertEqual(calls[1].args[2], list(range(20,84))+[85])
            self.assertEqual(calls[2].args[1], [1,2,84,20,85])
            self.assertEqual(calls[2].args[2], list(range(20)))
            row = json.loads((Path(directory)/'answers.jsonl').read_text(encoding='utf-8'))
            self.assertEqual(row['abstract_ids'], [20])
            self.assertEqual(row['backend'], 'vllm')
            self.assertEqual(row['gold'], 'SECRET_GOLD')
            engine.shutdown.assert_called_once()
            engine.shutdown.reset_mock()
            decode.side_effect = RuntimeError('engine generation failure')
            failure_dir = Path(directory)/'failed'
            failure_dir.mkdir()
            with self.assertRaises(RuntimeError):
                await worker(job, failure_dir)
            engine.shutdown.assert_called_once()


if __name__ == '__main__':
    unittest.main()
