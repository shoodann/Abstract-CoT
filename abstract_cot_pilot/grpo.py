"""Constrained two-phase on-policy GRPO RL stage with verifiable math equivalence rewards."""

import math
import random
import time
from pathlib import Path

import torch
from torch.nn import functional as F

from .judge import combine_hybrid_reward, score_group_with_groq
from .modeling import (blocked_prompt_indices, corrupt_codes, cot_self_kl_loss, decode, decode_batch,
                       decode_masked_answer, loss_many, make_cot_batch, prompt_ids, sync)
from .protocol import ABSTRACT, ANSWER, END, PROMPT, append_jsonl, code_names, write_json
from .verifier import verify_math_answer


def validate_sampling_contract(cfg):
    """Require rollout sampling to match the raw constrained policy scored by GRPO."""
    expected = {'grpo_temp_abstract': 1.0, 'grpo_temp_answer': 1.0,
                'grpo_repetition_penalty': 1.0, 'grpo_frequency_penalty': 0.0,
                'grpo_no_repeat_ngram_size': 0}
    for key, value in expected.items():
        if cfg.get(key) != value:
            raise ValueError(f'Exact GRPO policy requires {key}={value}; got {cfg.get(key)}')


def _trainable_state(model):
    return [(name, param) for name, param in model.named_parameters() if param.requires_grad]


def _snapshot_cpu(named_params):
    return {name: param.detach().cpu().clone() for name, param in named_params}


def _load_snapshot(named_params, snapshot):
    for name, param in named_params:
        param.data.copy_(snapshot[name].to(device=param.device, dtype=param.dtype))


def _constrained_log_probs(logits, targets, allowed_tensor, mask_stop_mask=None, mask_steps=0):
    """Compute exact log P(target | allowed_tensor) with optional min_tokens stop masking."""
    if len(targets) == 0:
        return logits.new_zeros((0,), dtype=torch.float32)
    scores = logits[:, allowed_tensor].float()
    if mask_stop_mask is not None and mask_steps > 0 and mask_stop_mask.any() and (~mask_stop_mask).any():
        steps = min(mask_steps, scores.shape[0])
        scores = scores.clone()
        scores[:steps] = scores[:steps].masked_fill(mask_stop_mask.unsqueeze(0), float('-inf'))
    log_z = scores.logsumexp(dim=-1)
    # Vectorized lookup of each target token inside allowed_tensor.
    target_pos = (targets.unsqueeze(-1) == allowed_tensor.unsqueeze(0)).long().argmax(-1)
    target_scores = scores.gather(-1, target_pos.unsqueeze(-1)).squeeze(-1)
    return target_scores - log_z


def rollout_log_probs(model, rollout, abs_tensor, norm_tensor, stop_mask, min_abs_tokens):
    """Single causal (or prompt-masked) forward pass returning concatenated constrained token log-probs."""
    device = model.device
    full_seq = rollout['abs_prefix'] + rollout['codes'] + [rollout['end_id']] + rollout['ans_tokens']
    ids = torch.tensor([full_seq], device=device, dtype=torch.long)
    b_cols = rollout.get('blocked_cols') or []
    n_prefix = len(rollout['abs_prefix'])
    n_abs = len(rollout['raw_abs'])
    n_codes = len(rollout['codes'])
    n_ans = len(rollout['ans_tokens'])
    if b_cols:
        from .modeling import attention_bias
        from .protocol import ABS
        segs = [PROMPT] * n_prefix + [ABS] * n_codes + [END] + [ANSWER] * n_ans
        mask = attention_bias(segs, False, device, model.dtype, blocked_cols=b_cols)
    else:
        mask = torch.ones_like(ids)
    base = model.get_base_model() if hasattr(model, 'get_base_model') else model
    hidden = base.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[0]
    head = model.get_output_embeddings()

    parts = []
    if n_abs > 0:
        abs_hidden = hidden[n_prefix - 1:n_prefix - 1 + n_abs]
        abs_logits = head(abs_hidden)
        abs_targets = torch.tensor(rollout['raw_abs'], device=device, dtype=torch.long)
        parts.append(_constrained_log_probs(abs_logits, abs_targets, abs_tensor, stop_mask, min_abs_tokens))
    if n_ans > 0:
        ans_start = n_prefix + n_codes
        ans_hidden = hidden[ans_start:ans_start + n_ans]
        ans_logits = head(ans_hidden)
        ans_targets = torch.tensor(rollout['ans_tokens'], device=device, dtype=torch.long)
        parts.append(_constrained_log_probs(ans_logits, ans_targets, norm_tensor))
    if not parts:
        return hidden.new_zeros((0,), dtype=torch.float32)
    return torch.cat(parts, dim=0)


