"""Build LoRA plus tied trainable token rows, single-pass bottleneck losses and cached autoregressive decoding for Qwen3."""

import math
import time
import torch
from torch import nn
from torch.nn import functional as F
from .protocol import ABSTRACT, ANSWER, BEGIN, COT, END, PROMPT, TEXT, layout, code_names


class TokenRows(nn.Module):
    def __init__(self, embedding, token_ids, seed):
        super().__init__()
        self.base = embedding
        self.base.weight.requires_grad_(False)
        self.register_buffer('ids', torch.tensor(token_ids, device=embedding.weight.device))
        generator = torch.Generator(device=embedding.weight.device).manual_seed(seed)
        scale = embedding.weight.detach().float().std()
        initial = torch.randn((len(token_ids), embedding.weight.shape[1]), generator=generator,
                              device=embedding.weight.device, dtype=embedding.weight.dtype) * scale
        self.rows = nn.Parameter(initial)

    @property
    def weight(self):
        return self.base.weight

    def forward(self, ids):
        old = self.base(ids)
        matches = ids.unsqueeze(-1) == self.ids
        indices = matches.long().argmax(-1)
        new = F.embedding(indices, self.rows)
        return torch.where(matches.any(-1).unsqueeze(-1), new, old)


class TokenHead(nn.Module):
    def __init__(self, head, embedding):
        super().__init__()
        self.base = head
        self.embedding = embedding

    @property
    def weight(self):
        return self.base.weight

    def forward(self, hidden):
        logits = self.base(hidden)
        updated = F.linear(hidden, self.embedding.rows)
        return logits.index_copy(-1, self.embedding.ids, updated)


def sync():
    if torch.cuda.is_available():
        torch.cuda.synchronize()


def load_model(config, tokenizer, device='cuda', adapter=None):
    from transformers import AutoModelForCausalLM
    from peft import LoraConfig, get_peft_model, PeftModel
    torch.manual_seed(config['seed'])
    dtype = torch.bfloat16 if device == 'cuda' else torch.float32
    model = AutoModelForCausalLM.from_pretrained(
        config['model'], revision=config['model_revision'], dtype=dtype,
        attn_implementation=config['attention'], low_cpu_mem_usage=True)
    if len(tokenizer) > model.get_input_embeddings().weight.shape[0]:
        model.resize_token_embeddings(len(tokenizer))
    if not model.config.tie_word_embeddings:
        raise ValueError('This pilot expects tied input/output weights (Qwen3-4B).')
    if adapter:
        model = PeftModel.from_pretrained(model, str(adapter), is_trainable=True)
    else:
        model = get_peft_model(model, LoraConfig(
            r=config['lora_rank'], lora_alpha=config['lora_alpha'], lora_dropout=0.0,
            target_modules=['q_proj', 'k_proj', 'v_proj', 'o_proj', 'gate_proj', 'up_proj', 'down_proj'],
            task_type='CAUSAL_LM', bias='none'))
    model.to(device)
    names = code_names(config['codebook_size']) + ['<beginabstract>', '<endabstract>']
    ids = tokenizer.convert_tokens_to_ids(names)
    embedding = TokenRows(model.get_input_embeddings(), ids, config['seed'])
    head = TokenHead(model.get_output_embeddings(), embedding)
    model.set_input_embeddings(embedding)
    model.set_output_embeddings(head)
    if adapter:
        saved = torch.load(str(adapter / 'token_rows.pt'), map_location=device, weights_only=True)
        if saved['ids'] != ids:
            raise ValueError('Checkpoint token IDs differ from tokenizer.')
        embedding.rows.data.copy_(saved['rows'].to(device=device, dtype=dtype))
    model.config.use_cache = False
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={'use_reentrant': False})
    return model, embedding


def save_adapter(model, embedding, tokenizer, path):
    path.mkdir(parents=True, exist_ok=True)
    model.save_pretrained(path, save_embedding_layers=False)
    tokenizer.save_pretrained(path)
    torch.save({'ids': embedding.ids.tolist(), 'rows': embedding.rows.detach().cpu()}, path / 'token_rows.pt')


def prompt_ids(tokenizer, question, instruction):
    from .protocol import SYSTEM
    return tokenizer.apply_chat_template([
        {'role': 'system', 'content': SYSTEM},
        {'role': 'user', 'content': question + '\n\n' + instruction}],
        tokenize=True, add_generation_prompt=True, enable_thinking=False)


