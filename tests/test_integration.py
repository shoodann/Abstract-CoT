"""Exercise the actual Qwen3/PEFT mask, loss and adapter round-trip on a tiny randomly initialized CPU model without downloads."""

import json
import gc
import tempfile
import unittest
from pathlib import Path
import torch
from abstract_cot_pilot.modeling import attention_bias, load_model, loss_parts, loss_many, save_adapter
from abstract_cot_pilot.protocol import PROMPT, COT, ABS, END, ANSWER, allowed_edge, code_names


class MaskTests(unittest.TestCase):
    def test_profile_selection_excludes_oom_and_low_headroom(self):
        from abstract_cot_pilot.tuning import select_profile
        rows = [dict(passed=True, microbatch_size=1, peak_reserved_bytes=50, total_bytes=100, samples_per_second=2),
                dict(passed=True, microbatch_size=2, peak_reserved_bytes=80, total_bytes=100, samples_per_second=3),
                dict(passed=True, microbatch_size=4, peak_reserved_bytes=90, total_bytes=100, samples_per_second=4),
                dict(passed=False)]
        self.assertEqual(select_profile(rows)['microbatch_size'], 2)
        self.assertIsNone(select_profile([dict(passed=False)]))

    def test_vectorized_mask_matches_edge_contract(self):
        segments = [PROMPT, COT, COT, ABS, ABS, END, ANSWER, ANSWER]
        for bottleneck in [False, True]:
            actual = attention_bias(segments, bottleneck, 'cpu', torch.float32)[0, 0] == 0
            expected = torch.tensor([[allowed_edge(q, k, segments, bottleneck) for k in range(8)] for q in range(8)])
            self.assertTrue(torch.equal(actual, expected))


class TinyTokenizer:
    def __len__(self):
        return 300

    def convert_tokens_to_ids(self, names):
        mapping = {name: 234+i for i, name in enumerate(code_names(64)+['<beginabstract>', '<endabstract>'])}
        return [mapping[name] for name in names]

    def save_pretrained(self, path):
        (path/'tiny-tokenizer.json').write_text(json.dumps({'vocab_size': 300}))


