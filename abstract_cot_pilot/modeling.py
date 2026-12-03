"""Build LoRA plus tied trainable token rows, single-pass bottleneck losses and cached autoregressive decoding for Qwen3."""

import time
import torch
from torch import nn
from torch.nn import functional as F
from .protocol import ANSWER, BEGIN, COT, END, layout, code_names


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


def attention_bias(segments, bottleneck, device, dtype):
    groups = torch.tensor(segments, device=device)
    allowed = torch.ones((len(segments), len(segments)), device=device, dtype=torch.bool).tril_()
    if bottleneck:
        blocked = ((groups == END) | (groups == ANSWER))[:, None] & ((groups == COT) | (groups == BEGIN))[None, :]
        allowed &= ~blocked
    mask = torch.zeros((1, 1, len(segments), len(segments)), device=device, dtype=dtype)
    return mask.masked_fill_(~allowed, torch.finfo(dtype).min)


def loss_parts(model, batch, bottleneck, balance_losses=False, abstract_loss_weight=1.0):
    return loss_many(model, [batch], bottleneck, balance_losses=balance_losses, abstract_loss_weight=abstract_loss_weight)


def loss_many(model, batches, bottleneck, balance_losses=False, abstract_loss_weight=1.0):
    device = model.device
    length = max(len(batch[0]) for batch in batches)
    inputs = torch.zeros((len(batches), length), device=device, dtype=torch.long)
    mask = torch.full((len(batches), 1, length, length), torch.finfo(model.dtype).min,
                      device=device, dtype=model.dtype)
    for i, (ids, segments, _) in enumerate(batches):
        n = len(ids)
        inputs[i, :n] = torch.tensor(ids, device=device)
        mask[i, :, :n, :n] = attention_bias(segments, bottleneck, device, model.dtype)[0]
        for j in range(n, length):
            mask[i, 0, j, j] = 0
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    hidden = base.model(input_ids=inputs, attention_mask=mask, use_cache=False).last_hidden_state
    losses, answer_losses, abstract_losses = [], [], []
    answer_count = abstract_count = 0
    for i, (ids, segments, targets) in enumerate(batches):
        selected = torch.tensor(targets[1:], device=device)
        labels = torch.tensor(ids[1:], device=device)
        logits = model.get_output_embeddings()(hidden[i, :len(ids)-1][selected])
        values = F.cross_entropy(logits.float(), labels[selected], reduction='none')
        answer = torch.tensor(segments[1:], device=device)[selected] == ANSWER
        ans_mean = values[answer].mean()
        answer_losses.append(ans_mean)
        if (~answer).any():
            abs_mean = values[~answer].mean()
            abstract_losses.append(abs_mean)
            sample_loss = (ans_mean + abstract_loss_weight * abs_mean) if balance_losses else values.mean()
        else:
            sample_loss = ans_mean if balance_losses else values.mean()
        losses.append(sample_loss)
        answer_count += int(answer.sum())
        abstract_count += int((~answer).sum())
    loss = torch.stack(losses).mean()
    return loss, {'loss': loss.item(), 'answer_loss': torch.stack(answer_losses).mean().item(),
                  'abstract_loss': torch.stack(abstract_losses).mean().item() if abstract_losses else None,
                  'answer_targets': answer_count, 'abstract_targets': abstract_count,
                  'sequence_tokens': sum(len(b[0]) for b in batches), 'microbatch_size': len(batches)}


@torch.inference_mode()
def decode(model, prefix, allowed_ids, max_tokens, stop_ids, sample=False, seed=0, capture=False, min_tokens=0, temperature=1.0):
    if not prefix:
        raise ValueError('Empty generation prefix.')
    was_training = model.training
    model.eval()
    device = model.device
    generator = torch.Generator(device=device).manual_seed(seed)
    allowed = torch.tensor(allowed_ids, device=device)
    stop_mask = torch.tensor([tok in stop_ids for tok in allowed_ids], device=device, dtype=torch.bool)
    tokens, hidden = [], []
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
def decode_batch(model, prefix, allowed_ids, max_tokens, stop_ids, batch_size, sample=True, seeds=None, min_tokens=0, temperature=1.0):
    """Generate `batch_size` independent rollouts sharing a single prefix using batched KV-cache decoding."""
    if not prefix:
        raise ValueError('Empty generation prefix.')
    if batch_size <= 0:
        raise ValueError('batch_size must be positive.')
    was_training = model.training
    model.eval()
    device = model.device
    allowed = torch.tensor(allowed_ids, device=device)
    stop_mask = torch.tensor([tok in stop_ids for tok in allowed_ids], device=device, dtype=torch.bool)
    gens = [torch.Generator(device=device).manual_seed(int(seeds[b]) if seeds else b) for b in range(batch_size)]
    sequences = [[] for _ in range(batch_size)]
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
                if sample:
                    probs = (scores[b] / max(1e-5, temperature)).softmax(-1)
                    choice = torch.multinomial(probs, 1, generator=gens[b])
                else:
                    choice = scores[b].argmax().reshape(1)
                tok = int(allowed[choice].item())
                sequences[b].append(tok)
                if tok in stop_ids:
                    finished[b] = True
                    reasons[b] = 'stop'
                next_tokens.append(tok)
            if all(finished):
                break
            ids = torch.tensor([[t] for t in next_tokens], device=device)
            del out
    finally:
        model.train(was_training)
    return sequences, reasons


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
