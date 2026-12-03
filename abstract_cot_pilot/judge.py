"""External OpenAI-compatible LLM judge (Groq API) and hybrid 0-10 math reward combiner."""

import json
import os
import re
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_LAST_CALL_MONOTONIC = 0.0


def load_api_key(config):
    """Resolve judge API key from environment, config key file, or gitignored .env without logging it."""
    env_name = config.get('grpo_judge_api_key_env', 'GROQ_API_KEY')
    key = os.environ.get(env_name, '').strip()
    if key:
        return key
    key_file = config.get('grpo_judge_api_key_file', '')
    if key_file:
        path = Path(key_file)
        if not path.is_absolute():
            path = (ROOT / path).resolve()
        if path.exists():
            val = path.read_text(encoding='utf-8').strip()
            if val:
                return val
    env_file = ROOT / '.env'
    if env_file.exists():
        for line in env_file.read_text(encoding='utf-8').splitlines():
            line = line.strip()
            if not line or line.startswith('#') or '=' not in line:
                continue
            k, v = line.split('=', 1)
            if k.strip() == env_name:
                val = v.strip().strip('"').strip("'")
                if val:
                    return val
    return ''


def build_group_prompt(problem, reference_solution, gold, candidates):
    """Format one GRPO group of candidate answers into an Abstract-CoT style 0-10 math rubric prompt."""
    ref_short = (reference_solution or '').strip()
    if len(ref_short) > 700:
        ref_short = ref_short[:700] + '...'
    cand_lines = []
    for idx, c in enumerate(candidates):
        ans_snip = (c.get('ans_text') or '').strip()
        if len(ans_snip) > 250:
            ans_snip = ans_snip[:250] + '...'
        cand_lines.append(
            f"[{idx}] ans={ans_snip!r} | ext={c.get('extracted', '')!r} | "
            f"sympy_exact={bool(c.get('verified', False))} | fin={c.get('ans_reason', '')}"
        )
    system = (
        "You are an expert competition-mathematics reward judge evaluating model outputs. "
        "Score each candidate answer independently on a continuous 0 to 10 scale using the following rubric:\n"
        "10.0 = mathematically exact match to Gold with complete termination.\n"
        "7.5-9.5 = mathematically equivalent value or minor formatting/unsimplified difference.\n"
        "4.0-7.0 = wrong final number, but preserves strong mathematical closeness, off-by-one/sign error, or valid partial formula.\n"
        "1.0-3.5 = plausible numeric type/domain/units for the problem, but incorrect value.\n"
        "0.0 = empty, gibberish, incoherent text, or totally unrelated.\n"
        "Do NOT output prose or explanations. Return ONLY valid JSON matching {\"scores\": [<float>, ...]}."
    )
    user = (
        f"Problem: {problem}\n"
        f"Gold Answer: {gold!r}\n"
        f"Reference Outline: {ref_short}\n\n"
        f"Candidates ({len(candidates)}):\n" + "\n".join(cand_lines) + "\n\n"
        f"Output strictly JSON with \"scores\" array of exact length {len(candidates)}."
    )
    return system, user


