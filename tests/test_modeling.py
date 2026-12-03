"""Verify tied token-row gradients, frozen base weights and adapter-independent CPU decoding with a tiny model."""

import types
from unittest.mock import patch
import unittest
import torch
from torch import nn
from abstract_cot_pilot.modeling import TokenRows, TokenHead, decode


class RowTests(unittest.TestCase):
    def test_rows_are_tied_and_base_frozen(self):
        base = nn.Embedding(20,8)
        head = nn.Linear(8,20,bias=False)
        head.weight = base.weight
        before = base.weight.detach().clone()
        rows = TokenRows(base,[18,19],0)
        output = TokenHead(head,rows)
        optimizer = torch.optim.SGD([rows.rows], lr=.1)
        hidden = rows(torch.tensor([[1,18,19]]))
        logits = output(hidden)
        torch.nn.functional.cross_entropy(logits.reshape(-1,20),torch.tensor([18,19,1])).backward()
        self.assertIsNone(base.weight.grad)
        self.assertGreater(rows.rows.grad.abs().sum().item(),0)
        old_rows = rows.rows.detach().clone()
        optimizer.step()
        self.assertTrue(torch.equal(before,base.weight))
        self.assertFalse(torch.equal(old_rows,rows.rows))
        self.assertIs(output.embedding.rows, rows.rows)
        self.assertTrue(torch.equal(rows(torch.tensor([1])),base(torch.tensor([1]))))
        self.assertTrue(torch.equal(output(hidden)[...,18:], torch.nn.functional.linear(hidden,rows.rows)))

    def test_greedy_decode_caches_and_stops(self):
        class Tiny(nn.Module):
            def __init__(self):
                super().__init__()
                self.device = torch.device('cpu')
                self.calls = []
            def forward(self, **kw):
                self.calls.append((kw['input_ids'].shape[1],kw['attention_mask'].shape[1]))
                logits = torch.zeros((1,kw['input_ids'].shape[1],5))
                logits[0,-1,2 if len(self.calls)==1 else 3] = 10
                return types.SimpleNamespace(logits=logits,past_key_values=('cache',))
        model=Tiny()
        tokens,metrics,_=decode(model,[0,1],[2,3],10,{3})
        self.assertEqual(tokens,[2,3])
        self.assertEqual(model.calls,[(2,2),(1,3)])
        self.assertEqual(metrics['finish_reason'],'stop')

    def test_timer_closes_before_diagnostics_and_no_per_token_sync(self):
        class Tiny(nn.Module):
            def __init__(self):
                super().__init__()
                self.device = torch.device('cpu')
            def forward(self, **kw):
                return types.SimpleNamespace(logits=torch.tensor([[[0., 2.]]]), past_key_values=None)
        with patch('abstract_cot_pilot.modeling.sync') as sync_mock, \
             patch('abstract_cot_pilot.modeling.time.perf_counter', side_effect=[10., 11., 13.]) as clock, \
             patch('abstract_cot_pilot.modeling.replay_predictors') as replay:
            def replay_after_timer(*args):
                self.assertEqual(clock.call_count, 3)
                return [torch.ones(2)]
            replay.side_effect = replay_after_timer
            _, metrics, vectors = decode(Tiny(), [0], [1], 5, set(), capture=True)
            self.assertEqual(metrics['seconds'], 3.)
            self.assertEqual(metrics['ttft_seconds'], 1.)
            self.assertEqual(sync_mock.call_count, 3)
            self.assertEqual(len(vectors), 1)


if __name__ == '__main__':
    unittest.main()