def score_rollout(ans_text, gold, ans_reason, code_len, empty_penalty):
    """Compute scalar RL reward from math equivalence + anti-collapse penalty."""
    ok, extracted, verify_reason = verify_math_answer(ans_text, gold)
    correct = bool(ok and ans_reason == 'stop')
    reward = 1.0 if correct else 0.0
    if code_len == 0:
        reward -= empty_penalty
    return reward, {'correct': correct, 'verified': bool(ok), 'extracted': extracted, 'reason': verify_reason}


@torch.inference_mode()
def _answer_mean_log_prob(model, prefix_no_codes, codes, end_id, ans_tokens, norm_tensor, blocked_cols=None):
    if not ans_tokens:
        return 0.0
    seq = prefix_no_codes + codes + [end_id] + ans_tokens
    ids = torch.tensor([seq], device=model.device, dtype=torch.long)
    if blocked_cols:
        from .modeling import attention_bias
        from .protocol import ABS
        segs = [PROMPT] * len(prefix_no_codes) + [ABS] * len(codes) + [END] + [ANSWER] * len(ans_tokens)
        mask = attention_bias(segs, False, model.device, model.dtype, blocked_cols=blocked_cols)
    else:
        mask = torch.ones_like(ids)
    base = model.get_base_model() if hasattr(model, 'get_base_model') else model
    hidden = base.model(input_ids=ids, attention_mask=mask, use_cache=False).last_hidden_state[0]
    ans_start = len(prefix_no_codes) + len(codes)
    ans_logits = model.get_output_embeddings()(hidden[ans_start:ans_start + len(ans_tokens)])
    targets = torch.tensor(ans_tokens, device=model.device, dtype=torch.long)
    return float(_constrained_log_probs(ans_logits, targets, norm_tensor).mean().item())