def parse_group_scores(raw_text, group_size):
    """Parse a JSON list of G floats clamped to [0, 10]; returns None if malformed."""
    if not raw_text:
        return None
    text = raw_text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*|\s*```$', '', text, flags=re.IGNORECASE | re.DOTALL).strip()
    obj = None
    try:
        obj = json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r'\{[^{}]*"scores"\s*:\s*\[[^\]]*\][^{}]*\}', text, flags=re.DOTALL)
        if m:
            try:
                obj = json.loads(m.group(0))
            except json.JSONDecodeError:
                obj = None
    if isinstance(obj, dict):
        scores = obj.get('scores')
    elif isinstance(obj, list):
        scores = obj
    else:
        return None
    if not isinstance(scores, list) or len(scores) != group_size:
        return None
    parsed = []
    for val in scores:
        try:
            f = float(val)
        except (TypeError, ValueError):
            return None
        parsed.append(max(0.0, min(10.0, f)))
    return parsed


def _default_http_post(url, headers, payload, timeout):
    body = json.dumps(payload).encode('utf-8')
    req = urllib.request.Request(url, data=body, headers=headers, method='POST')
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def score_group_with_groq(problem, reference_solution, gold, candidates, config, request_fn=None):
    """Call Groq OpenAI-compatible chat completions endpoint to score G candidates 0-10."""
    global _LAST_CALL_MONOTONIC
    api_key = load_api_key(config)
    model = config.get('grpo_judge_model', '')
    if not api_key or not model:
        return None, {'used': False, 'reason': 'missing_key_or_model', 'judge_seconds': 0.0}

    min_interval = float(config.get('grpo_judge_min_interval_seconds', 0.0))
    wait_for_rpm = 0.0
    if min_interval > 0 and _LAST_CALL_MONOTONIC > 0 and request_fn is None:
        gap = time.monotonic() - _LAST_CALL_MONOTONIC
        if gap < min_interval:
            wait_for_rpm = min_interval - gap
            time.sleep(wait_for_rpm)

    base_url = config.get('grpo_judge_base_url', 'https://api.groq.com/openai/v1').rstrip('/')
    url = f'{base_url}/chat/completions'
    system, user = build_group_prompt(problem, reference_solution, gold, candidates)
    payload = {
        'model': model,
        'messages': [
            {'role': 'system', 'content': system},
            {'role': 'user', 'content': user},
        ],
        'temperature': 0.0,
        'max_completion_tokens': int(config.get('grpo_judge_max_completion_tokens', 512)),
        'response_format': {'type': 'json_object'},
    }
    if 'gpt-oss' in model:
        payload['reasoning_effort'] = config.get('grpo_judge_reasoning_effort', 'low')
        payload['reasoning_format'] = config.get('grpo_judge_reasoning_format', 'hidden')

    headers = {
        'Authorization': f'Bearer {api_key}',
        'Content-Type': 'application/json',
        'User-Agent': 'Abstract-CoT-Pilot/1.0',
    }
    post = request_fn or _default_http_post
    timeout = float(config.get('grpo_judge_timeout', 30.0))
    max_retries = int(config.get('grpo_judge_retries', 4))
    last_err = ''
    t0 = time.perf_counter()
    for attempt in range(max_retries + 1):
        try:
            _LAST_CALL_MONOTONIC = time.monotonic()
            data = post(url, headers, payload, timeout)
            content = (data['choices'][0]['message'].get('content') or '').strip()
            usage = data.get('usage', {})
            scores = parse_group_scores(content, len(candidates))
            if scores is not None:
                return scores, {
                    'used': True,
                    'model': model,
                    'attempts': attempt + 1,
                    'judge_seconds': time.perf_counter() - t0 + wait_for_rpm,
                    'prompt_tokens': usage.get('prompt_tokens'),
                    'completion_tokens': usage.get('completion_tokens'),
                    'total_tokens': usage.get('total_tokens'),
                }
            last_err = f'parse_error:{content[:80]}'
        except urllib.error.HTTPError as err:
            body_err = ''
            try:
                body_err = err.read().decode('utf-8', errors='replace')[:120]
            except Exception:
                pass
            last_err = f'http_{err.code}:{body_err}'
            if err.code in (429, 500, 502, 503, 504) and attempt < max_retries:
                retry_after = err.headers.get('Retry-After') if err.headers else None
                delay = float(retry_after) if retry_after and retry_after.replace('.', '', 1).isdigit() else (2.0 * (2 ** attempt))
                time.sleep(min(30.0, delay))
                continue
            break
        except Exception as err:
            last_err = repr(err)
            if attempt < max_retries:
                time.sleep(min(15.0, 1.5 * (2 ** attempt)))
                continue
            break
    return None, {
        'used': False,
        'model': model,
        'reason': last_err,
        'judge_seconds': time.perf_counter() - t0 + wait_for_rpm,
    }


def smoke_check_groq_judge(config, request_fn=None):
    """Run a single lightweight live Groq API grading check to verify endpoint, key, model, and JSON output."""
    test_cands = [
        {'ans_text': '24', 'extracted': '24', 'verified': True, 'ans_reason': 'stop'},
        {'ans_text': '12', 'extracted': '12', 'verified': False, 'ans_reason': 'stop'},
    ]
    scores, meta = score_group_with_groq(
        'If 2x = 48, find x.', 'Dividing by 2 gives x = 24.', '24', test_cands, config, request_fn=request_fn,
    )
    ok = bool(meta.get('used') and scores is not None and len(scores) == 2 and scores[0] > scores[1])
    return {'passed': ok, 'scores': scores, 'meta': meta}


def combine_hybrid_reward(sympy_ok, ans_reason, llm_score, code_len, unique_codes, cfg):
    """Combine exact SymPy equivalence, optional 0-10 LLM score, and diversity shaping."""
    empty_penalty = float(cfg.get('grpo_empty_penalty', 2.5))
    div_weight = float(cfg.get('grpo_diversity_weight', 0.6))
    if sympy_ok and ans_reason == 'stop':
        base = max(8.5, 6.0 + 0.4 * llm_score) if llm_score is not None else 10.0
    elif sympy_ok:
        base = max(6.5, 5.0 + 0.25 * llm_score) if llm_score is not None else 7.0
    else:
        base = min(6.0, 0.6 * llm_score) if llm_score is not None else 0.0

    if code_len == 0:
        return base - empty_penalty
    diversity_bonus = div_weight * (min(int(unique_codes), 8) / 8.0)
    return base + diversity_bonus
