"""Unit tests for experiment-v4 objectives: counterfactual margin, teacher CoT distillation, frequency penalty, and SymPy-gated GRPO."""

import tempfile
import types
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import grpo, modeling, vllm_backend
from abstract_cot_pilot.protocol import code_names


class TinyTokenizerV4:
    eos_token_id = 0

    def __len__(self):
        return 300

    def convert_tokens_to_ids(self, names):
        mapping = {name: 234 + i for i, name in enumerate(code_names(64) + ['<beginabstract>', '<endabstract>'])}
        return [mapping[n] for n in names]

    def encode(self, text, **kw):
        if 'Final Answer' in text:
            return [110, 111]
        return [102, 103] if text.endswith('\n') else [104, 105]

    def decode(self, tokens, skip_special_tokens=True):
        return '\\boxed{42}' if tokens and tokens[0] % 2 == 0 else '\\boxed{99}'

    def apply_chat_template(self, messages, **kw):
        return [100, 101]


class V4ObjectivesTests(unittest.TestCase):
    def test_corrupt_codes_changes_sequence(self):
        codes = [234, 235, 236, 237]
        donor = [250, 251]
        out_shuf = modeling.corrupt_codes(codes, list(range(234, 298)), donor_codes=None, seed=7)
        out_donor = modeling.corrupt_codes(codes, list(range(234, 298)), donor_codes=donor, seed=1)
        self.assertNotEqual(out_shuf, codes)
        self.assertEqual(len(out_shuf), len(codes))
        self.assertNotEqual(out_donor, codes)
        self.assertEqual(len(out_donor), len(codes))

    def test_frequency_penalty_breaks_greedy_ping_pong(self):
        scores = torch.zeros(10)
        scores[1] = 3.0
        penalized = modeling._apply_repetition_penalty(scores, {1: 12}, penalty=1.0, frequency_penalty=0.5)
        self.assertAlmostEqual(float(penalized[1]), -3.0, places=5)

    def test_counterfactual_and_teacher_losses_finite_grads(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = TinyTokenizerV4()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64,
                   'supervise_delimiters': False, 'supervise_end': True,
                   'balance_losses': True, 'abstract_loss_weight': 0.25,
                   'counterfactual_margin_weight': 0.5, 'counterfactual_margin': 0.5,
                   'teacher_logit_kl_weight': 0.25, 'teacher_hidden_align_weight': 0.1,
                   'teacher_kl_temp': 1.5}
            model, emb = modeling.load_model(cfg, tok, device='cpu')
            model.train()
            row = {'id': 'q1', 'problem': 'x+1=2', 'solution': 'x=1\n', 'gold': '1'}
            cb_ids = tok.convert_tokens_to_ids(code_names(64) + ['<endabstract>'])
            batch = modeling.make_batch(tok, row, [234, 235, 236, 237], cfg, True)
            loss, detail = modeling.loss_parts(model, batch, True, balance_losses=True,
                                               abstract_loss_weight=0.25, codebook_ids=cb_ids, return_aux=True)
            aux_loss, aux_detail = modeling.compute_v4_aux_loss(
                model, tok, row, [234, 235, 236, 237], [240, 241, 242, 243], detail['_aux'][0],
                cfg, seed=67, codebook_ids=cb_ids[:-1], normal_vocab_size=234,
            )
            self.assertIn('cf_loss', aux_detail)
            self.assertIn('teacher_kl_loss', aux_detail)
            self.assertIn('teacher_hidden_cos', aux_detail)
            total = loss + aux_loss
            total.backward()
            self.assertTrue(torch.isfinite(total))
            self.assertIsNotNone(emb.rows.grad)
            self.assertGreater(float(emb.rows.grad.abs().sum()), 0.0)

    def test_grpo_uncertain_judge_gating_and_cf_bonus(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = TinyTokenizerV4()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64,
                   'grpo_group_size': 2, 'grpo_max_abstract_tokens': 5, 'grpo_max_answer_tokens': 4,
                   'min_grpo_abstract_tokens': 2, 'grpo_judge_enabled': True, 'grpo_reward_mode': 'hybrid',
                   'grpo_judge_only_when_uncertain': True, 'grpo_counterfactual_weight': 1.0,
                   'abstract_frequency_penalty': 0.25}
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            code_ids = tok.convert_tokens_to_ids(code_names(64))
            begin, end = tok.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
            normal_ids = list(range(234))

            # Gold '999' guarantees 0 SymPy hits -> Groq must be called
            called = {'n': 0}
            def fake_judge(*args, **kwargs):
                called['n'] += 1
                return [3.0, 1.0], {'used': True, 'judge_seconds': 0.1}

            with patch.object(grpo, 'score_group_with_groq', side_effect=fake_judge):
                row_miss = {'id': 'm1', 'problem': 'p', 'solution': 's', 'gold': '999'}
                grpo._generate_group(model, tok, row_miss, cfg, 0, code_ids, normal_ids, begin, end)
            self.assertEqual(called['n'], 1)

            # Gold '42' or '99' depending on decode -> at least 1 SymPy hit if we patch verify
            called['n'] = 0
            with patch.object(grpo, 'score_group_with_groq', side_effect=fake_judge), \
                 patch.object(grpo, 'score_rollout', return_value=(1.0, {'correct': True, 'verified': True, 'extracted': '42', 'reason': 'exact'})):
                row_hit = {'id': 'h1', 'problem': 'p', 'solution': 's', 'gold': '42'}
                r_hit = grpo._generate_group(model, tok, row_hit, cfg, 1, code_ids, normal_ids, begin, end)
            self.assertEqual(called['n'], 0)
            self.assertEqual(r_hit[0]['judge_meta'].get('reason'), 'sympy_sufficient')


class VllmFreqPenaltyTest(unittest.IsolatedAsyncioTestCase):
    async def test_stream_decode_passes_frequency_penalty(self):
        class Engine:
            async def generate(self, prompt, params, request_id):
                self.params = params
                yield types.SimpleNamespace(outputs=[types.SimpleNamespace(token_ids=[2], finish_reason='stop')])

        eng = Engine()
        await vllm_backend.stream_decode(
            eng, [8], [2], 2, {2}, params_type=lambda **kw: kw, delta='DELTA',
            repetition_penalty=1.15, frequency_penalty=0.25,
        )
        self.assertEqual(eng.params['repetition_penalty'], 1.15)
        self.assertEqual(eng.params['frequency_penalty'], 0.25)


if __name__ == '__main__':
    unittest.main()