def _generate_group(model, tokenizer, row, cfg, step, code_ids, normal_ids, begin, end, request_fn=None):
    group_size = int(cfg['grpo_group_size'])
    abs_allowed = code_ids + [end]
    prompt_only = prompt_ids(tokenizer, row['problem'], ABSTRACT)
    b_cols = blocked_prompt_indices(tokenizer, row['problem'], cfg, prompt_only)
    abs_prefix = prompt_only + [begin]
    seeds = [int(cfg['seed']) + 100000 + step * 100 + g for g in range(group_size)]
    abs_seqs, abs_reasons = decode_batch(
        model, abs_prefix, abs_allowed, int(cfg['grpo_max_abstract_tokens']), {end},
        batch_size=group_size, sample=True, seeds=seeds,
        min_tokens=int(cfg.get('min_grpo_abstract_tokens', 0)),
        temperature=float(cfg.get('grpo_temp_abstract', 0.9)),
        repetition_penalty=float(cfg.get('grpo_repetition_penalty', cfg.get('abstract_repetition_penalty', 1.0))),
        frequency_penalty=float(cfg.get('grpo_frequency_penalty', cfg.get('abstract_frequency_penalty', 0.0))),
        no_repeat_ngram_size=int(cfg.get('grpo_no_repeat_ngram_size', cfg.get('abstract_no_repeat_ngram_size', 0))),
    )
    rollouts = []
    empty_penalty = float(cfg.get('grpo_empty_penalty', 0.25))
    max_ans = int(cfg['grpo_max_answer_tokens'])
    temp_ans = float(cfg.get('grpo_temp_answer', 0.3))
    use_hybrid = bool(cfg.get('grpo_judge_enabled') or cfg.get('grpo_reward_mode') == 'hybrid')
    for g in range(group_size):
        raw_abs = abs_seqs[g]
        abs_reason = abs_reasons[g]
        codes = raw_abs[:-1] if (raw_abs and raw_abs[-1] == end) else list(raw_abs)
        if b_cols:
            ans_tokens, ans_info, _ = decode_masked_answer(
                model, abs_prefix + codes, end, b_cols, normal_ids, max_ans, {tokenizer.eos_token_id},
                sample=True, seed=seeds[g] + 50, temperature=temp_ans,
            )
        else:
            ans_prefix = abs_prefix + codes + [end]
            ans_tokens, ans_info, _ = decode(
                model, ans_prefix, normal_ids, max_ans, {tokenizer.eos_token_id},
                sample=True, seed=seeds[g] + 50, temperature=temp_ans,
            )
        ans_text = tokenizer.decode(ans_tokens, skip_special_tokens=True)
        reward, detail = score_rollout(ans_text, row['gold'], ans_info['finish_reason'], len(codes), empty_penalty)
        rollouts.append({
            'abs_prefix': abs_prefix,
            'blocked_cols': b_cols,
            'raw_abs': raw_abs,
            'codes': codes,
            'unique_codes': len(set(codes)),
            'end_id': end,
            'abs_reason': abs_reason,
            'ans_tokens': ans_tokens,
            'ans_reason': ans_info['finish_reason'],
            'ans_text': ans_text,
            'reward': reward,
            'judge_score': None,
            'cf_gain': 0.0,
            **detail,
        })
    judge_meta = {'used': False, 'judge_seconds': 0.0}
    if use_hybrid:
        llm_scores = None
        if cfg.get('grpo_judge_enabled'):
            exact_hits = sum(1 for r in rollouts if r['correct'])
            only_uncertain = bool(cfg.get('grpo_judge_only_when_uncertain', False))
            if only_uncertain and exact_hits > 0:
                judge_meta = {'used': False, 'reason': 'sympy_sufficient', 'judge_seconds': 0.0}
            else:
                llm_scores, judge_meta = score_group_with_groq(
                    row['problem'], row.get('solution', ''), row['gold'], rollouts, cfg, request_fn=request_fn,
                )
        if cfg.get('grpo_require_full_judge', False) and llm_scores is None:
            raise RuntimeError(f'Full-evidence judge failed; no reward update applied: {judge_meta}')
        for g, r in enumerate(rollouts):
            sc = llm_scores[g] if llm_scores is not None else None
            r['judge_score'] = sc
            if cfg.get('grpo_pure_llm_judge') and sc is not None:
                r['correct'] = bool(sc >= 9.0 and r['ans_reason'] == 'stop')
            r['reward'] = combine_hybrid_reward(
                r['verified'], r['ans_reason'], sc, len(r['codes']), r['unique_codes'], cfg,
            )
    cf_w = float(cfg.get('grpo_counterfactual_weight', 0.0))
    gate_min = float(cfg.get('grpo_causal_gate_min_gain', 0.0))
    if cf_w > 0 or gate_min > 0:
        norm_tensor = torch.tensor(normal_ids, device=model.device, dtype=torch.long)
        for g, r in enumerate(rollouts):
            if len(r['codes']) >= 4 and r['ans_tokens']:
                shuf = corrupt_codes(r['codes'], code_ids, donor_codes=None, seed=seeds[g] + 999)
                real_lp = _answer_mean_log_prob(model, abs_prefix, r['codes'], end, r['ans_tokens'], norm_tensor, blocked_cols=b_cols)
                shuf_lp = _answer_mean_log_prob(model, abs_prefix, shuf, end, r['ans_tokens'], norm_tensor, blocked_cols=b_cols)
                gain = real_lp - shuf_lp
                r['cf_gain'] = gain
                if gate_min > 0 and gain < gate_min:
                    r['reward'] *= 0.5
                if cf_w > 0:
                    r['reward'] += cf_w * max(0.0, min(1.5, gain))
    for r in rollouts:
        r['judge_meta'] = judge_meta
    return rollouts


