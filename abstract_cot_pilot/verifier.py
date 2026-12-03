"""Symbolic and multi-format mathematical answer extraction and equivalence checking (no external API calls)."""

import re
from fractions import Fraction
from .protocol import boxed, normalize


def extract_candidate(text):
    """Extract the most likely final answer string from raw model output."""
    if not text or not text.strip():
        return ''
    box = boxed(text)
    if box is not None:
        return box
    # Look for explicit final answer markers near the end of the response.
    patterns = [
        r'(?:Final\s+Answer|Answer)\s*(?:\*{0,2}\s*(?:is|:|=)\s*\*{0,2}|[:*]+)\s*(.+?)(?:\n|$)',
        r'(?:\\therefore|Therefore,?|Thus,?|Hence,?)\s+(?:the\s+(?:final\s+)?answer\s+is\s+)?(.+?)(?:\n|$)',
    ]
    last_match = None
    for pat in patterns:
        matches = list(re.finditer(pat, text, flags=re.IGNORECASE))
        if matches:
            cand = matches[-1].group(1).strip()
            inline = re.findall(r'\$([^$]+)\$', cand)
            if inline and len(inline[-1].strip()) <= 120:
                cand = inline[-1].strip()
            # Clean trailing markdown bold/punctuation
            cand = re.sub(r'^\*{1,2}|\*{1,2}$', '', cand).strip()
            cand = cand.rstrip('.').strip()
            if cand:
                last_match = cand
    if last_match is not None:
        inner_box = boxed(last_match)
        return inner_box if inner_box is not None else last_match
    # Look for the last display math block $$ ... $$ or \[ ... \]
    disp = list(re.finditer(r'(?:\$\$(.+?)\$\$|\\\[(.+?)\\\])', text, flags=re.DOTALL))
    if disp:
        last = (disp[-1].group(1) or disp[-1].group(2) or '').strip()
        if '=' in last:
            last = last.split('=')[-1].strip()
        if last and len(last) <= 120:
            return last
    # Short direct answers (e.g. trained_abstract / trained_direct)
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if len(lines) == 1 and len(lines[0]) <= 120:
        return lines[0]
    if lines:
        tail = lines[-1]
        if len(tail) <= 120:
            return tail
    return text.strip()


def _strip_wrappers(expr):
    s = expr.strip()
    # Remove outer $...$
    if len(s) >= 2 and s[0] == '$' and s[-1] == '$':
        s = s[1:-1].strip()
    s = s.replace(r'\$', '').replace('$', '')
    s = s.replace(r'\left', '').replace(r'\right', '')
    s = s.replace(r'\dfrac', r'\frac').replace(r'\tfrac', r'\frac')
    s = s.replace(r'\cdot', '*').replace(r'\times', '*')
    s = s.replace('−', '-').replace('π', 'pi')
    # Strip \text{...} units or words at the end
    s = re.sub(r'\\text\s*\{[^}]*\}', '', s)
    s = re.sub(r'\b(meters?|square\s+units?|units?|tiles?|years?(?:\s+old)?|cm|centimeters?)\b\.?', '', s, flags=re.IGNORECASE)
    s = s.strip().rstrip('.').strip()
    # If "x = 50" or "f(x) = ..." style assignment, take RHS
    if '=' in s and not any(op in s for op in ['<', '>', '<=', '>=']):
        parts = s.split('=')
        if len(parts) == 2 and re.fullmatch(r'\s*[a-zA-Z](?:\([^)]*\)|_[a-zA-Z0-9]+)?\s*', parts[0]):
            s = parts[1].strip()
    # Remove bold/inline math ticks
    s = s.strip('*').strip()
    if len(s) >= 2 and s[0] == '$' and s[-1] == '$':
        s = s[1:-1].strip()
    # Remove commas inside large integers (e.g., 3,980,025)
    if re.fullmatch(r'-?\d{1,3}(?:,\d{3})+', s):
        s = s.replace(',', '')
    return s.strip()


def _latex_to_sympy_str(s):
    """Convert common MATH LaTeX constructs into SymPy-parseable syntax."""
    s = _strip_wrappers(s)
    # Handle \frac{a}{b} (iteratively for nested fractions)
    for _ in range(5):
        new_s = re.sub(r'\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}', r'((\1)/(\2))', s)
        # Also handle shorthand \frac23 or \frac 23
        new_s = re.sub(r'\\frac\s*([0-9a-zA-Z])\s*([0-9a-zA-Z])', r'((\1)/(\2))', new_s)
        if new_s == s:
            break
        s = new_s
    # Handle \sqrt{a} -> sqrt(a)
    for _ in range(5):
        new_s = re.sub(r'\\sqrt\s*\{([^{}]+)\}', r'sqrt(\1)', s)
        if new_s == s:
            break
        s = new_s
    s = s.replace(r'\pi', 'pi')
    s = s.replace('^', '**')
    s = s.replace('{', '(').replace('}', ')')
    return s.strip()


