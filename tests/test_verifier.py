"""Unit tests for the deterministic symbolic mathematical equivalence verifier."""

import unittest

from abstract_cot_pilot.verifier import extract_candidate, verify_math_answer


class VerifierTests(unittest.TestCase):
    def test_exact_arithmetic_and_fractions(self):
        self.assertTrue(verify_math_answer('The value is \\boxed{3980025}.', '1995^2')[0])
        self.assertTrue(verify_math_answer('Therefore \\frac{841}{435}.', '\\frac{29}{15}')[0])
        self.assertTrue(verify_math_answer('29/15', '\\frac{29}{15}')[0])

    def test_prose_extraction_and_bold_answer(self):
        self.assertTrue(verify_math_answer('**Answer: 24**', '24')[0])
        self.assertTrue(verify_math_answer('So the final answer is $\\sqrt{12}$.', '2\\sqrt{3}')[0])
        self.assertEqual(extract_candidate('First compute \\boxed{7}, wait actually \\boxed{9}.'), '9')

    def test_intervals_ratios_tuples_and_functions(self):
        self.assertTrue(verify_math_answer('(0,1]', '(0, 1]')[0])
        self.assertFalse(verify_math_answer('(0, 1)', '(0, 1]')[0])
        self.assertTrue(verify_math_answer('1:2', '\\frac{1}{2}')[0])
        self.assertTrue(verify_math_answer('(6/2, -2)', '(3, -2)')[0])
        self.assertFalse(verify_math_answer('(-2, 3)', '(3, -2)')[0])
        self.assertTrue(verify_math_answer('f(x) = 3x + 1', '3x+1')[0])

    def test_mismatches_and_malformed_inputs(self):
        self.assertFalse(verify_math_answer('', '5')[0])
        self.assertFalse(verify_math_answer('no answer here', '42')[0])
        self.assertFalse(verify_math_answer('\\boxed{\\frac{1}{}}', '1')[0])
        self.assertFalse(verify_math_answer('2x + 3', '2x + 4')[0])

    def test_v4_discovered_format_cases(self):
        self.assertTrue(verify_math_answer('The measure of the angle is 36 degrees.', '36^\\circ')[0])
        self.assertFalse(verify_math_answer('120^\\circ, 60^\\circ', '120^\\circ')[0])
        self.assertTrue(verify_math_answer('Therefore, A = 2.\n\n### Final Answer: **C, E**', '\\text{C,E}')[0])
        self.assertTrue(verify_math_answer('$$\\boxed{\\frac{1}{2} + \\frac{1}{\\sqrt{2}}}$$', '\\frac{1 + \\sqrt{2}}{2}')[0])
        self.assertTrue(verify_math_answer('0 \\le f(x,y,z) \\le \\frac{343}{27}', '\\left[0,\\frac{343}{27}\\right]')[0])
        self.assertTrue(verify_math_answer('Solving, $c = 6 + 4 = 10$. Thus, Chris is 10 years old.', '10')[0])
        self.assertTrue(verify_math_answer('Frederick will have $\\$3800$ when he is 18 years old.', '\\$3800')[0])
        self.assertTrue(verify_math_answer('$$\\boxed{5.4}$$', '5.4 \\text{ cents}')[0])
        self.assertTrue(verify_math_answer('\\text{C}, \\text{E}', '\\text{C,E}')[0])


if __name__ == '__main__':
    unittest.main()