def make_batch(tokenizer, row, codes, config, bottleneck):
    from .protocol import ABSTRACT
    prompt = prompt_ids(tokenizer, row['problem'], ABSTRACT)
    cot = tokenizer.encode(row['solution'] + '\n', add_special_tokens=False) if bottleneck else []
    answer = tokenizer.encode(row['gold'], add_special_tokens=False)
    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    ids, segments, targets = layout(prompt, cot, codes, begin, end, answer,
                                    tokenizer.eos_token_id, bottleneck, config['supervise_delimiters'], config.get('supervise_end'))
    if len(ids) > config['max_length']:
        raise ValueError(f"Sample {row['id']} exceeds max_length; no silent truncation.")
    return ids, segments, targets


def make_cot_batch(tokenizer, row, config, include_eos=True, max_cot_tokens=0):
    """Build standard causal verbal-CoT batch ([TEXT prompt] + [solution]) to prevent CoT forgetting."""
    prompt = prompt_ids(tokenizer, row['problem'], TEXT)
    cot = tokenizer.encode(row['solution'], add_special_tokens=False)
    if max_cot_tokens and max_cot_tokens > 0:
        cot = cot[:int(max_cot_tokens)]
    if include_eos:
        cot = cot + [tokenizer.eos_token_id]
    if not cot:
        return None
    ids = prompt + cot
    if len(ids) > config['max_length']:
        return None
    segments = [0] * len(prompt) + [ANSWER] * len(cot)
    targets = [False] * len(prompt) + [True] * len(cot)
    return ids, segments, targets


def cot_self_kl_loss(model, batches, temp=1.0, normal_vocab_size=None):
    """Compute KL(P_base || P_lora) on TEXT-mode CoT prefixes to preserve base reasoning without memorizing short solutions."""
    from contextlib import nullcontext
    device = model.device
    length = max(len(b[0]) for b in batches)
    inputs = torch.zeros((len(batches), length), device=device, dtype=torch.long)
    mask = torch.zeros((len(batches), length), device=device, dtype=torch.long)
    for i, (ids, _, _) in enumerate(batches):
        n = len(ids)
        inputs[i, :n] = torch.tensor(ids, device=device)
        mask[i, :n] = 1
    base = model.get_base_model() if hasattr(model, 'get_base_model') else model
    head = model.get_output_embeddings()
    ctx = model.disable_adapter() if hasattr(model, 'disable_adapter') else nullcontext()
    was_training = model.training
    model.eval()
    base_probs = []
    try:
        with torch.no_grad(), ctx:
            base_hid = base.model(input_ids=inputs, attention_mask=mask, use_cache=False).last_hidden_state
            for i, (ids, _, targets) in enumerate(batches):
                sel = torch.tensor(targets[1:], device=device)
                h_sel = base_hid[i, :len(ids) - 1][sel]
                lg = head(h_sel).float()
                if normal_vocab_size:
                    lg = lg[:, :int(normal_vocab_size)]
                base_probs.append(F.softmax(lg / float(temp), dim=-1).detach().clone())
    finally:
        model.train(was_training)

    lora_hid = base.model(input_ids=inputs, attention_mask=mask, use_cache=False).last_hidden_state
    losses = []
    for i, (ids, _, targets) in enumerate(batches):
        sel = torch.tensor(targets[1:], device=device)
        h_sel = lora_hid[i, :len(ids) - 1][sel]
        lg = head(h_sel).float()
        if normal_vocab_size:
            lg = lg[:, :int(normal_vocab_size)]
        log_p = F.log_softmax(lg / float(temp), dim=-1)
        losses.append(F.kl_div(log_p, base_probs[i], reduction='batchmean') * (float(temp) * float(temp)))
    loss = torch.stack(losses).mean()
    return loss, {'cot_self_kl': float(loss.item())}


def attention_bias(segments, bottleneck, device, dtype, blocked_cols=None):
    groups = torch.tensor(segments, device=device)
    allowed = torch.ones((len(segments), len(segments)), device=device, dtype=torch.bool).tril_()
    if bottleneck:
        blocked = ((groups == END) | (groups == ANSWER))[:, None] & ((groups == COT) | (groups == BEGIN))[None, :]
        allowed &= ~blocked
    if blocked_cols:
        cols = torch.zeros(len(segments), device=device, dtype=torch.bool)
        cols[list(blocked_cols)] = True
        p_block = ((groups == END) | (groups == ANSWER))[:, None] & cols[None, :]
        allowed &= ~p_block
    mask = torch.zeros((1, 1, len(segments), len(segments)), device=device, dtype=dtype)
    return mask.masked_fill_(~allowed, torch.finfo(dtype).min)