def _grpo_update_step(model, optimizer, ref_snapshot, rollouts, cfg, abs_tensor, norm_tensor, stop_mask,
                      cot_batch=None):
    rewards = [r['reward'] for r in rollouts]
    mean_r = sum(rewards) / len(rewards)
    var_r = sum((r - mean_r) ** 2 for r in rewards) / len(rewards)
    std_r = math.sqrt(var_r)
    cot_anchor_w = float(cfg.get('grpo_cot_anchor_weight', 0.0))
    has_rl = std_r >= 1e-6
    if not has_rl and not (cot_anchor_w > 0 and cot_batch is not None):
        return {'skipped': True, 'mean_reward': mean_r, 'std_reward': std_r,
                'loss': 0.0, 'kl': 0.0, 'grad_norm': 0.0}

    min_abs = int(cfg.get('min_grpo_abstract_tokens', 0))
    kl_coef = float(cfg.get('grpo_kl_coef', 0.02))
    named_params = _trainable_state(model)

    ref_log_probs = []
    if has_rl:
        cur_snapshot = _snapshot_cpu(named_params)
        was_training = model.training
        model.eval()
        try:
            _load_snapshot(named_params, ref_snapshot)
            with torch.inference_mode():
                for rollout in rollouts:
                    lp = rollout_log_probs(model, rollout, abs_tensor, norm_tensor, stop_mask, min_abs)
                    ref_log_probs.append(lp.detach())
        finally:
            _load_snapshot(named_params, cur_snapshot)
            model.train(was_training)

    optimizer.zero_grad(set_to_none=True)
    model.train()
    total_loss = 0.0
    total_kl = 0.0
    group_size = len(rollouts)
    if has_rl:
        advantages = [(r - mean_r) / std_r for r in rewards]
        for g, rollout in enumerate(rollouts):
            pol_lp = rollout_log_probs(model, rollout, abs_tensor, norm_tensor, stop_mask, min_abs)
            if pol_lp.numel() == 0:
                continue
            ref_lp = ref_log_probs[g]
            diff = ref_lp - pol_lp
            # Schulman k3 unbiased non-negative KL estimator.
            kl = diff.clamp(-20.0, 20.0).exp() - diff - 1.0
            adv = advantages[g]
            loss_g = (-(adv * pol_lp - kl_coef * kl).mean()) / group_size
            if not torch.isfinite(loss_g):
                raise FloatingPointError('Non-finite GRPO loss; stopped without corrupting weights.')
            loss_g.backward()
            total_loss += float(loss_g.item())
            total_kl += float(kl.mean().item()) / group_size

    cot_loss_val = None
    if cot_anchor_w > 0 and cot_batch is not None:
        if str(cfg.get('cot_anchor_mode', 'ce')).lower() == 'self_kl':
            c_loss, c_detail = cot_self_kl_loss(model, [cot_batch], normal_vocab_size=norm_tensor.shape[0] if norm_tensor.numel() else None)
            cot_loss_val = float(c_detail['cot_self_kl'])
        else:
            c_loss, c_detail = loss_many(model, [cot_batch], False)
            cot_loss_val = float(c_detail['answer_loss'])
        if not torch.isfinite(c_loss):
            raise FloatingPointError('Non-finite GRPO CoT anchor loss; stopped without corrupting weights.')
        (cot_anchor_w * c_loss).backward()

    norm = torch.nn.utils.clip_grad_norm_([p for _, p in named_params], float(cfg['max_grad_norm']))
    if not torch.isfinite(norm):
        raise FloatingPointError('Non-finite GRPO gradient; optimizer step not applied.')
    optimizer.step()
    return {'skipped': not has_rl, 'mean_reward': mean_r, 'std_reward': std_r,
            'loss': total_loss, 'kl': total_kl, 'cot_anchor_loss': cot_loss_val, 'grad_norm': float(norm)}