class QwenIntegrationTests(unittest.TestCase):
    def test_real_mask_gradients_and_lora_roundtrip(self):
        from transformers import Qwen3Config, Qwen3ForCausalLM
        from abstract_cot_pilot.validation import check_actual_mask
        import peft
        with tempfile.TemporaryDirectory() as temporary:
            base_path = Path(temporary)/'base'
            base = Qwen3ForCausalLM(Qwen3Config(vocab_size=300, hidden_size=32, intermediate_size=64,
                        num_hidden_layers=2, num_attention_heads=4, num_key_value_heads=2,
                        head_dim=8, tie_word_embeddings=True))
            base.save_pretrained(base_path)
            cfg = {'model': str(base_path), 'model_revision': 'main', 'attention': 'sdpa',
                   'seed': 67, 'codebook_size': 64, 'lora_rank': 2, 'lora_alpha': 4}
            tokenizer = TinyTokenizer()
            model, rows = load_model(cfg, tokenizer, device='cpu')
            self.assertTrue(all(r['passed'] for r in check_actual_mask(model)))
            batch = ([100, 101, 102, 298, 234, 299, 103, 104],
                     [PROMPT, PROMPT, COT, ABS, ABS, END, ANSWER, ANSWER],
                     [False, False, False, False, True, False, True, True])
            # Compare selected-position head loss AND parameter gradients to the full-logit reference.
            model.eval()
            selected_loss, _ = loss_parts(model, batch, True)
            trainable = [p for p in model.parameters() if p.requires_grad]
            sparse_grads = torch.autograd.grad(selected_loss, trainable)
            full_inputs = torch.tensor([batch[0]])
            full_mask = attention_bias(batch[1], True, 'cpu', torch.float32)
            full_logits = model(input_ids=full_inputs, attention_mask=full_mask, use_cache=False).logits[0, :-1]
            target_mask = torch.tensor(batch[2][1:])
            full_loss = torch.nn.functional.cross_entropy(full_logits[target_mask], torch.tensor(batch[0][1:])[target_mask])
            full_grads = torch.autograd.grad(full_loss, trainable)
            self.assertTrue(torch.allclose(selected_loss, full_loss, atol=1e-6, rtol=1e-6))
            for left, right in zip(sparse_grads, full_grads):
                self.assertTrue(torch.allclose(left, right, atol=2e-6, rtol=2e-5))
            del selected_loss, sparse_grads, full_logits, full_loss, full_grads, trainable
            original = rows.base.weight.detach().clone()
            optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=.01)
            model.train()
            loss, _ = loss_parts(model, batch, True)
            loss.backward()
            self.assertGreater(rows.rows.grad.abs().sum().item(), 0)
            self.assertTrue(any(p.grad is not None and p.grad.abs().sum() > 0
                                for name, p in model.named_parameters() if 'lora_' in name))
            optimizer.step()
            self.assertTrue(torch.equal(original, rows.base.weight))
            model.eval()
            inputs = torch.tensor([[100, 234, 299]])
            with torch.no_grad():
                expected = model(input_ids=inputs).logits
            shorter = tuple(part[:6] + part[7:] for part in batch)
            with torch.no_grad():
                one, _ = loss_parts(model, batch, True)
                two, _ = loss_parts(model, shorter, True)
                combined, _ = loss_many(model, [batch, shorter], True)
            self.assertTrue(torch.allclose(combined, (one+two)/2, atol=1e-5, rtol=1e-5))
            from abstract_cot_pilot.runner import checkpoint as save_training_checkpoint
            checkpoint = save_training_checkpoint(model, rows, tokenizer, optimizer,
                          {'updates': 1, 'phase': 0, 'cursor': 1, 'complete': False}, Path(temporary)/'run')
            saved_training = torch.load(checkpoint/'training.pt', weights_only=True)
            self.assertEqual(saved_training['python_rng'], __import__('random').getstate())
            self.assertTrue(torch.equal(saved_training['torch_rng'], torch.get_rng_state()))
            self.assertTrue((Path(temporary)/'run/latest.json').exists())
            restored, restored_rows = load_model(cfg, tokenizer, device='cpu', adapter=checkpoint)
            restored.eval()
            with torch.no_grad():
                actual = restored(input_ids=inputs).logits
            self.assertTrue(torch.equal(rows.rows, restored_rows.rows))
            self.assertTrue(torch.allclose(expected, actual, atol=1e-6, rtol=1e-6))
            from abstract_cot_pilot.modeling import decode
            cached, metrics, _ = decode(restored, [100, 234, 299], list(range(234)), 3, set())
            self.assertEqual(len(cached), 3)
            self.assertTrue(metrics['ttft_seconds'] > 0)
            from abstract_cot_pilot.exporting import merge_model
            merged = merge_model(restored)
            with torch.no_grad():
                after_merge = merged(input_ids=inputs).logits
            self.assertTrue(torch.allclose(actual, after_merge, atol=1e-5, rtol=1e-5))
            self.assertFalse(any('lora_' in name for name, _ in merged.named_parameters()))
            merged_path = Path(temporary)/'merged'
            merged.save_pretrained(merged_path)
            standard = Qwen3ForCausalLM.from_pretrained(merged_path)
            standard.eval()
            with torch.no_grad():
                reloaded = standard(input_ids=inputs).logits
            self.assertTrue(torch.allclose(after_merge, reloaded, atol=1e-5, rtol=1e-5))
            _, _, merged_states = decode(standard, [100, 234, 299], list(range(234)), 2, set(), capture=True)
            self.assertEqual(len(merged_states), 2)
            self.assertEqual(merged_states[0].dtype, torch.float32)
            del merged, standard, after_merge, reloaded
            del base, model, rows, optimizer, restored, restored_rows, loss, expected, actual
            gc.collect()


if __name__ == '__main__':
    unittest.main()
