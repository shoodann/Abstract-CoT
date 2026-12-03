"""Unit tests for BEGIN bottleneck blocking, balanced loss, batched decoding, and constrained GRPO."""

import json
import random
import tempfile
import unittest
from pathlib import Path

import torch
from torch.nn import functional as F
from transformers import Qwen3Config, Qwen3ForCausalLM

from abstract_cot_pilot import grpo, modeling, runner
from abstract_cot_pilot.protocol import ANSWER, BEGIN, COT, END, allowed_edge, code_names, layout, random_codes, read_jsonl, write_json


class TinyTokenizer:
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

    def save_pretrained(self, path):
        (path / 'tiny-tokenizer.json').write_text('{}')


class GrpoAndProtocolV2Tests(unittest.TestCase):
    def test_begin_segment_blocks_empty_cot_leak(self):
        ids, segs, _ = layout([10], [11], [], 12, 13, [14], 15, True)
        self.assertEqual(segs, [0, 1, 2, 4, 5, 5])  # PROMPT, COT, BEGIN, END, ANSWER, ANSWER
        begin_pos = segs.index(BEGIN)
        end_pos = segs.index(END)
        ans_pos = segs.index(ANSWER)
        self.assertFalse(allowed_edge(end_pos, begin_pos, segs, True))
        self.assertFalse(allowed_edge(ans_pos, begin_pos, segs, True))
        self.assertTrue(allowed_edge(ans_pos, end_pos, segs, True))

    def test_random_codes_scale_and_minimum(self):
        codes = random_codes('one two three\nfour five six', str.split, [11, 12, 13], 128, random.Random(7),
                             minimum=8, scale=3)
        self.assertEqual(len(codes), 8)
        self.assertTrue(set(codes) <= {11, 12, 13})

    def test_balanced_loss_weights_answer_and_abstract(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_path = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base_path)
            cfg = {'model': str(base_path), 'model_revision': 'main', 'attention': 'sdpa',
                   'seed': 67, 'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64,
                   'supervise_delimiters': False, 'supervise_end': True}
            tok = TinyTokenizer()
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            ids, segs, tgts = layout([100, 101], [102, 103], [234, 235, 236, 237], 298, 299, [104, 105], 0, True)
            loss, stats = modeling.loss_parts(model, (ids, segs, tgts), True,
                                              balance_losses=True, abstract_loss_weight=0.25)
            expected = stats['answer_loss'] + 0.25 * stats['abstract_loss']
            self.assertAlmostEqual(loss.item(), expected, places=5)

    def test_decode_batch_min_tokens_and_constrained_log_probs(self):
        with tempfile.TemporaryDirectory() as tmp:
            base_path = Path(tmp) / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base_path)
            cfg = {'model': str(base_path), 'model_revision': 'main', 'attention': 'sdpa',
                   'seed': 67, 'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4}
            tok = TinyTokenizer()
            model, _ = modeling.load_model(cfg, tok, device='cpu')
            allowed = list(range(234, 298)) + [299]
            seqs, reasons = modeling.decode_batch(model, [100, 101, 298], allowed, max_tokens=5, stop_ids={299},
                                                  batch_size=3, sample=True, seeds=[1, 2, 3], min_tokens=3)
            self.assertEqual(len(seqs), 3)
            for s in seqs:
                self.assertGreaterEqual(len(s), 3)
                # Stop token cannot appear in positions 0, 1, 2 when min_tokens=3
                self.assertNotIn(299, s[:3])

            logits = torch.randn(4, 300)
            allowed_t = torch.tensor(allowed, dtype=torch.long)
            stop_m = torch.tensor([t == 299 for t in allowed], dtype=torch.bool)
            targets = torch.tensor([234, 235, 299, 236], dtype=torch.long)
            lp = grpo._constrained_log_probs(logits, targets, allowed_t, stop_m, mask_steps=2)
            # Manual check for row 0 (masked stop) and row 2 (unmasked stop).
            s0 = logits[0, allowed_t].float().clone()
            s0[stop_m] = float('-inf')
            self.assertAlmostEqual(lp[0].item(), F.log_softmax(s0, dim=-1)[0].item(), places=5)
            s2 = logits[2, allowed_t].float()
            self.assertAlmostEqual(lp[2].item(), F.log_softmax(s2, dim=-1)[len(allowed) - 1].item(), places=5)

    def test_grpo_kl_zero_and_checkpoint_resume(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base_path = root / 'base'
            Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                                         num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                                         head_dim=8, tie_word_embeddings=True)).save_pretrained(base_path)
            cfg = {'model': str(base_path), 'model_revision': 'main', 'attention': 'sdpa', 'seed': 67,
                   'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4, 'max_length': 64,
                   'supervise_delimiters': False, 'supervise_end': True,
                   'policy_iterations': 1, 'max_abstract_tokens': 4, 'max_answer_tokens': 4,
                   'validation_probes': 1, 'checkpoint_every_updates': 1, 'max_grad_norm': 1.0,
                   'grpo_enabled': True, 'grpo_steps': 2, 'grpo_group_size': 2,
                   'grpo_max_abstract_tokens': 4, 'grpo_max_answer_tokens': 4,
                   'min_grpo_abstract_tokens': 1, 'grpo_empty_penalty': 0.25,
                   'grpo_temp_abstract': 1.0, 'grpo_temp_answer': 1.0,
                   'grpo_kl_coef': 0.05, 'grpo_lora_lr': 1e-3, 'grpo_token_lr': 1e-3}
            rows = [{'id': f'q{i}', 'problem': 'p', 'solution': 's', 'gold': '42'} for i in range(4)]
            write_json(root / 'data/train.json', rows)
            write_json(root / 'data/validation.json', [rows[0]])
            tok = TinyTokenizer()
            model, emb = modeling.load_model(cfg, tok, device='cpu')

            # Smoke check step must produce finite stats.
            smoke_res = grpo.smoke_grpo_step(model, emb, tok, rows[0], cfg)
            self.assertTrue(smoke_res['passed'])

            # Check rollouts when policy == ref give KL == 0 before update.
            code_ids = tok.convert_tokens_to_ids(code_names(64))
            begin, end = tok.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
            special_set = set(emb.ids.tolist())
            normal_ids = [i for i in range(len(tok)) if i not in special_set]
            abs_t = torch.tensor(code_ids + [end], dtype=torch.long)
            norm_t = torch.tensor(normal_ids, dtype=torch.long)
            stop_m = torch.tensor([t == end for t in code_ids + [end]], dtype=torch.bool)
            rollouts = grpo._generate_group(model, tok, rows[0], cfg, 0, code_ids, normal_ids, begin, end)
            rollouts[0]['reward'] = 1.0
            rollouts[1]['reward'] = 0.0
            ref_snap = grpo._snapshot_cpu(grpo._trainable_state(model))
            opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-3)
            step_stats = grpo._grpo_update_step(model, opt, ref_snap, rollouts, cfg, abs_t, norm_t, stop_m)
            self.assertAlmostEqual(step_stats['kl'], 0.0, places=5)

            # Full run_grpo save + resume test across 1 -> 2 steps.
            def stop_at_ckpt(m, e, t, o, s, r):
                runner.checkpoint(m, e, t, o, s, r)
                if not s['complete']:
                    raise RuntimeError('stop_mid_grpo')

            init_state = {'stage': 'warmup', 'phase': 2, 'cursor': 0, 'updates': 2, 'complete': False}
            with self.assertRaisesRegex(RuntimeError, 'stop_mid_grpo'):
                grpo.run_grpo(model, emb, tok, rows, cfg, root, init_state, stop_at_ckpt,
                              lambda *a, **kw: None, resume_optimizer=False)
            latest = json.loads((root / 'latest.json').read_text(encoding='utf-8'))
            self.assertEqual(latest['state']['stage'], 'grpo')
            self.assertEqual(latest['state']['grpo_step'], 1)
            self.assertFalse(latest['state']['complete'])

            resumed_model, resumed_emb = modeling.load_model(cfg, tok, device='cpu', adapter=root / latest['path'])
            final_state = grpo.run_grpo(resumed_model, resumed_emb, tok, rows, cfg, root, latest['state'],
                                        runner.checkpoint, runner.validate, resume_optimizer=True)
            self.assertTrue(final_state['complete'])
            self.assertEqual(final_state['grpo_step'], 2)
            self.assertEqual(len(read_jsonl(root / 'grpo.jsonl')), 2)
            self.assertEqual(len(read_jsonl(root / 'validation.jsonl')), 1)


if __name__ == '__main__':
    unittest.main()
