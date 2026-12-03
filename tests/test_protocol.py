"""Test data isolation, exact mask boundaries, loss selection and durable result recovery using small CPU inputs."""

import json
import random
import tempfile
import unittest
from pathlib import Path
from abstract_cot_pilot.protocol import *


class ProtocolTests(unittest.TestCase):
    def test_alphabet(self):
        names = code_names(64)
        self.assertEqual(names[-1], '<token_64>')
        self.assertEqual(len(set(names)), 64)
        self.assertEqual(names[0], '<token_1>')

    def test_nested_gold(self):
        self.assertEqual(boxed(r'Answer: \boxed{\frac{3}{7}}.'), r'\frac{3}{7}')
        self.assertEqual(boxed(r'\boxed{2} then \boxed{3}'), '3')
        self.assertIsNone(boxed('No final answer'))

    def test_splits(self):
        train = [{'problem':str(i)} for i in range(40)]
        test = [{'problem':str(i)} for i in range(35,60)]
        result = choose_splits(train, test, 20, 5, 10, 67)
        sets = [{r['problem'] for r in result[k]} for k in ['train','validation','test']]
        self.assertFalse(sets[0]&sets[1] or sets[0]&sets[2] or sets[1]&sets[2])
        self.assertEqual(result, choose_splits(train,test,20,5,10,67))

    def test_first_answer_boundary(self):
        ids, segments, targets = layout([10],[11,12],[13,14],15,16,[17],18,True)
        end = segments.index(END)
        answer = segments.index(ANSWER)
        self.assertEqual(answer-1, end)
        self.assertFalse(allowed_edge(end,1,segments,True))
        self.assertFalse(allowed_edge(answer,1,segments,True))
        self.assertTrue(allowed_edge(segments.index(ABS)+1,1,segments,True))
        self.assertTrue(allowed_edge(end,end-1,segments,True))
        self.assertFalse(allowed_edge(end,answer,segments,True))
        self.assertTrue(allowed_edge(end,1,segments,False))

    def test_loss_mask(self):
        ids, segments, targets = layout([10],[11],[12,13],14,15,[16,17],18,True)
        target_ids = [i for i, yes in zip(ids, targets) if yes]
        self.assertEqual(target_ids,[12,13,16,17,18])

    def test_random_initialization(self):
        codes = random_codes('a b c d\ne f g h', str.split, [11,12,13], 128, random.Random(1))
        self.assertTrue(2 <= len(codes) <= 4)
        self.assertTrue(set(codes) <= {11,12,13})

    def test_torn_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/'answers.jsonl'
            append_jsonl(p, {'id':1})
            with p.open('ab') as f:
                f.write(b'{"id":')
            self.assertEqual(read_jsonl(p),[{'id':1}])
            append_jsonl(p,{'id':2})
            self.assertEqual(read_jsonl(p),[{'id':1},{'id':2}])

    def test_valid_unterminated_jsonl(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'answers.jsonl'
            p.write_text('{"id":1}',encoding='utf-8')
            append_jsonl(p,{'id':2})
            self.assertEqual(read_jsonl(p),[{'id':1},{'id':2}])

    def test_insufficient_data_is_error(self):
        with self.assertRaises(ValueError):
            choose_splits([],[],10,5,25,0)


if __name__ == '__main__':
    unittest.main()