def blocked_prompt_indices(tokenizer, problem_text, config, prompt_tokens=None):
    """Return PROMPT token indices to hide from (END, ANSWER) under v7 bottleneck modes."""
    mode = str(config.get('answer_prompt_mask_mode', 'none') or 'none').lower()
    if mode == 'none':
        return []
    ptoks = prompt_tokens if prompt_tokens is not None else prompt_ids(tokenizer, problem_text, ABSTRACT)
    if mode == 'all':
        return list(range(len(ptoks)))
    if mode != 'numbers':
        raise ValueError(f'Unknown answer_prompt_mask_mode: {mode}')
    etoks = prompt_ids(tokenizer, '', ABSTRACT)
    l_pre = 0
    lim = min(len(ptoks), len(etoks))
    while l_pre < lim and ptoks[l_pre] == etoks[l_pre]:
        l_pre += 1
    l_suf = 0
    while l_suf < (lim - l_pre) and ptoks[len(ptoks) - 1 - l_suf] == etoks[len(etoks) - 1 - l_suf]:
        l_suf += 1
    end_idx = len(ptoks) - l_suf
    blocked = []
    in_dollar = False
    in_bracket = False
    for idx in range(l_pre, end_idx):
        s = tokenizer.decode([ptoks[idx]])
        was_math = in_dollar or in_bracket
        has_math = any(ch.isdigit() or ch in '$\\^_{}=+-*/<>|%' for ch in s)
        # Toggle delimiter tracking on unescaped $ or \[ / \] or \( / \)
        clean_s = s.replace('\\$', '')
        if clean_s.count('$') % 2 == 1:
            in_dollar = not in_dollar
        if '\\[' in s or '\\(' in s:
            in_bracket = True
        if '\\]' in s or '\\)' in s:
            in_bracket = False
        if was_math or has_math or in_dollar or in_bracket:
            blocked.append(idx)
    return blocked


