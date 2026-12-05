"""Unit tests for experiment-v7 trained_text condition, PROMPT bottleneck masking, decode parity, bad-code unlikelihood, and GRPO CoT anchor."""

import tempfile
import unittest
from pathlib import Path

import torch
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import grpo, modeling
from abstract_cot_pilot.protocol import ABS, BEGIN, CONDITIONS, END, PROMPT, code_names
from tests.test_v4_objectives import TinyTokenizerV4


class CharPromptTokenizer(TinyTokenizerV4):
    def apply_chat_template(self, messages, **kw):
        text = '|'.join(m['content'] for m in messages)
        return [10 + (ord(c) % 180) for c in text]

    def decode(self, tokens, skip_special_tokens=True):
        if len(tokens) == 1 and 10 <= tokens[0] < 190:
            # Reverse ASCII subset used in tests (printable range 32..126 -> 10+(c%180) maps 32..126 uniquely)
            val = tokens[0] - 10
            return chr(val) if 32 <= val <= 126 else ''
        return super().decode(tokens, skip_special_tokens=skip_special_tokens)


class V7ObjectivesTests(unittest.TestCase):
    def test_trained_text_in_conditions(self):
        self.assertIn('trained_text', CONDITIONS)
        self.assertEqual(len(CONDITIONS), 5)

    def test_blocked_prompt_indices_modes(self):
        tok = CharPromptTokenizer()
        q = 'Find ratio when $x + 5 = 12$ and radius is 3.'
        p_ids = modeling.prompt_ids(tok, q, 'DIRECT')
        self.assertEqual(modeling.blocked_prompt_indices(tok, q, {'answer_prompt_mask_mode': 'none'}, p_ids), [])
        all_idx = modeling.blocked_prompt_indices(tok, q, {'answer_prompt_mask_mode': 'all'}, p_ids)
        self.assertEqual(all_idx, list(range(len(p_ids))))
        num_idx = modeling.blocked_prompt_indices(tok, q, {'answer_prompt_mask_mode': 'numbers'}, p_ids)
        self.assertGreater(len(num_idx), 0)
        self.assertLess(len(num_idx), len(p_ids))
        masked_chars = ''.join(tok.decode([p_ids[i]]) for i in num_idx)
        self.assertIn('5', masked_chars)
        self.assertIn('3', masked_chars)
        unmasked_chars = ''.join(tok.decode([p_ids[i]]) for i in range(len(p_ids)) if i not in set(num_idx))
        self.assertIn('Find ratio', unmasked_chars)

    def test_decode_masked_answer_matches_4d_attention_bias(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = CharPromptTokenizer()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64}
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            model.eval()
            begin, end = tok.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
            pre_prompt = [10, 11, 12, 13, 14]
            codes = [234, 235, 236]
            blocked = [1, 2]
            full_ids = pre_prompt + [begin] + codes + [end]
            segs = [PROMPT] * len(pre_prompt) + [BEGIN] + [ABS] * len(codes) + [END]
            bias = modeling.attention_bias(segs, False, torch.device('cpu'), model.dtype, blocked_cols=blocked)
            base_m = model.get_base_model()
            with torch.inference_mode():
                out_ref = base_m.model(input_ids=torch.tensor([full_ids]), attention_mask=bias,
                                       output_hidden_states=True, use_cache=False)
                hid = out_ref.hidden_states
                ref_tok = int(model.get_output_embeddings()(hid[-1][0, -1, :]).float()[:234].argmax().item())
            # Changing blocked PROMPT tokens cannot leak directly into [end] at Layer 1,
            # while flowing indirectly through ABS into [end] at the final layer.
            changed_ids = list(full_ids)
            changed_ids[1] = 77
            changed_ids[2] = 88
            with torch.inference_mode():
                hid_chg = base_m.model(input_ids=torch.tensor([changed_ids]), attention_mask=bias,
                                       output_hidden_states=True, use_cache=False).hidden_states
                delta_layer1_end = float((hid[1][0, -1] - hid_chg[1][0, -1]).abs().max().item())
                delta_final_end = float((hid[-1][0, -1] - hid_chg[-1][0, -1]).abs().max().item())
            self.assertLess(delta_layer1_end, 1e-5)
            self.assertGreater(delta_final_end, 0.0)

            out_toks1, _, _ = modeling.decode_masked_answer(
                model, pre_prompt + [begin] + codes, end, blocked, list(range(234)), 1, {tok.eos_token_id},
            )
            self.assertEqual(out_toks1[0], ref_tok)

    def test_bad_code_unlikelihood_and_grpo_cot_anchor(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base)
            tok = CharPromptTokenizer()
            cfg = {'model': str(base), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 256,
                   'supervise_delimiters': False, 'supervise_end': True,
                   'balance_losses': True, 'abstract_loss_weight': 0.25,
                   'answer_prompt_mask_mode': 'numbers',
                   'counterfactual_margin_weight': 0.5, 'counterfactual_margin': 0.75,
                   'answer_logit_cf_weight': 0.5, 'answer_logit_cf_margin': 0.6,
                   'bad_code_unlikelihood_weight': 0.5,
                   'grpo_cot_anchor_weight': 0.5, 'grpo_kl_coef': 0.04, 'max_grad_norm': 1.0}
            model, emb = modeling.load_model(cfg, tok, device='cpu')
            model.train()
            row = {'id': 'q1', 'problem': 'Solve x+5=12', 'solution': 'x=7\n', 'gold': '7'}
            cb_ids = tok.convert_tokens_to_ids(code_names(64) + ['<endabstract>'])
            b_cols = modeling.blocked_prompt_indices(tok, row['problem'], cfg)
            batch = modeling.make_batch(tok, row, [234, 235, 236, 237], cfg, True)
            loss, detail = modeling.loss_parts(model, batch, True, balance_losses=True,
                                               abstract_loss_weight=0.25, codebook_ids=cb_ids,
                                               return_aux=True, blocked_cols=b_cols)
            aux_loss, aux_detail = modeling.compute_v4_aux_loss(
                model, tok, row, [234, 235, 236, 237], [240, 241, 242, 243], detail['_aux'][0],
                cfg, seed=67, codebook_ids=cb_ids[:-1], normal_vocab_size=234,
                bottleneck=True, blocked_cols=b_cols,
            )
            self.assertIn('bad_code_unlikelihood', aux_detail)
            self.assertIn('bad_p_gold_mean', aux_detail)
            (loss + aux_loss).backward()
            model.zero_grad(set_to_none=True)

            named = grpo._trainable_state(model)
            ref = grpo._snapshot_cpu(named)
            opt = torch.optim.AdamW([{'params': [p for _, p in named], 'lr': 1e-4}])
            abs_t = torch.tensor(cb_ids, dtype=torch.long)
            norm_t = torch.tensor(list(range(234)), dtype=torch.long)
            stop_m = torch.tensor([t == cb_ids[-1] for t in cb_ids], dtype=torch.bool)
            rollouts = [
                {'abs_prefix': [10, 11], 'blocked_cols': b_cols, 'raw_abs': [234, cb_ids[-1]], 'codes': [234], 'end_id': cb_ids[-1], 'ans_tokens': [15, tok.eos_token_id], 'reward': 1.0},
                {'abs_prefix': [10, 11], 'blocked_cols': b_cols, 'raw_abs': [235, cb_ids[-1]], 'codes': [235], 'end_id': cb_ids[-1], 'ans_tokens': [15, tok.eos_token_id], 'reward': 1.0},
            ]
            cot_b = modeling.make_cot_batch(tok, row, cfg)
            st = grpo._grpo_update_step(model, opt, ref, rollouts, cfg, abs_t, norm_t, stop_m, cot_batch=cot_b)
            self.assertTrue(st['skipped'])
            self.assertIsNotNone(st['cot_anchor_loss'])

            # cot_anchor_mode='self_kl' omits eos and yields finite KL <= small init divergence with nonzero grads
            sk_b = modeling.make_cot_batch(tok, row, cfg, include_eos=False, max_cot_tokens=32)
            self.assertIsNotNone(sk_b)
            self.assertNotIn(tok.eos_token_id, sk_b[0])
            kl_loss, kl_det = modeling.cot_self_kl_loss(model, [sk_b], normal_vocab_size=234)
            self.assertTrue(torch.isfinite(kl_loss))
            self.assertLess(kl_det['cot_self_kl'], 1e-4)  # LoRA B is zero-init at start
            cfg_sk = dict(cfg, cot_anchor_mode='self_kl')
            st2 = grpo._grpo_update_step(model, opt, ref, rollouts, cfg_sk, abs_t, norm_t, stop_m, cot_batch=sk_b)
            self.assertIn('cot_anchor_loss', st2)
            self.assertIsNotNone(st2['cot_anchor_loss'])


if __name__ == '__main__':
    unittest.main()
