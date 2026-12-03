"""Define deterministic data splits, training layouts, answer extraction and resumable journals without requiring a GPU."""

import hashlib
import json
import random
import re
from pathlib import Path

PROMPT, COT, ABS, END, ANSWER = range(5)
CONDITIONS = ('original_direct', 'original_text', 'trained_abstract', 'trained_direct')
SYSTEM = 'You solve mathematical problems carefully and accurately.'
DIRECT = 'Return your final answer without explaining your reasoning.'
TEXT = 'Work through the problem carefully, then give your final answer.'
ABSTRACT = 'Use the abstract reasoning segment, then give your final answer.'


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def code_names(n):
    result = []
    for i in range(n):
        name, j = '', i + 1
        while j:
            j, r = divmod(j - 1, 26)
            name = chr(65 + r) + name
        result.append(f'<TOKEN_{name}>')
    return result


def boxed(text):
    starts = list(re.finditer(r'\\(?:boxed|fbox)\s*\{', text))
    if not starts:
        return None
    start = starts[-1].end()
    depth = 1
    for i in range(start, len(text)):
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return text[start:i].strip()
    return None


def normalize(text):
    return re.sub(r'\s+', '', text).replace(r'\left', '').replace(r'\right', '').replace(r'\dfrac', r'\frac')


def choose_splits(train, test, n_train, n_validation, n_test, seed):
    rng = random.Random(seed)
    train, test = list(train), list(test)
    rng.shuffle(train)
    rng.shuffle(test)
    used, clean = set(), []
    for row in train:
        key = digest(normalize(row['problem']))
        if key not in used:
            clean.append(row)
            used.add(key)
    train = clean
    test_used, clean = set(), []
    for row in test:
        key = digest(normalize(row['problem']))
        if key not in used and key not in test_used:
            clean.append(row)
            test_used.add(key)
    test = clean
    if len(train) < n_train + n_validation or len(test) < n_test:
        raise ValueError('Not enough unique eligible examples; reduce counts explicitly.')
    return {'train': train[:n_train], 'validation': train[n_train:n_train+n_validation], 'test': test[:n_test]}


def random_codes(solution, encode, ids, maximum, rng):
    length = sum(rng.randint(1, max(1, len(encode(step)) // 2))
                 for step in solution.splitlines() if step.strip())
    return [rng.choice(ids) for _ in range(min(maximum, max(1, length)))]


def layout(prompt, cot, codes, begin, end, answer, eos, bottleneck, supervise_delimiters=False):
    ids = prompt + cot + [begin] + codes + [end] + answer + [eos]
    segments = ([PROMPT]*len(prompt) + [COT]*len(cot) + [ABS]*(1+len(codes))
                + [END] + [ANSWER]*(len(answer)+1))
    targets = ([False]*(len(prompt)+len(cot)) + [supervise_delimiters]
               + [True]*len(codes) + [supervise_delimiters] + [True]*(len(answer)+1))
    return ids, segments, targets


def allowed_edge(q, k, segments, bottleneck):
    if k > q:
        return False
    # END predicts the first answer token under shifted causal loss.
    return not (bottleneck and segments[q] in (END, ANSWER) and segments[k] == COT)


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with path.open(encoding='utf-8') as stream:
        lines = stream.readlines()
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            if i != len(lines)-1 or line.endswith('\n'):
                raise
    return rows


def append_jsonl(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Recover a torn final append before writing another durable record.
    if path.exists():
        raw = path.read_bytes()
        if raw and not raw.endswith(b'\n'):
            last = raw.rfind(b'\n') + 1
            try:
                json.loads(raw[last:])
                with path.open('ab') as stream:
                    stream.write(b'\n')
            except json.JSONDecodeError:
                path.write_bytes(raw[:last])
    import os
    with path.open('a', encoding='utf-8') as stream:
        stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        stream.flush()
        os.fsync(stream.fileno())


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding='utf-8')
    tmp.replace(path)
