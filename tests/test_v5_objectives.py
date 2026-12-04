"""Unit tests for experiment-v5 symmetric counterfactual loss and donor hidden-state repulsion."""

import tempfile
import unittest
from pathlib import Path

import torch
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import modeling
from abstract_cot_pilot.protocol import code_names
from tests.test_v4_objectives import TinyTokenizerV4


class V5ObjectivesTests(unittest.TestCase):
    def test_symmetric_counterfactual_and_state_repulsion_bottleneck_true(self):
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
                   'cf_state_repulsion_weight': 0.3, 'cf_state_repulsion_max_cos': 0.85,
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
            self.assertIn('cf_loss', aux_detail)
            self.assertIn('cf_state_cos', aux_detail)
            self.assertIn('cf_state_repulsion', aux_detail)
            # With untrained/identical weights, symmetric good_cf vs bad_cf margin_gap should be near 0 (not artificially inflated by CoT leak)
            self.assertLess(abs(aux_detail['cf_margin_gap']), 0.5)
            total = loss + aux_loss
            total.backward()
            self.assertTrue(torch.isfinite(total))
            self.assertGreater(float(emb.rows.grad.abs().sum()), 0.0)


if __name__ == '__main__':
    unittest.main()
