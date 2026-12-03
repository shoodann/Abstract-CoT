"""Unit tests for v3 fixes: constrained codebook loss, marginal entropy, repetition penalty, CoT anchor, and Groq hybrid judge."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import torch
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import grpo, judge, modeling
from abstract_cot_pilot.protocol import code_names, layout


class TinyTokenizerV3:
    eos_token_id = 0

    def __len__(self):
        return 300

    def convert_tokens_to_ids(self, names):
        mapping = {name: 234 + i for i, name in enumerate(code_names(64) + ['<beginabstract>', '<endabstract>'])}
        return [mapping[n] for n in names]

    def encode(self, text, **kw):
        return [102, 103] if text.endswith('\n') else [104, 105]

    def decode(self, tokens, skip_special_tokens=True):
        return '\\boxed{42}' if tokens and tokens[0] % 2 == 0 else '\\boxed{99}'

    def apply_chat_template(self, messages, **kw):
        return [100, 101]


class JudgeAndV3Tests(unittest.TestCase):
    def test_parse_group_scores_and_clamping(self):
        self.assertEqual(judge.parse_group_scores('{"scores": [10, 5.5, -1, 12]}', 4), [10.0, 5.5, 0.0, 10.0])
        self.assertEqual(judge.parse_group_scores('```json\n{"scores": [2, 8]}\n```', 2), [2.0, 8.0])
        self.assertIsNone(judge.parse_group_scores('{"scores": [1]}', 2))
        self.assertIsNone(judge.parse_group_scores('not json', 2))

    def test_hybrid_reward_ordering_prevents_reward_hacking(self):
        cfg = {'grpo_empty_penalty': 2.5, 'grpo_diversity_weight': 0.6}
        r_exact_div = judge.combine_hybrid_reward(True, 'stop', 10.0, 16, 8, cfg)
        r_exact_mono = judge.combine_hybrid_reward(True, 'stop', 10.0, 16, 1, cfg)
        r_wrong_close_div = judge.combine_hybrid_reward(False, 'stop', 9.5, 16, 8, cfg)
        r_wrong_far = judge.combine_hybrid_reward(False, 'stop', 1.0, 16, 4, cfg)
        r_wrong_empty = judge.combine_hybrid_reward(False, 'stop', 1.0, 0, 0, cfg)
        self.assertGreater(r_exact_div, r_exact_mono)
        self.assertGreater(r_exact_mono, r_wrong_close_div)
        self.assertGreater(r_wrong_close_div, r_wrong_far)
        self.assertGreater(r_wrong_far, r_wrong_empty)

    def test_groq_client_mock_and_retry_on_429(self):
        import urllib.error
        calls = {'n': 0}

        def fake_post(url, headers, payload, timeout):
            calls['n'] += 1
            self.assertIn('Bearer test_secret', headers['Authorization'])
            if calls['n'] == 1:
                raise urllib.error.HTTPError(url, 429, 'rate limit', {'Retry-After': '0'}, None)
            return {'choices': [{'message': {'content': '{"scores": [9.5, 3.0]}'}}]}

        cfg = {'grpo_judge_model': 'llama-3.3-70b-versatile', 'grpo_judge_retries': 2}
        cands = [
            {'ans_text': '42', 'extracted': '42', 'verified': True, 'ans_reason': 'stop'},
            {'ans_text': '7', 'extracted': '7', 'verified': False, 'ans_reason': 'stop'},
        ]
        with patch.dict(os.environ, {'GROQ_API_KEY': 'test_secret'}):
            scores, meta = judge.score_group_with_groq('1+41=?', '41+1=42', '42', cands, cfg, request_fn=fake_post)
        self.assertEqual(scores, [9.5, 3.0])
        self.assertTrue(meta['used'])
        self.assertEqual(calls['n'], 2)

    def test_constrained_codebook_loss_and_diversity_entropy(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = TinyTokenizerV3()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64,
                   'supervise_delimiters': False, 'supervise_end': True}
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            cb_ids = tok.convert_tokens_to_ids(code_names(64) + ['<endabstract>'])
            ids, segs, tgts = layout([100, 101], [102, 103], [234, 235, 236, 237], 298, 299, [104, 105], 0, True)
            loss_no_div, st0 = modeling.loss_parts(model, (ids, segs, tgts), True,
                                                   balance_losses=True, abstract_loss_weight=0.25,
                                                   codebook_ids=cb_ids, codebook_balance_weight=0.0)
            loss_with_div, st1 = modeling.loss_parts(model, (ids, segs, tgts), True,
                                                     balance_losses=True, abstract_loss_weight=0.25,
                                                     codebook_ids=cb_ids, codebook_balance_weight=0.5)
            # Initial abstract CE over 65 tokens ~ ln(65) = 4.17, much lower than ln(300) = 5.70
            self.assertLess(st0['abstract_loss'], 4.8)
            self.assertGreaterEqual(st1['diversity_loss'], 0.0)
            self.assertGreater(loss_with_div.item(), loss_no_div.item())

    def test_cot_anchor_and_repetition_penalty_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = TinyTokenizerV3()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64}
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            cot_batch = modeling.make_cot_batch(tok, {'problem': 'p', 'solution': 'step\n'}, cfg)
            self.assertIsNotNone(cot_batch)
            loss, _ = modeling.loss_parts(model, cot_batch, False)
            self.assertTrue(torch.isfinite(loss))
            # Strong repetition penalty prevents greedy single-code collapse
            seq, _, _ = modeling.decode(model, [100, 101, 298], list(range(234, 298)) + [299], 6, {299},
                                        sample=False, repetition_penalty=100.0)
            codes_only = [t for t in seq if t != 299]
            self.assertEqual(len(codes_only), len(set(codes_only)))

    def test_grpo_group_uses_groq_scores(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = TinyTokenizerV3()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4,
                   'grpo_group_size': 2, 'grpo_max_abstract_tokens': 4, 'grpo_max_answer_tokens': 4,
                   'grpo_judge_enabled': True, 'grpo_judge_model': 'llama-3.3-70b-versatile',
                   'grpo_empty_penalty': 2.5, 'grpo_diversity_weight': 0.6,
                   'abstract_repetition_penalty': 1.25}
            model, emb = modeling.load_model(cfg, tok, device='cpu')
            code_ids = tok.convert_tokens_to_ids(code_names(64))
            begin, end = tok.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
            normal_ids = [i for i in range(len(tok)) if i not in set(emb.ids.tolist())]
            row = {'id': 'q0', 'problem': 'p', 'solution': 's', 'gold': '42'}
            fake = lambda u, h, p, t: {'choices': [{'message': {'content': '{"scores": [8.0, 2.0]}'}}]}
            with patch.dict(os.environ, {'GROQ_API_KEY': 'fake_key'}):
                rollouts = grpo._generate_group(model, tok, row, cfg, 0, code_ids, normal_ids, begin, end, request_fn=fake)
            self.assertEqual([r['judge_score'] for r in rollouts], [8.0, 2.0])
            self.assertTrue(rollouts[0]['judge_meta']['used'])

    def test_live_groq_api_if_key_configured(self):
        cfg = {
            'grpo_judge_base_url': 'https://api.groq.com/openai/v1',
            'grpo_judge_api_key_env': 'GROQ_API_KEY',
            'grpo_judge_api_key_file': '../groq-api.txt',
            'grpo_judge_model': 'openai/gpt-oss-120b',
            'grpo_judge_reasoning_effort': 'low',
            'grpo_judge_reasoning_format': 'hidden',
            'grpo_judge_max_completion_tokens': 512,
            'grpo_judge_timeout': 30,
            'grpo_judge_retries': 2,
        }
        if not judge.load_api_key(cfg):
            self.skipTest('Groq API key not configured in environment or ../groq-api.txt')
        res = judge.smoke_check_groq_judge(cfg)
        self.assertTrue(res['passed'], msg=f'Live Groq smoke check failed: {res}')


if __name__ == '__main__':
    unittest.main()