def _to_sympy(expr_str):
    import sympy
    from sympy.parsing.sympy_parser import parse_expr, standard_transformations, implicit_multiplication_application, convert_xor
    s = _latex_to_sympy_str(expr_str)
    if not s:
        return None
    trans = standard_transformations + (implicit_multiplication_application, convert_xor)
    local_dict = {'pi': sympy.pi, 'e': sympy.E, 'sqrt': sympy.sqrt, 'i': sympy.I}
    return parse_expr(s, local_dict=local_dict, transformations=trans)


def _parse_interval(s):
    s = _strip_wrappers(s).replace(' ', '')
    m = re.fullmatch(r'([\[\(])([^,]+),([^,]+)([\]\)])', s)
    if not m:
        return None
    return m.group(1), m.group(2), m.group(3), m.group(4)


def _parse_ratio(s):
    s = _strip_wrappers(s).replace(' ', '')
    if ':' in s and s.count(':') == 1:
        a, b = s.split(':')
        return f'({a})/({b})'
    return None


def _parse_tuple(s):
    s = _strip_wrappers(s).replace(' ', '')
    if len(s) >= 5 and s[0] == '(' and s[-1] == ')':
        inner = s[1:-1]
        parts, depth, cur = [], 0, []
        for ch in inner:
            if ch in '([{':
                depth += 1
            elif ch in ')]}':
                depth -= 1
            if ch == ',' and depth == 0:
                parts.append(''.join(cur))
                cur = []
            else:
                cur.append(ch)
        parts.append(''.join(cur))
        if len(parts) >= 2 and all(parts):
            return parts
    return None


def verify_math_answer(raw_answer, gold):
    """Return (is_correct: bool, extracted: str, reason: str)."""
    extracted = extract_candidate(raw_answer)
    if not extracted:
        return False, '', 'empty_output'
    clean_pred = _strip_wrappers(extracted)
    clean_gold = _strip_wrappers(gold)
    if normalize(clean_pred) == normalize(clean_gold):
        return True, extracted, 'normalized_exact'

    # Check interval equivalence e.g. (0, 1]
    ip = _parse_interval(extracted)
    ig = _parse_interval(gold)
    if ip is not None and ig is not None:
        if ip[0] == ig[0] and ip[3] == ig[3]:
            ok_lo, _, _ = verify_math_answer(ip[1], ig[1])
            ok_hi, _, _ = verify_math_answer(ip[2], ig[2])
            if ok_lo and ok_hi:
                return True, extracted, 'interval_equiv'
        return False, extracted, 'interval_mismatch'

    # Check coordinate tuple equivalence e.g. (\frac{20}{3}, \frac{10}{3}, 0)
    tp = _parse_tuple(extracted)
    tg = _parse_tuple(gold)
    if tp is not None and tg is not None and len(tp) == len(tg):
        if all(verify_math_answer(a, b)[0] for a, b in zip(tp, tg)):
            return True, extracted, 'tuple_equiv'
        return False, extracted, 'tuple_mismatch'

    # Check ratio equivalence e.g. 1:2 vs \frac{1}{2}
    rp = _parse_ratio(extracted)
    rg = _parse_ratio(gold)
    pred_for_sym = rp if rp is not None else extracted
    gold_for_sym = rg if rg is not None else gold

    # Exact Fraction check for simple rational strings
    try:
        fp = Fraction(_strip_wrappers(pred_for_sym))
        fg = Fraction(_strip_wrappers(gold_for_sym))
        if fp == fg:
            return True, extracted, 'fraction_exact'
    except Exception:
        pass

    # Symbolic SymPy equivalence check (guarded against huge expressions)
    if len(clean_pred) <= 160 and len(clean_gold) <= 160:
        try:
            import sympy
            ep = _to_sympy(pred_for_sym)
            eg = _to_sympy(gold_for_sym)
            if ep is not None and eg is not None:
                diff = sympy.simplify(ep - eg)
                if diff == 0:
                    return True, extracted, 'sympy_exact'
                if not ep.free_symbols and not eg.free_symbols:
                    vp = complex(ep.evalf(30))
                    vg = complex(eg.evalf(30))
                    scale = max(1.0, abs(vg))
                    if abs(vp - vg) <= 1e-7 * scale:
                        return True, extracted, 'sympy_numeric'
        except Exception:
            pass

    return False, extracted, 'mismatch'