def smoke_grpo_step(model, embedding, tokenizer, row, cfg):
    """Run one disposable tiny GRPO rollout+update during smoke check to prove finite gradients."""
    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    code_ids = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']))
    abs_allowed = code_ids + [end]
    special_set = set(embedding.ids.tolist())
    normal_ids = [i for i in range(len(tokenizer)) if i not in special_set]
    device = model.device
    abs_tensor = torch.tensor(abs_allowed, device=device, dtype=torch.long)
    norm_tensor = torch.tensor(normal_ids, device=device, dtype=torch.long)
    stop_mask = torch.tensor([tok == end for tok in abs_allowed], device=device, dtype=torch.bool)

    tiny_cfg = dict(cfg, grpo_group_size=2, grpo_max_abstract_tokens=4, grpo_max_answer_tokens=4,
                    min_grpo_abstract_tokens=0, grpo_kl_coef=0.02, max_grad_norm=1.0, grpo_judge_enabled=False)
    named_params = _trainable_state(model)
    ref_snapshot = _snapshot_cpu(named_params)
    token_param = embedding.rows
    lora = [p for _, p in named_params if p is not token_param]
    opt = torch.optim.AdamW([
        {'params': lora, 'lr': float(cfg.get('grpo_lora_lr', 2e-5))},
        {'params': [token_param], 'lr': float(cfg.get('grpo_token_lr', 5e-4))},
    ], weight_decay=0)
    rollouts = _generate_group(model, tokenizer, row, tiny_cfg, 0, code_ids, normal_ids, begin, end)
    # Guarantee distinct advantages in smoke check so backward + step are exercised cleanly.
    if len(set(r['reward'] for r in rollouts)) < 2:
        rollouts[0]['reward'] = 1.0
        rollouts[1]['reward'] = 0.0
    stats = _grpo_update_step(model, opt, ref_snapshot, rollouts, tiny_cfg, abs_tensor, norm_tensor, stop_mask)
    return {'passed': not stats['skipped'] and math.isfinite(stats['loss']) and math.isfinite(stats['grad_norm']),
            'stats': stats, 'rollout_codes': [len(r['codes']) for r in rollouts]}