def corrupt_codes(codes, codebook_ids, donor_codes=None, seed=0):
    """Create an order-corrupted or donor-swapped abstract sequence for counterfactual supervision."""
    import random as _random
    if not codes:
        return []
    rng = _random.Random(seed)
    if donor_codes and (len(set(codes)) <= 1 or rng.random() < 0.5):
        rep = (list(donor_codes) * ((len(codes) + len(donor_codes) - 1) // len(donor_codes)))[:len(codes)]
        if rep != list(codes):
            return rep
    roll = rng.random()
    if codebook_ids and roll < 0.5:
        pool = [int(t) for t in codebook_ids]
        rand_seq = [rng.choice(pool) for _ in codes]
        if rand_seq != list(codes):
            return rand_seq
    shuffled = list(codes)
    if len(set(shuffled)) > 1:
        for _ in range(8):
            rng.shuffle(shuffled)
            if shuffled != list(codes):
                return shuffled
    if codebook_ids:
        pool = [int(t) for t in codebook_ids]
        return [rng.choice(pool) for _ in codes]
    return shuffled


def teacher_cot_targets(model, tokenizer, row, config):
    """Extract frozen base-model answer logits and final CoT hidden state via disable_adapter()."""
    prompt = prompt_ids(tokenizer, row['problem'], TEXT)
    cot_bridge = tokenizer.encode(row['solution'] + '\nFinal Answer: ', add_special_tokens=False)
    answer = tokenizer.encode(row['gold'], add_special_tokens=False) + [tokenizer.eos_token_id]
    ids = prompt + cot_bridge + answer
    if len(ids) > int(config['max_length']):
        return None
    device = model.device
    input_ids = torch.tensor([ids], device=device, dtype=torch.long)
    mask = torch.ones_like(input_ids)
    n_ctx = len(prompt) + len(cot_bridge)
    n_ans = len(answer)
    from contextlib import nullcontext
    ctx = model.disable_adapter() if hasattr(model, 'disable_adapter') else nullcontext()
    was_training = model.training
    model.eval()
    try:
        with torch.inference_mode(), ctx:
            base = model.get_base_model() if hasattr(model, 'get_base_model') else model
            hidden = base.model(input_ids=input_ids, attention_mask=mask, use_cache=False).last_hidden_state[0]
            pred_hidden = hidden[n_ctx - 1:n_ctx - 1 + n_ans]
            logits = model.get_output_embeddings()(pred_hidden)
            return {
                'answer_ids': answer,
                'answer_logits': logits.detach(),
                'end_hidden': pred_hidden[0].detach(),
            }
    finally:
        model.train(was_training)


def compute_v4_aux_loss(model, tokenizer, row, good_codes, donor_codes, good_aux, config, seed,
                        codebook_ids=None, normal_vocab_size=None, bottleneck=False, blocked_cols=None):
    """Compute symmetric counterfactual margin/KL divergence, unlikelihood, donor repulsion, prefix gain, and teacher distillation."""
    cf_w = float(config.get('counterfactual_margin_weight', 0.0))
    cf_margin = float(config.get('counterfactual_margin', 0.5))
    rep_w = float(config.get('cf_state_repulsion_weight', 0.0))
    rep_max_cos = float(config.get('cf_state_repulsion_max_cos', 0.85))
    logit_cf_w = float(config.get('answer_logit_cf_weight', 0.0))
    logit_cf_margin = float(config.get('answer_logit_cf_margin', 0.5))
    unlik_w = float(config.get('bad_code_unlikelihood_weight', 0.0))
    pref_w = float(config.get('prefix_info_gain_weight', 0.0))
    pref_margin = float(config.get('prefix_info_gain_margin', 0.2))
    kl_w = float(config.get('teacher_logit_kl_weight', 0.0))
    hid_w = float(config.get('teacher_hidden_align_weight', 0.0))
    total = good_aux['answer_loss_tensor'].new_zeros(())
    detail = {}

    need_bad = (cf_w > 0 or rep_w > 0 or logit_cf_w > 0 or unlik_w > 0) and len(good_codes) >= 2
    need_pref = (pref_w > 0) and len(good_codes) >= 4
    if need_bad or need_pref:
        extra_batches, roles = [], []
        if bottleneck:
            extra_batches.append(make_batch(tokenizer, row, good_codes, config, False))
            roles.append('good')
        if need_bad:
            bad_codes = corrupt_codes(good_codes, codebook_ids, donor_codes=donor_codes, seed=seed)
            extra_batches.append(make_batch(tokenizer, row, bad_codes, config, False))
            roles.append('bad')
        if need_pref:
            half_codes = list(good_codes[:max(2, len(good_codes) // 2)])
            extra_batches.append(make_batch(tokenizer, row, half_codes, config, False))
            roles.append('half')

        extra_blocks = [blocked_cols] * len(extra_batches) if blocked_cols else None
        _, extra_info = loss_many(model, extra_batches, False,
                                  balance_losses=True, abstract_loss_weight=0.0, return_aux=True,
                                  blocked_cols_list=extra_blocks)
        by_role = {role: aux for role, aux in zip(roles, extra_info['_aux'])}
        good_cf = by_role['good'] if 'good' in by_role else good_aux
        good_cf_ans = good_cf['answer_loss_tensor']
        good_cf_hid = good_cf.get('end_hidden')
        good_cf_logits = good_cf['answer_logits']

        if need_bad:
            bad_cf = by_role['bad']
            bad_loss = bad_cf['answer_loss_tensor']
            bad_hid = bad_cf.get('end_hidden')
            bad_logits = bad_cf['answer_logits']
            if cf_w > 0:
                cf_hinge = F.relu(cf_margin - (bad_loss - good_cf_ans))
                total = total + cf_w * cf_hinge
                detail['cf_loss'] = float(cf_hinge.item())
                detail['cf_margin_gap'] = float((bad_loss - good_cf_ans).detach().item())
            if rep_w > 0 and good_cf_hid is not None and bad_hid is not None:
                cf_cos = F.cosine_similarity(good_cf_hid.float(), bad_hid.float(), dim=-1)
                rep_hinge = F.relu(cf_cos - rep_max_cos)
                total = total + rep_w * rep_hinge
                detail['cf_state_cos'] = float(cf_cos.item())
                detail['cf_state_repulsion'] = float(rep_hinge.item())
            if (logit_cf_w > 0 or unlik_w > 0) and good_cf_logits.shape == bad_logits.shape:
                v_lim = int(normal_vocab_size) if normal_vocab_size else good_cf_logits.shape[-1]
                # Unidirectional by default: push bad_codes prediction away from detached good distribution
                # so the model cannot degrade good_codes accuracy just to create separation.
                detach_good = bool(config.get('answer_logit_cf_detach_good', True))
                lg = F.log_softmax(good_cf_logits[:, :v_lim].float(), dim=-1)
                lb = F.log_softmax(bad_logits[:, :v_lim].float(), dim=-1)
                if logit_cf_w > 0:
                    if detach_good:
                        pg = lg.detach().exp()
                        div_val = (pg * (lg.detach() - lb)).sum(dim=-1).mean()
                    else:
                        pg = lg.exp()
                        pb = lb.exp()
                        div_val = 0.5 * ((pg * (lg - lb)).sum(dim=-1).mean() + (pb * (lb - lg)).sum(dim=-1).mean())
                    lcf_hinge = F.relu(logit_cf_margin - div_val)
                    total = total + logit_cf_w * lcf_hinge
                    detail['answer_logit_sym_kl'] = float(div_val.item())
                    detail['answer_logit_cf_loss'] = float(lcf_hinge.item())
                if unlik_w > 0:
                    ans_lbl = bad_cf['answer_labels']
                    valid = ans_lbl < v_lim
                    if valid.any():
                        p_bad_gold = lb[valid].exp().gather(-1, ans_lbl[valid].unsqueeze(-1)).squeeze(-1).clamp(max=1.0 - 1e-6)
                        unlik_loss = -torch.log((1.0 - p_bad_gold).clamp_min(1e-6)).mean()
                        total = total + unlik_w * unlik_loss
                        detail['bad_code_unlikelihood'] = float(unlik_loss.item())
                        detail['bad_p_gold_mean'] = float(p_bad_gold.mean().item())

        if need_pref:
            half_ans = by_role['half']['answer_loss_tensor']
            pref_gap = half_ans - good_cf_ans
            pref_hinge = F.relu(pref_margin - pref_gap)
            total = total + pref_w * pref_hinge
            detail['prefix_gap'] = float(pref_gap.detach().item())
            detail['prefix_info_loss'] = float(pref_hinge.item())

    if kl_w > 0 or hid_w > 0:
        t_data = teacher_cot_targets(model, tokenizer, row, config)
        if t_data is not None and good_aux['answer_logits'].shape[0] == t_data['answer_logits'].shape[0]:
            v_lim = int(normal_vocab_size) if normal_vocab_size else good_aux['answer_logits'].shape[-1]
            if kl_w > 0:
                temp = float(config.get('teacher_kl_temp', 1.5))
                s_logp = F.log_softmax(good_aux['answer_logits'][:, :v_lim].float() / temp, dim=-1)
                t_prob = F.softmax(t_data['answer_logits'][:, :v_lim].float() / temp, dim=-1)
                kl_loss = F.kl_div(s_logp, t_prob, reduction='batchmean') * (temp * temp)
                total = total + kl_w * kl_loss
                detail['teacher_kl_loss'] = float(kl_loss.item())
            if hid_w > 0 and good_aux.get('end_hidden') is not None:
                cos = F.cosine_similarity(good_aux['end_hidden'].float(), t_data['end_hidden'].float(), dim=-1)
                hid_loss = 1.0 - cos
                total = total + hid_w * hid_loss
                detail['teacher_hidden_cos'] = float(cos.item())
                detail['teacher_hidden_loss'] = float(hid_loss.item())

    return total, detail


def loss_parts(model, batch, bottleneck, balance_losses=False, abstract_loss_weight=1.0,
               codebook_ids=None, codebook_balance_weight=0.0, codebook_label_smoothing=0.0,
               return_aux=False, blocked_cols=None):
    b_list = [blocked_cols] if blocked_cols is not None else None
    return loss_many(model, [batch], bottleneck, balance_losses=balance_losses,
                     abstract_loss_weight=abstract_loss_weight, codebook_ids=codebook_ids,
                     codebook_balance_weight=codebook_balance_weight,
                     codebook_label_smoothing=codebook_label_smoothing, return_aux=return_aux,
                     blocked_cols_list=b_list)


def loss_many(model, batches, bottleneck, balance_losses=False, abstract_loss_weight=1.0,
              codebook_ids=None, codebook_balance_weight=0.0, codebook_label_smoothing=0.0,
              return_aux=False, blocked_cols_list=None):
    device = model.device
    length = max(len(batch[0]) for batch in batches)
    inputs = torch.zeros((len(batches), length), device=device, dtype=torch.long)
    mask = torch.full((len(batches), 1, length, length), torch.finfo(model.dtype).min,
                      device=device, dtype=model.dtype)
    for i, (ids, segments, _) in enumerate(batches):
        n = len(ids)
        inputs[i, :n] = torch.tensor(ids, device=device)
        b_cols = blocked_cols_list[i] if blocked_cols_list and i < len(blocked_cols_list) else None
        mask[i, :, :n, :n] = attention_bias(segments, bottleneck, device, model.dtype, blocked_cols=b_cols)[0]
        for j in range(n, length):
            mask[i, 0, j, j] = 0
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    hidden = base.model(input_ids=inputs, attention_mask=mask, use_cache=False).last_hidden_state
    cb_tensor = torch.tensor(codebook_ids, device=device, dtype=torch.long) if codebook_ids is not None else None
    losses, answer_losses, abstract_losses, non_stop_probs = [], [], [], []
    aux_items = []
    answer_count = abstract_count = 0
    for i, (ids, segments, targets) in enumerate(batches):
        selected = torch.tensor(targets[1:], device=device)
        labels = torch.tensor(ids[1:], device=device)
        sel_hidden = hidden[i, :len(ids)-1][selected]
        logits = model.get_output_embeddings()(sel_hidden)
        sel_labels = labels[selected]
        answer = torch.tensor(segments[1:], device=device)[selected] == ANSWER
        ans_logits = logits[answer]
        ans_values = F.cross_entropy(ans_logits.float(), sel_labels[answer], reduction='none')
        ans_mean = ans_values.mean()
        answer_losses.append(ans_mean)
        if return_aux:
            aux_items.append({
                'answer_loss_tensor': ans_mean,
                'answer_logits': ans_logits,
                'answer_labels': sel_labels[answer],
                'end_hidden': sel_hidden[answer][0] if answer.any() else None,
            })
        if (~answer).any():
            abs_labels = sel_labels[~answer]
            if cb_tensor is not None:
                matches = abs_labels.unsqueeze(-1) == cb_tensor.unsqueeze(0)
                if not matches.any(-1).all():
                    raise ValueError('Abstract target outside constrained codebook_ids.')
                cb_targets = matches.long().argmax(-1)
                abs_logits = logits[~answer][:, cb_tensor].float()
                abs_values = F.cross_entropy(abs_logits, cb_targets, reduction='none',
                                             label_smoothing=float(codebook_label_smoothing))
                non_stop = cb_targets < (len(codebook_ids) - 1)
                if non_stop.any() and len(codebook_ids) > 1:
                    non_stop_probs.append(abs_logits[non_stop, :-1].softmax(dim=-1))
            else:
                abs_values = F.cross_entropy(logits[~answer].float(), abs_labels, reduction='none')
            abs_mean = abs_values.mean()
            abstract_losses.append(abs_mean)
            if balance_losses:
                sample_loss = ans_mean + abstract_loss_weight * abs_mean
            else:
                all_vals = torch.cat([ans_values, abs_values])
                sample_loss = all_vals.mean()
        else:
            sample_loss = ans_mean
        losses.append(sample_loss)
        answer_count += int(answer.sum())
        abstract_count += int((~answer).sum())
    loss = torch.stack(losses).mean()
    div_loss = loss.new_zeros(())
    if codebook_balance_weight > 0 and non_stop_probs:
        p_bar = torch.cat(non_stop_probs, dim=0).mean(dim=0)
        div_loss = (p_bar * (p_bar + 1e-8).log()).sum() + math.log(p_bar.numel())
        loss = loss + float(codebook_balance_weight) * div_loss
    info = {'loss': loss.item(), 'answer_loss': torch.stack(answer_losses).mean().item(),
            'abstract_loss': torch.stack(abstract_losses).mean().item() if abstract_losses else None,
            'diversity_loss': float(div_loss.item()),
            'answer_targets': answer_count, 'abstract_targets': abstract_count,
            'sequence_tokens': sum(len(b[0]) for b in batches), 'microbatch_size': len(batches)}
    if return_aux:
        info['_aux'] = aux_items
    return loss, info


def _apply_repetition_penalty(scores, seen_counts, penalty, frequency_penalty=0.0):
    if (penalty <= 1.0 and frequency_penalty <= 0.0) or not seen_counts:
        return scores
    out = scores.clone()
    if isinstance(seen_counts, dict):
        items = seen_counts.items()
    else:
        items = ((idx, 1) for idx in seen_counts)
    for idx, cnt in items:
        if cnt <= 0:
            continue
        if penalty > 1.0:
            out[idx] = out[idx] / penalty if out[idx] > 0 else out[idx] * penalty
        if frequency_penalty > 0.0:
            out[idx] = out[idx] - float(frequency_penalty) * cnt
    return out


def _mask_repeated_ngrams(scores, seq, id_to_pos, stop_mask, ngram_size):
    """Mask non-stop token continuations that would repeat an already emitted n-gram."""
    n = int(ngram_size)
    if n < 2 or len(seq) < n - 1:
        return scores
    k = n - 1
    tail = seq[-k:]
    banned = []
    for i in range(len(seq) - k):
        if seq[i:i + k] == tail:
            nxt = seq[i + k]
            pos = id_to_pos.get(nxt)
            if pos is not None and not bool(stop_mask[pos].item()):
                banned.append(pos)
    if not banned:
        return scores
    out = scores.clone()
    out[banned] = float('-inf')
    if not torch.isfinite(out).any():
        return scores
    return out


@torch.inference_mode()
def decode(model, prefix, allowed_ids, max_tokens, stop_ids, sample=False, seed=0, capture=False,
           min_tokens=0, temperature=1.0, repetition_penalty=1.0, frequency_penalty=0.0,
           no_repeat_ngram_size=0):
    if not prefix:
        raise ValueError('Empty generation prefix.')
    was_training = model.training
    model.eval()
    device = model.device
    generator = torch.Generator(device=device).manual_seed(seed)
    allowed = torch.tensor(allowed_ids, device=device)
    id_to_pos = {tok: idx for idx, tok in enumerate(allowed_ids)}
    stop_mask = torch.tensor([tok in stop_ids for tok in allowed_ids], device=device, dtype=torch.bool)
    tokens, hidden = [], []
    seen_counts = {}
    full_mask = torch.ones((1, len(prefix)+max_tokens), device=device, dtype=torch.long)
    cache = None
    ids = torch.tensor([prefix], device=device)
    sync()
    start = time.perf_counter()
    ttft, prefill = None, None
    reason = 'length'
    try:
        for i in range(max_tokens):
            total = len(prefix) + i
            out = model(input_ids=ids, attention_mask=full_mask[:, :total],
                        past_key_values=cache, use_cache=True, logits_to_keep=1)
            cache = out.past_key_values
            scores = out.logits[0, -1, allowed].float()
            scores = _apply_repetition_penalty(scores, seen_counts, repetition_penalty, frequency_penalty)
            if no_repeat_ngram_size >= 2:
                scores = _mask_repeated_ngrams(scores, tokens, id_to_pos, stop_mask, no_repeat_ngram_size)
            if i < min_tokens and stop_mask.any() and (~stop_mask).any():
                scores = scores.masked_fill(stop_mask, float('-inf'))
            if sample:
                probs = (scores / max(1e-5, temperature)).softmax(-1)
                choice = torch.multinomial(probs, 1, generator=generator)
            else:
                choice = scores.argmax().reshape(1)
            token = int(allowed[choice].item())
            if ttft is None:
                sync()
                ttft = time.perf_counter() - start
                prefill = ttft
            tokens.append(token)
            if token in stop_ids:
                reason = 'stop'
                break
            pos = id_to_pos[token]
            seen_counts[pos] = seen_counts.get(pos, 0) + 1
            ids = torch.tensor([[token]], device=device)
            del out
    finally:
        model.train(was_training)
    sync()
    elapsed = time.perf_counter() - start
    if capture:
        hidden = replay_predictors(model, prefix, tokens)
    return tokens, {'seconds': elapsed, 'ttft_seconds': ttft, 'prefill_and_first_token_seconds': prefill,
                    'generated_tokens': len(tokens), 'finish_reason': reason,
                    'tokens_per_second': len(tokens)/elapsed if elapsed else None}, hidden


@torch.inference_mode()
def decode_batch(model, prefix, allowed_ids, max_tokens, stop_ids, batch_size, sample=True, seeds=None,
                 min_tokens=0, temperature=1.0, repetition_penalty=1.0, frequency_penalty=0.0,
                 no_repeat_ngram_size=0):
    """Generate `batch_size` independent rollouts sharing a single prefix using batched KV-cache decoding."""
    if not prefix:
        raise ValueError('Empty generation prefix.')
    if batch_size <= 0:
        raise ValueError('batch_size must be positive.')
    was_training = model.training
    model.eval()
    device = model.device
    allowed = torch.tensor(allowed_ids, device=device)
    id_to_pos = {tok: idx for idx, tok in enumerate(allowed_ids)}
    stop_mask = torch.tensor([tok in stop_ids for tok in allowed_ids], device=device, dtype=torch.bool)
    gens = [torch.Generator(device=device).manual_seed(int(seeds[b]) if seeds else b) for b in range(batch_size)]
    sequences = [[] for _ in range(batch_size)]
    seen_counts = [{} for _ in range(batch_size)]
    finished = [False] * batch_size
    reasons = ['length'] * batch_size
    full_mask = torch.ones((batch_size, len(prefix) + max_tokens), device=device, dtype=torch.long)
    cache = None
    ids = torch.tensor([prefix] * batch_size, device=device)
    fallback_tok = int(allowed[(~stop_mask).nonzero(as_tuple=True)[0][0]].item()) if (~stop_mask).any() else int(allowed[0].item())
    try:
        for i in range(max_tokens):
            total = len(prefix) + i
            out = model(input_ids=ids, attention_mask=full_mask[:, :total],
                        past_key_values=cache, use_cache=True, logits_to_keep=1)
            cache = out.past_key_values
            scores = out.logits[:, -1, allowed].float()
            if i < min_tokens and stop_mask.any() and (~stop_mask).any():
                scores = scores.masked_fill(stop_mask.unsqueeze(0), float('-inf'))
            next_tokens = []
            for b in range(batch_size):
                if finished[b]:
                    next_tokens.append(fallback_tok)
                    continue
                row_scores = _apply_repetition_penalty(scores[b], seen_counts[b], repetition_penalty, frequency_penalty)
                if no_repeat_ngram_size >= 2:
                    row_scores = _mask_repeated_ngrams(row_scores, sequences[b], id_to_pos, stop_mask, no_repeat_ngram_size)
                if sample:
                    probs = (row_scores / max(1e-5, temperature)).softmax(-1)
                    choice = torch.multinomial(probs, 1, generator=gens[b])
                else:
                    choice = row_scores.argmax().reshape(1)
                tok = int(allowed[choice].item())
                sequences[b].append(tok)
                if tok in stop_ids:
                    finished[b] = True
                    reasons[b] = 'stop'
                else:
                    pos = id_to_pos[tok]
                    seen_counts[b][pos] = seen_counts[b].get(pos, 0) + 1
                next_tokens.append(tok)
            if all(finished):
                break
            ids = torch.tensor([[t] for t in next_tokens], device=device)
            del out
    finally:
        model.train(was_training)
    return sequences, reasons


@torch.inference_mode()
def decode_masked_answer(model, pre_end_prefix, end_id, blocked_cols, allowed_ids, max_tokens, stop_ids,
                         sample=False, seed=0, temperature=1.0):
    """Autoregressive answer decode from [end_id] while masking blocked_cols of pre_end_prefix via explicit position_ids."""
    if not blocked_cols:
        return decode(model, pre_end_prefix + [end_id], allowed_ids, max_tokens, stop_ids,
                      sample=sample, seed=seed, temperature=temperature)
    if not pre_end_prefix:
        raise ValueError('Empty prefix before end_id.')
    was_training = model.training
    model.eval()
    device = model.device
    generator = torch.Generator(device=device).manual_seed(seed)
    allowed = torch.tensor(allowed_ids, device=device)
    tokens = []
    n_pre = len(pre_end_prefix)
    ans_mask = torch.ones((1, n_pre + 1 + max_tokens), device=device, dtype=torch.long)
    ans_mask[0, list(blocked_cols)] = 0
    pre_ids = torch.tensor([pre_end_prefix], device=device)
    pre_mask = torch.ones((1, n_pre), device=device, dtype=torch.long)
    pre_pos = torch.arange(n_pre, device=device).unsqueeze(0)
    sync()
    start = time.perf_counter()
    ttft = None
    reason = 'length'
    try:
        out = model(input_ids=pre_ids, attention_mask=pre_mask, position_ids=pre_pos,
                    use_cache=True, logits_to_keep=1)
        cache = out.past_key_values
        del out
        cur_id = torch.tensor([[end_id]], device=device)
        for i in range(max_tokens):
            total = n_pre + 1 + i
            pos = torch.tensor([[total - 1]], device=device)
            out = model(input_ids=cur_id, attention_mask=ans_mask[:, :total], position_ids=pos,
                        past_key_values=cache, use_cache=True, logits_to_keep=1)
            cache = out.past_key_values
            scores = out.logits[0, -1, allowed].float()
            if sample:
                probs = (scores / max(1e-5, temperature)).softmax(-1)
                choice = torch.multinomial(probs, 1, generator=generator)
            else:
                choice = scores.argmax().reshape(1)
            token = int(allowed[choice].item())
            if ttft is None:
                sync()
                ttft = time.perf_counter() - start
            tokens.append(token)
            if token in stop_ids:
                reason = 'stop'
                break
            cur_id = torch.tensor([[token]], device=device)
            del out
    finally:
        model.train(was_training)
    sync()
    elapsed = time.perf_counter() - start
    return tokens, {'seconds': elapsed, 'ttft_seconds': ttft, 'prefill_and_first_token_seconds': ttft,
                    'generated_tokens': len(tokens), 'finish_reason': reason,
                    'tokens_per_second': len(tokens) / elapsed if elapsed else None}, []


@torch.inference_mode()
def replay_predictors(model, prefix, tokens):
    if not tokens:
        return []
    was_training = model.training
    model.eval()
    try:
        base = model.get_base_model() if hasattr(model, 'get_base_model') else model
        ids = torch.tensor([prefix+tokens[:-1]], device=model.device)
        hidden = base.model(input_ids=ids, attention_mask=torch.ones_like(ids), use_cache=False).last_hidden_state
        selected = hidden[0, len(prefix)-1:len(prefix)-1+len(tokens)].detach().float().cpu()
        return list(selected.unbind(0))
    finally:
        model.train(was_training)
