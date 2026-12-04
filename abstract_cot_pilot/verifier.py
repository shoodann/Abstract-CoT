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

    def _extract_prose_value(s):
        m_p = re.search(r'(?:is|are|equals?|have)\s+(?:\*{0,2})(-?(?:\\\$)?\d+(?:\.\d+)?(?:\s*(?:degrees?|minutes?|years?|hours?))?)\b', s, flags=re.IGNORECASE)
        if m_p and not re.search(r'[\\^/]|^\d', s):
            return m_p.group(1).strip()
        return None

    # Track latest position across markers, display math, and inline math.
    candidates = []  # (end_pos, prio, cand)
    pattern_specs = [
        (3, r'(?:Final\s+Answer|Answer)\s*(?:\*{0,2}\s*(?:is|:|=)\s*\*{0,2}|[:*]+)\s*(.+?)(?:\n|$)'),
        (2, r'(?:\\therefore|Therefore,?|Thus,?|Hence,?)\s+(?:the\s+(?:final\s+)?answer\s+is\s+)?(.+?)(?:\n|$)'),
        (1, r'(?:,\s*so\b|;\s*so\b)\s+(.+?)(?:\n|$)'),
    ]
    for prio, pat in pattern_specs:
        for m in re.finditer(pat, text, flags=re.IGNORECASE):
            raw_c = m.group(1).strip()
            inline = re.findall(r'(?<!\\)\$(.+?)(?<!\\)\$', raw_c)
            if inline and len(inline[-1].strip()) <= 120:
                cand = inline[-1].strip()
            else:
                cand = re.sub(r'\.\s*$', '', raw_c).strip()
            cand = re.sub(r'^\*{1,2}|\*{1,2}$', '', cand).strip().rstrip('.').strip()
            if cand and len(cand) <= 120:
                inner_box = boxed(cand)
                val = inner_box if inner_box is not None else cand
                pv = _extract_prose_value(val)
                candidates.append((m.end(), prio, pv if pv else val))
    for m in re.finditer(r'(?:\$\$(.+?)\$\$|\\\[(.+?)\\\])', text, flags=re.DOTALL):
        last = (m.group(1) or m.group(2) or '').strip()
        if '=' in last and not any(op in last for op in ['<', '>', r'\le', r'\ge']):
            last = last.split('=')[-1].strip()
        last = last.rstrip('.').strip()
        if last and len(last) <= 120:
            candidates.append((m.end(), 2, last))
    if candidates:
        # Prefer explicit Final Answer if near the end, else strictly latest in text
        candidates.sort(key=lambda x: (x[0], x[1]))
        return candidates[-1][2]
    # Look for inline $...$ in the trailing sentence of prose outputs
    tail_text = text.strip().splitlines()[-1].strip() if text.strip().splitlines() else text.strip()
    inline_tail = re.findall(r'(?<!\\)\$(.+?)(?<!\\)\$', tail_text)
    if inline_tail:
        last_in = inline_tail[-1].strip().rstrip('.').strip()
        if last_in and len(last_in) <= 120:
            return last_in
    # Short direct answers (e.g. trained_abstract / trained_direct)
    lines = [ln.strip() for ln in text.strip().splitlines() if ln.strip()]
    if lines:
        tail = lines[-1]
        pv = _extract_prose_value(tail)
        if pv:
            return pv
        if len(tail) <= 120:
            return tail
    return text.strip()


def _strip_wrappers(expr, strip_lhs=True):
    s = expr.strip()
    # Remove outer $...$
    if len(s) >= 2 and s[0] == '$' and s[-1] == '$':
        s = s[1:-1].strip()
    s = s.replace(r'\$', '').replace('$', '')
    s = s.replace(r'\left', '').replace(r'\right', '')
    s = s.replace(r'\dfrac', r'\frac').replace(r'\tfrac', r'\frac')
    s = s.replace(r'\cdot', '*').replace(r'\times', '*')
    s = s.replace('−', '-').replace('π', 'pi')
    # Strip angle degree notation and text units consistently on both pred & gold
    s = re.sub(r'\^\s*\{?\s*\\circ\s*\}?|°|\\degree(?:s)?\b', '', s)
    s = re.sub(r'\\text\s*\{([A-Z](?:\s*,\s*[A-Z])*)\}', r'\1', s)
    s = re.sub(r'\\text\s*\{[^}]*\}', '', s)
    s = re.sub(r'\b(meters?|square\s+units?|units?|tiles?|years?(?:\s+old)?|cm|centimeters?|degrees?|minutes?|hours?|seconds?|cents?|digits?\s+that\s+repeat)\b\.?', '', s, flags=re.IGNORECASE)
    s = s.strip().rstrip('.').strip()
    # If chained equation "A = B = 5" or "x = 50" (without inequalities), take RHS
    if strip_lhs and '=' in s and not any(op in s for op in ['<', '>', '<=', '>=', r'\le', r'\ge']):
        parts = s.split('=')
        if len(parts) >= 2 and parts[-1].strip():
            s = parts[-1].strip()
    # Remove bold/inline math ticks and trailing prose words around a bare number
    s = s.strip('*').strip()
    if len(s) >= 2 and s[0] == '$' and s[-1] == '$':
        s = s[1:-1].strip()
    # Clean spaced option lists like "C, E" -> "C,E" when purely uppercase choice letters
    if re.fullmatch(r'[A-Z](?:\s*,\s*[A-Z])+', s):
        s = re.sub(r'\s*,\s*', ',', s)
    # Remove commas inside large integers (e.g., 3,980,025)
    if re.fullmatch(r'-?\d{1,3}(?:,\d{3})+', s):
        s = s.replace(',', '')
    return s.strip()


def _latex_to_sympy_str(s):
    """Convert common MATH LaTeX constructs into SymPy-parseable syntax."""
    s = _strip_wrappers(s)
    # Convert \sqrt{a} BEFORE \frac{a}{b} so nested \frac{1}{\sqrt{2}} has no inner braces left
    for _ in range(5):
        new_s = re.sub(r'\\sqrt\s*\{([^{}]+)\}', r'sqrt(\1)', s)
        if new_s == s:
            break
        s = new_s
    for _ in range(5):
        new_s = re.sub(r'\\frac\s*\{([^{}]+)\}\s*\{([^{}]+)\}', r'((\1)/(\2))', s)
        new_s = re.sub(r'\\frac\s*([0-9a-zA-Z])\s*([0-9a-zA-Z])', r'((\1)/(\2))', new_s)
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
    s = _strip_wrappers(s, strip_lhs=False).replace(' ', '')
    m = re.fullmatch(r'([\[\(])([^,]+),([^,]+)([\]\)])', s)
    if m:
        return m.group(1), m.group(2), m.group(3), m.group(4)
    # Match two-sided inequalities like 0\lef(x,y,z)\le\frac{343}{27} or 0<x<1
    mi = re.fullmatch(r'(.+?)(<=|\\le|\\leq|<)[a-zA-Z][^<>\\]*(<=|\\le|\\leq|<)(.+)', s)
    if mi:
        lb = '[' if mi.group(2) in ('<=', r'\le', r'\leq') else '('
        rb = ']' if mi.group(3) in ('<=', r'\le', r'\leq') else ')'
        return lb, mi.group(1), mi.group(4), rb
    return None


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