def run_grpo(model, embedding, tokenizer, train_rows, cfg, root, state, checkpoint_fn, validate_fn, resume_optimizer=False):
    """Run resumable constrained on-policy GRPO RL stage and save final checkpoint."""
    if cfg.get('grpo_exact_policy', False):
        validate_sampling_contract(cfg)
    root = Path(root)
    ref_path = root / 'grpo-ref.pt'
    named_params = _trainable_state(model)
    if state.get('stage') == 'grpo' and ref_path.exists():
        ref_snapshot = torch.load(ref_path, map_location='cpu', weights_only=True)
    else:
        ref_snapshot = _snapshot_cpu(named_params)
        torch.save(ref_snapshot, ref_path)

    token_param = embedding.rows
    lora = [p for _, p in named_params if p is not token_param]
    optimizer = torch.optim.AdamW([
        {'params': lora, 'lr': float(cfg.get('grpo_lora_lr', 2e-5))},
        {'params': [token_param], 'lr': float(cfg.get('grpo_token_lr', 5e-4))},
    ], weight_decay=0)

    latest_file = root / 'latest.json'
    if resume_optimizer and latest_file.exists():
        latest = json_load(latest_file)
        saved = torch.load(root / latest['path'] / 'training.pt', map_location='cpu', weights_only=True)
        optimizer.load_state_dict(saved['optimizer'])
        torch.set_rng_state(saved['torch_rng'])
        if saved.get('cuda_rng') and torch.cuda.is_available():
            torch.cuda.set_rng_state_all(saved['cuda_rng'])
        random.setstate(saved['python_rng'])

    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    code_ids = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']))
    abs_allowed = code_ids + [end]
    special_set = set(embedding.ids.tolist())
    normal_ids = [i for i in range(len(tokenizer)) if i not in special_set]
    device = model.device
    abs_tensor = torch.tensor(abs_allowed, device=device, dtype=torch.long)
    norm_tensor = torch.tensor(normal_ids, device=device, dtype=torch.long)
    stop_mask = torch.tensor([tok == end for tok in abs_allowed], device=device, dtype=torch.bool)

    rng = random.Random(int(cfg['seed']) + 777)
    order = list(range(len(train_rows)))
    rng.shuffle(order)

    total_steps = int(cfg['grpo_steps'])
    start_step = int(state.get('grpo_step', 0))
    phases = 2 * int(cfg['policy_iterations'])
    every = int(cfg['checkpoint_every_updates'])

    state = dict(state, stage='grpo', grpo_step=start_step, complete=False)
    for step in range(start_step, total_steps):
        row = train_rows[order[step % len(order)]]
        sync()
        t0 = time.perf_counter()
        rollouts = _generate_group(model, tokenizer, row, cfg, step, code_ids, normal_ids, begin, end)
        use_self_kl = str(cfg.get('cot_anchor_mode', 'ce')).lower() == 'self_kl'
        max_cot_tok = int(cfg.get('cot_anchor_max_tokens', 128 if use_self_kl else 0))
        cot_batch = make_cot_batch(tokenizer, row, cfg, include_eos=not use_self_kl, max_cot_tokens=max_cot_tok) if float(cfg.get('grpo_cot_anchor_weight', 0.0)) > 0 else None
        stats = _grpo_update_step(model, optimizer, ref_snapshot, rollouts, cfg, abs_tensor, norm_tensor, stop_mask, cot_batch=cot_batch)
        sync()
        elapsed = time.perf_counter() - t0

        state = dict(state, stage='grpo', grpo_step=step + 1, updates=state['updates'] + 1)
        code_lens = [len(r['codes']) for r in rollouts]
        uniq_cnts = [r.get('unique_codes', len(set(r['codes']))) for r in rollouts]
        ans_lens = [len(r['ans_tokens']) for r in rollouts]
        correct_cnt = sum(1 for r in rollouts if r['correct'])
        empty_cnt = sum(1 for r in rollouts if len(r['codes']) == 0)
        judge_meta = rollouts[0].get('judge_meta') if rollouts else {}
        judge_sec = float((judge_meta or {}).get('judge_seconds', 0.0))
        compute_sec = max(0.0, elapsed - judge_sec)

        append_jsonl(root / 'grpo.jsonl', {
            'step': step + 1,
            'id': row['id'],
            'seconds': elapsed,
            'judge_seconds': judge_sec,
            'train_compute_seconds': compute_sec,
            **stats,
            'correct_count': correct_cnt,
            'empty_count': empty_cnt,
            'code_lengths': code_lens,
            'unique_codes': uniq_cnts,
            'answer_lengths': ans_lens,
            'judge_scores': [r.get('judge_score') for r in rollouts],
            'judge_meta': judge_meta,
            'cf_gains': [r.get('cf_gain', 0.0) for r in rollouts],
            'rewards': [r['reward'] for r in rollouts],
        })
        print(
            f"[grpo {step + 1}/{total_steps}] r={stats['mean_reward']:.2f} "
            f"ok={correct_cnt}/{len(rollouts)} empty={empty_cnt}/{len(rollouts)} "
            f"abs={sum(code_lens)/len(code_lens):.1f} uniq={sum(uniq_cnts)/len(uniq_cnts):.1f} kl={stats['kl']:.4f} "
            f"{'SKIP ' if stats['skipped'] else ''}gpu={compute_sec:.1f}s judge={judge_sec:.1f}s",
            flush=True,
        )
        if state['updates'] % every == 0 and step + 1 < total_steps:
            checkpoint_fn(model, embedding, tokenizer, optimizer, state, root)

    validate_fn(model, tokenizer, cfg, root, phases)
    state = dict(state, stage='grpo', phase=phases + 1, grpo_step=total_steps, complete=True)
    checkpoint_fn(model, embedding, tokenizer, optimizer, state, root)
    return state


def json_load(path):
    import json
    return json.loads(Path(path).read_text(encoding='utf-8'))
