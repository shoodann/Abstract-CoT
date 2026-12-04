"""Unit tests for experiment-v6 answer-logit counterfactual KL, prefix info gain, and no-repeat n-gram blocking."""

import tempfile
import unittest
from pathlib import Path

import torch
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import modeling
from abstract_cot_pilot.protocol import code_names
from tests.test_v4_objectives import TinyTokenizerV4


class V6ObjectivesTests(unittest.TestCase):
    def test_no_repeat_ngram_blocks_three_gram_cycle_without_blocking_stop(self):
        scores = torch.zeros(5)
        scores[0] = 10.0  # tok 100
        scores[1] = 5.0   # tok 101
        scores[4] = -2.0  # stop tok 999
        id_to_pos = {100: 0, 101: 1, 102: 2, 103: 3, 999: 4}
        stop_mask = torch.tensor([False, False, False, False, True])
        # Sequence emitted [100, 101, 100, 101]: tail is [100, 101], previously followed by 100
        seq = [100, 101, 100, 101]
        masked = modeling._mask_repeated_ngrams(scores, seq, id_to_pos, stop_mask, ngram_size=3)
        self.assertEqual(float(masked[0]), float('-inf'))
        self.assertEqual(float(masked[1]), 5.0)
        self.assertEqual(float(masked[4]), -2.0)

    def test_answer_logit_cf_and_prefix_info_gain_grads(self):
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
                   'counterfactual_margin_weight': 0.6, 'counterfactual_margin': 0.75,
                   'answer_logit_cf_weight': 0.8, 'answer_logit_cf_margin': 0.5,
                   'prefix_info_gain_weight': 0.4, 'prefix_info_gain_margin': 0.2,
                   'teacher_logit_kl_weight': 0.2, 'teacher_hidden_align_weight': 0.1,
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
                cfg, seed=67, codebook_ids=cb_ids[:-1], normal_vocab_size=234, bottleneck=True,
            )
            self.assertIn('answer_logit_sym_kl', aux_detail)
            self.assertIn('answer_logit_cf_loss', aux_detail)
            self.assertIn('prefix_gap', aux_detail)
            self.assertIn('prefix_info_loss', aux_detail)
            total = loss + aux_loss
            total.backward()
            self.assertTrue(torch.isfinite(total))
            self.assertGreater(float(emb.rows.grad.abs().sum()), 0.0)

    def test_pure_llm_judge_reward_not_capped_at_six(self):
        from abstract_cot_pilot import judge
        cfg = {'grpo_pure_llm_judge': True, 'grpo_empty_penalty': 2.5, 'grpo_diversity_weight': 0.6}
        r = judge.combine_hybrid_reward(False, 'stop', 10.0, 20, 8, cfg)
        self.assertAlmostEqual(r, 10.6, places=5)
        sys_p, usr_p = judge.build_group_prompt('Find 2+2', 'Very long unused solution...', '4', [{'ans_text': '4', 'ans_reason': 'stop'}])
        self.assertNotIn('Very long unused solution', usr_p)


if __name__ == '__main__':
    unittest.main()
