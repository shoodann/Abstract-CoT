"""Define deterministic data splits, training layouts, answer extraction and resumable journals without requiring a GPU."""

import hashlib
import json
import random
import re
from pathlib import Path

PROMPT, COT, BEGIN, ABS, END, ANSWER = range(6)
CONDITIONS = ('original_direct', 'original_text', 'trained_abstract', 'trained_direct', 'trained_text')
SYSTEM = 'You solve mathematical problems carefully and accurately.'
DIRECT = 'Return your final answer without explaining your reasoning.'
TEXT = 'Work through the problem carefully, then give your final answer.'
ABSTRACT = DIRECT


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def code_names(n):
    return [f'<token_{i}>' for i in range(1, n + 1)]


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


def random_codes(solution, encode, ids, maximum, rng, minimum=1, scale=1):
    length = sum(rng.randint(1, max(1, len(encode(step)) // 2))
                 for step in solution.splitlines() if step.strip())
    if scale > 1:
        length = length // scale
    return [rng.choice(ids) for _ in range(min(maximum, max(minimum, length)))]


def layout(prompt, cot, codes, begin, end, answer, eos, bottleneck, supervise_delimiters=False, supervise_end=None):
    ids = prompt + cot + [begin] + codes + [end] + answer + [eos]
    segments = ([PROMPT]*len(prompt) + [COT]*len(cot) + [BEGIN] + [ABS]*len(codes)
                + [END] + [ANSWER]*(len(answer)+1))
    targets = ([False]*(len(prompt)+len(cot)) + [supervise_delimiters]
               + [True]*len(codes) + [supervise_delimiters if supervise_end is None else supervise_end] + [True]*(len(answer)+1))
    return ids, segments, targets


def allowed_edge(q, k, segments, bottleneck, blocked_cols=None):
    if k > q:
        return False
    # END predicts the first answer token under shifted causal loss; BEGIN must not leak COT when codes=[].
    if bottleneck and segments[q] in (END, ANSWER) and segments[k] in (COT, BEGIN):
        return False
    if blocked_cols and segments[q] in (END, ANSWER) and k in blocked_cols:
        return False
    return True


def read_jsonl(path):
    path = Path(path)
    if not path.exists():
        return []
    rows = []
    with path.open('rb') as stream:
        lines = stream.readlines()
    for i, line in enumerate(lines):
        try:
            rows.append(json.loads(line))
        except (json.JSONDecodeError, UnicodeDecodeError):
            if i != len(lines)-1 or line.endswith(b'\n'):
                raise
    return rows


def append_jsonl(path, row):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Inspect only the trailing record when recovering an interrupted append.
    if path.exists() and path.stat().st_size:
        with path.open('rb+') as stream:
            stream.seek(-1, 2)
            if stream.read(1) != b'\n':
                end = stream.tell()
                position, tail = end, b''
                while position:
                    size = min(4096, position)
                    position -= size
                    stream.seek(position)
                    tail = stream.read(size)+tail
                    newline = tail.rfind(b'\n')
                    if newline >= 0:
                        start = position+newline+1
                        tail = tail[newline+1:]
                        break
                else:
                    start = 0
                try:
                    json.loads(tail)
                    stream.seek(end)
                    stream.write(b'\n')
                except (json.JSONDecodeError, UnicodeDecodeError):
                    stream.truncate(start)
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
