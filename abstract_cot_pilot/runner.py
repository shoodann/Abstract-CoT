"""Provide preparation, CUDA smoke checks, resumable LoRA training and four-condition evaluation with durable raw results and timing."""

import argparse
import csv
import importlib.metadata
import json
import math
import os
import platform
import random
import subprocess
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .protocol import (ABSTRACT, CONDITIONS, DIRECT, TEXT, append_jsonl, boxed, choose_splits,
                       code_names, digest, normalize, random_codes, read_jsonl, write_json)

ROOT = Path(__file__).resolve().parents[1]


def stamp():
    return datetime.now(timezone.utc).isoformat()


def environment():
    versions = {}
    for name in ['torch', 'transformers', 'peft', 'accelerate', 'datasets', 'safetensors']:
        try:
            versions[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            versions[name] = None
    return {'python': platform.python_version(), 'platform': platform.platform(), 'packages': versions}


def source_hash():
    return digest({p.name: p.read_text(encoding='utf-8') for p in sorted((ROOT/'abstract_cot_pilot').glob('*.py'))})


@contextmanager
def stage(root, name, sample_seconds=2):
    session = f'{datetime.now(timezone.utc):%Y%m%dT%H%M%S}-{os.getpid()}'
    append_jsonl(root/'events.jsonl', {'time': stamp(), 'event': 'start', 'stage': name, 'session': session})
    stopped = threading.Event()
    def monitor():
        while not stopped.is_set():
            try:
                result = subprocess.run(['nvidia-smi', '--query-gpu=index,uuid,utilization.gpu,memory.used,memory.total,power.draw,temperature.gpu',
                                         '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=5,
                                        creationflags=0x08000000 if os.name == 'nt' else 0)
                append_jsonl(root/'gpu.jsonl', {'time': stamp(), 'stage': name, 'session': session,
                                              'returncode': result.returncode, 'csv': result.stdout.strip(),
                                              'error': result.stderr.strip()})
            except Exception as error:
                append_jsonl(root/'gpu.jsonl', {'time': stamp(), 'stage': name, 'error': str(error)})
                break
            stopped.wait(sample_seconds)
    worker = threading.Thread(target=monitor, daemon=True)
    worker.start()
    start = time.perf_counter()
    status = 'complete'
    try:
        yield
    except BaseException as error:
        status = 'interrupted' if isinstance(error, KeyboardInterrupt) else 'failed'
        append_jsonl(root/'events.jsonl', {'time': stamp(), 'stage': name, 'event': status, 'error': repr(error)})
        raise
    finally:
        stopped.set()
        worker.join(timeout=6)
        append_jsonl(root/'events.jsonl', {'time': stamp(), 'stage': name, 'event': 'end', 'status': status,
                                        'session': session, 'seconds': time.perf_counter()-start})


def check(config, root):
    rows = []
    def record(name, passed, detail):
        rows.append({'check': name, 'passed': bool(passed), 'detail': detail})
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}", flush=True)
    env = environment()
    for name, version in env['packages'].items():
        record(name, version is not None, version or 'Install: python -m pip install -r requirements.txt')
    if env['packages']['torch'] is None:
        write_json(root/'check.json', {'time': stamp(), 'environment': env, 'checks': rows})
        raise RuntimeError('PyTorch is missing. Install the CUDA wheel as described in README, then rerun check.')
    import torch
    record('CUDA', torch.cuda.is_available(), 'Install the CUDA PyTorch wheel; see README setup.')
    if torch.cuda.is_available():
        record('BF16', torch.cuda.is_bf16_supported(), torch.cuda.get_device_name(0))
        try:
            x = torch.randn((32, 32), device='cuda', dtype=torch.bfloat16)
            (x@x).sum().item()
            record('CUDA kernel', True, 'BF16 matrix multiplication completed.')
        except Exception as error:
            record('CUDA kernel', False, repr(error))
    record('config', config['test_samples'] > 0 and config['train_samples'] >= 4*config['policy_iterations'],
           'Full test uses a positive frozen sample count; enough staged training samples required.')
    record('budgets', all(config[k] > 0 for k in ['policy_iterations', 'epochs_per_phase', 'gradient_accumulation',
             'max_abstract_tokens', 'max_answer_tokens', 'max_text_tokens', 'checkpoint_every_updates', 'gpu_sample_seconds'])
           and 0 < config['validation_probes'] <= config['validation_samples'] and config['codebook_size'] == 64,
           'Positive budgets, valid validation probes and a 64-code alphabet are required.')
    if config.get('grpo_enabled'):
        record('grpo config',
               int(config.get('grpo_steps', 0)) > 0 and int(config.get('grpo_group_size', 0)) >= 2
               and int(config.get('grpo_max_abstract_tokens', 0)) > 0 and int(config.get('grpo_max_answer_tokens', 0)) > 0,
               'Positive GRPO steps, budgets and group_size >= 2 required when grpo_enabled is true.')
        if config.get('grpo_judge_enabled'):
            from .judge import load_api_key
            record('grpo judge key & model',
                   bool(load_api_key(config)) and bool(config.get('grpo_judge_model', '').strip()),
                   f"Set {config.get('grpo_judge_api_key_env', 'GROQ_API_KEY')} and non-empty grpo_judge_model.")
    write_json(root/'check.json', {'time': stamp(), 'environment': env, 'checks': rows})
    if not all(r['passed'] for r in rows):
        raise RuntimeError(f'Checks failed. Fix FAIL items before smoke. Details: {root / "check.json"}')


def prepare(config, root):
    from datasets import load_dataset
    from huggingface_hub import HfApi
    from transformers import AutoTokenizer
    from .modeling import make_batch
    if (root/'manifest.json').exists():
        manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
        if manifest['requested_config'] != config:
            raise ValueError('Configuration changed: choose a new output directory.')
        data = {name: json.loads((root/'data'/f'{name}.json').read_text(encoding='utf-8'))
                for name in ['train', 'validation', 'test']}
        if digest(data) != manifest['data_hash']:
            raise ValueError('Frozen dataset files were modified; restore them before resuming.')
        print(f'Using frozen data and revisions: {root / "manifest.json"}', flush=True)
        return manifest
    resolved = dict(config)
    api = HfApi()
    resolved['model_revision'] = api.model_info(config['model'], revision=config['model_revision']).sha
    resolved['dataset_revision'] = api.dataset_info(config['dataset'], revision=config['dataset_revision']).sha
    print('[prepare] Loading tokenizer and pinned MATH data...', flush=True)
    tokenizer = AutoTokenizer.from_pretrained(config['model'], revision=resolved['model_revision'])
    original_size = len(tokenizer)
    tokenizer.add_tokens(code_names(config['codebook_size']) + ['<beginabstract>', '<endabstract>'], special_tokens=False)
    tokenizer.save_pretrained(root/'tokenizer')
    dataset = load_dataset(config['dataset'], 'default', revision=resolved['dataset_revision'])
    eligible, counts = {}, {}
    for split in ['train', 'test']:
        eligible[split] = []
        counts[split] = {'raw': len(dataset[split]), 'eligible': 0, 'rejected_level': 0, 'rejected_gold': 0, 'rejected_length': 0}
        for i, raw in enumerate(dataset[split]):
            if raw['level'] not in config['levels']:
                counts[split]['rejected_level'] += 1
                continue
            gold = boxed(raw['solution'])
            if gold is None:
                counts[split]['rejected_gold'] += 1
                continue
            row = dict(raw, gold=gold, id=f'{split}:{i}', source_split=split)
            try:
                make_batch(tokenizer, row, [original_size]*config['max_abstract_tokens'], resolved, True)
            except ValueError:
                counts[split]['rejected_length'] += 1
                continue
            eligible[split].append(row)
        counts[split]['eligible'] = len(eligible[split])
    data = choose_splits(eligible['train'], eligible['test'], config['train_samples'],
                         config['validation_samples'], config['test_samples'], config['seed'])
    for split, rows in data.items():
        write_json(root/'data'/f'{split}.json', rows)
    manifest = {'created': stamp(), 'requested_config': config, 'resolved_config': resolved,
                'data_hash': digest(data), 'counts': counts, 'original_vocab_size': original_size,
                'tokenizer_size': len(tokenizer), 'environment': environment(),
                'dataset_fingerprints': {k: dataset[k]._fingerprint for k in dataset}}
    write_json(root/'manifest.json', manifest)
    print(f"[prepare] Frozen train/validation/test: {len(data['train'])}/{len(data['validation'])}/{len(data['test'])}. Saved: {root/'data'}", flush=True)
    return manifest


def tokenizer_for(root):
    from transformers import AutoTokenizer
    return AutoTokenizer.from_pretrained(root/'tokenizer', local_files_only=True)


def codes_for(model, tokenizer, row, config, teacher, sample, seed, capture=False, min_tokens=0, temperature=1.0, repetition_penalty=1.0, frequency_penalty=0.0, no_repeat_ngram_size=0):
    from .modeling import decode, prompt_ids
    prefix = prompt_ids(tokenizer, row['problem'], ABSTRACT)
    if teacher:
        prefix += tokenizer.encode(row['solution']+'\n', add_special_tokens=False)
    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    ids = tokenizer.convert_tokens_to_ids(code_names(config['codebook_size']))
    tokens, info, hidden = decode(model, prefix+[begin], ids+[end], config['max_abstract_tokens'], {end},
                                  sample, seed, capture, min_tokens=min_tokens, temperature=temperature,
                                  repetition_penalty=repetition_penalty, frequency_penalty=frequency_penalty,
                                  no_repeat_ngram_size=no_repeat_ngram_size)
    if tokens and tokens[-1] == end:
        tokens.pop()
    info['code_tokens'] = len(tokens)
    info['unique_codes'] = len(set(tokens))
    info['empty_abstract'] = not tokens
    info['forced_closure'] = info['finish_reason'] == 'length'
    info['code_prefill_tokens'] = len(prefix)+1
    return tokens, info, hidden[:len(tokens)]


def smoke(config, root):
    import torch
    from .modeling import load_model, loss_parts, make_batch, save_adapter, sync
    manifest = prepare(config, root)
    cfg = manifest['resolved_config']
    cfg = dict(cfg, max_abstract_tokens=8)
    tokenizer = tokenizer_for(root)
    model, embedding = load_model(cfg, tokenizer)
    row = json.loads((root/'data/train.json').read_text(encoding='utf-8'))[0]
    report = []
    def record(name, ok, detail):
        report.append({'name': name, 'passed': bool(ok), 'detail': detail})
        print(f"{'PASS' if ok else 'FAIL'} {name}: {detail}", flush=True)
    ids = embedding.ids.tolist()
    record('66 unique single tokens', len(set(ids)) == cfg['codebook_size']+2 and all(
        len(tokenizer.encode(t, add_special_tokens=False)) == 1 for t in code_names(cfg['codebook_size'])+['<beginabstract>','<endabstract>']), ids)
    base_before = embedding.base.weight.detach()[ids].clone()
    rows_before = embedding.rows.detach().clone()
    model.train()
    optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-4)
    cb_ids = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']) + ['<endabstract>']) if cfg.get('constrained_abstract_loss') else None
    for bottleneck in [True, False]:
        batch = make_batch(tokenizer, row, ids[:4], cfg, bottleneck)
        optimizer.zero_grad(set_to_none=True)
        loss, stats = loss_parts(model, batch, bottleneck,
                                 balance_losses=bool(cfg.get('balance_losses', False)),
                                 abstract_loss_weight=float(cfg.get('abstract_loss_weight', 1.0)),
                                 codebook_ids=cb_ids,
                                 codebook_balance_weight=float(cfg.get('codebook_balance_weight', 0.0)),
                                 codebook_label_smoothing=float(cfg.get('codebook_label_smoothing', 0.0)))
        loss.backward()
        record(f'{"bottleneck" if bottleneck else "distill"} gradients',
               torch.isfinite(loss) and embedding.rows.grad is not None and embedding.rows.grad.abs().sum() > 0,
               stats)
        optimizer.step()
    record('new rows update', not torch.equal(rows_before, embedding.rows), 'Trainable token rows changed.')
    record('base rows frozen', torch.equal(base_before, embedding.base.weight[ids]), 'Base tied matrix remained frozen.')
    codes, info, _ = codes_for(model, tokenizer, row, cfg, False, False, cfg['seed'])
    record('constrained decoding', all(t in ids[:-2] for t in codes), info)
    from .modeling import decode, prompt_ids
    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    answer_ids, answer_info, _ = decode(model, prompt_ids(tokenizer, row['problem'], ABSTRACT)+[begin]+codes+[end],
                                       list(range(manifest['original_vocab_size'])), 4, {tokenizer.eos_token_id})
    record('answer after abstract prefix', bool(answer_ids) and all(t < manifest['original_vocab_size'] for t in answer_ids),
           {'text': tokenizer.decode(answer_ids), 'metrics': answer_info})
    # Direct implementation-level checks on a tiny sequence, including shifted answer boundary.
    from .validation import check_actual_mask
    report += check_actual_mask(model)
    path = root/'smoke-checkpoint'
    path = checkpoint(model, embedding, tokenizer, optimizer,
                      {'updates': 2, 'phase': 0, 'cursor': 0, 'complete': False}, path)
    reference = embedding.rows.detach().cpu().clone()
    del optimizer, model, embedding, loss
    torch.cuda.empty_cache()
    restored, restored_embedding = load_model(cfg, tokenizer, adapter=path)
    record('checkpoint round-trip', torch.equal(reference, restored_embedding.rows.detach().cpu()), 'Adapter + 66 token rows + tokenizer reloaded.')
    from .tuning import profile_batches
    profile_batches(restored, tokenizer, row, manifest['resolved_config'], root)
    if cfg.get('grpo_enabled'):
        from .grpo import smoke_grpo_step
        grpo_smoke = smoke_grpo_step(restored, restored_embedding, tokenizer, row, cfg)
        record('grpo smoke step', grpo_smoke['passed'], grpo_smoke)
        if cfg.get('grpo_judge_enabled'):
            from .judge import smoke_check_groq_judge
            judge_smoke = smoke_check_groq_judge(cfg)
            record('grpo groq judge api', judge_smoke['passed'], judge_smoke)
    if float(cfg.get('cot_anchor_weight', 0.0)) > 0:
        from .modeling import make_cot_batch
        cot_batch = make_cot_batch(tokenizer, row, manifest['resolved_config'])
        if cot_batch is not None:
            cot_loss, cot_detail = loss_parts(restored, cot_batch, False)
            record('cot anchor loss', bool(torch.isfinite(cot_loss)), cot_detail)
    if any(float(cfg.get(k, 0.0)) > 0 for k in ('counterfactual_margin_weight', 'cf_state_repulsion_weight', 'answer_logit_cf_weight', 'bad_code_unlikelihood_weight', 'prefix_info_gain_weight', 'teacher_logit_kl_weight', 'teacher_hidden_align_weight')):
        from .modeling import blocked_prompt_indices, compute_v4_aux_loss
        aux_batch = make_batch(tokenizer, row, ids[:4], manifest['resolved_config'], True)
        b_cols = blocked_prompt_indices(tokenizer, row['problem'], manifest['resolved_config'])
        b_loss, b_st = loss_parts(restored, aux_batch, True,
                                  balance_losses=bool(cfg.get('balance_losses', False)),
                                  abstract_loss_weight=float(cfg.get('abstract_loss_weight', 1.0)),
                                  codebook_ids=cb_ids, return_aux=True, blocked_cols=b_cols)
        v4_aux, v4_detail = compute_v4_aux_loss(
            restored, tokenizer, row, ids[:4], ids[4:8], b_st['_aux'][0], manifest['resolved_config'],
            cfg['seed'], codebook_ids=cb_ids[:-1] if cb_ids else None, normal_vocab_size=manifest['original_vocab_size'],
            bottleneck=True, blocked_cols=b_cols,
        )
        (b_loss + v4_aux).backward()
        restored.zero_grad(set_to_none=True)
        record('v4 counterfactual & teacher losses', bool(torch.isfinite(v4_aux)), v4_detail)
    result = {'time': stamp(), 'checks': report, 'passed': all(r['passed'] for r in report),
              'source_hash': source_hash(), 'config_hash': digest(config), 'environment': environment(),
              'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
              'warning': 'Smoke used two disposable optimizer steps and an eight-code generation limit; not scientific results.'}
    write_json(root/'smoke.json', result)
    if not result['passed']:
        raise RuntimeError(f'Smoke failed: {root / "smoke.json"}')
    print(f'PASS smoke complete. Saved: {root / "smoke.json"}. Next: python run.py train', flush=True)


def assert_smoke(config, root):
    path = root/'smoke.json'
    if not path.exists():
        raise RuntimeError('Run python run.py smoke first.')
    receipt = json.loads(path.read_text(encoding='utf-8'))
    if not receipt['passed'] or receipt['source_hash'] != source_hash() or receipt['config_hash'] != digest(config) or receipt['environment'] != environment():
        raise RuntimeError('Smoke receipt does not match current code/config/environment. Rerun smoke.')


def checkpoint(model, embedding, tokenizer, optimizer, state, root):
    import torch
    from .modeling import save_adapter
    path = root/'checkpoints'/f"update-{state['updates']:07d}-phase-{state['phase']:02d}"
    if path.exists():
        path = path.with_name(path.name+f'-{time.time_ns()}')
    temporary = path.with_name(path.name+'.tmp')
    save_adapter(model, embedding, tokenizer, temporary)
    torch.save({'optimizer': optimizer.state_dict(), 'torch_rng': torch.get_rng_state(),
                'cuda_rng': torch.cuda.get_rng_state_all(), 'python_rng': random.getstate()}, temporary/'training.pt')
    write_json(temporary/'state.json', state)
    temporary.rename(path)
    write_json(root/'latest.json', {'path': path.relative_to(root).as_posix(), 'state': state})
    print(f"[checkpoint] Saved: {path}", flush=True)
    return path


def validate(model, tokenizer, config, root, phase):
    import torch
    from .modeling import blocked_prompt_indices, decode, decode_masked_answer, loss_parts, make_batch, prompt_ids
    from .verifier import verify_math_answer
    rows = json.loads((root/'data/validation.json').read_text(encoding='utf-8'))[:config['validation_probes']]
    was_training = model.training
    model.eval()
    can_decode = bool(config.get('validation_generate_answer', True) and hasattr(tokenizer, 'decode'))
    if can_decode:
        begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
        special_set = set(tokenizer.convert_tokens_to_ids(code_names(config['codebook_size']) + ['<beginabstract>', '<endabstract>']))
        normal_ids = [i for i in range(len(tokenizer)) if i not in special_set]
    rep_pen = float(config.get('abstract_repetition_penalty', 1.0))
    freq_pen = float(config.get('abstract_frequency_penalty', 0.0))
    try:
        for index, row in enumerate(rows):
            start = time.perf_counter()
            with torch.inference_mode():
                codes, info, _ = codes_for(model, tokenizer, row, config, False, False, config['seed'],
                                           repetition_penalty=rep_pen, frequency_penalty=freq_pen)
                p_ids = prompt_ids(tokenizer, row['problem'], ABSTRACT)
                b_cols = blocked_prompt_indices(tokenizer, row['problem'], config, p_ids)
                _, stats = loss_parts(model, make_batch(tokenizer, row, codes, config, False), False, blocked_cols=b_cols)
                extra = {'code_tokens': info['code_tokens'], 'empty_abstract': info['empty_abstract']}
                if can_decode:
                    if b_cols:
                        ans_tokens, ans_info, _ = decode_masked_answer(
                            model, p_ids + [begin] + codes, end, b_cols, normal_ids,
                            min(256, int(config['max_answer_tokens'])), {tokenizer.eos_token_id},
                        )
                    else:
                        prefix = p_ids + [begin] + codes + [end]
                        ans_tokens, ans_info, _ = decode(model, prefix, normal_ids, min(256, int(config['max_answer_tokens'])),
                                                         {tokenizer.eos_token_id})
                    ans_text = tokenizer.decode(ans_tokens, skip_special_tokens=True)
                    ok, ext, reason = verify_math_answer(ans_text, row['gold'])
                    extra.update({'auto_verified': ok, 'auto_extracted': ext, 'auto_verify_reason': reason,
                                  'answer_tokens': len(ans_tokens), 'answer_finish_reason': ans_info['finish_reason']})
            append_jsonl(root/'validation.jsonl', {'time': stamp(), 'phase': phase, 'id': row['id'],
                                                 'seconds': time.perf_counter()-start, 'code_metrics': info,
                                                 **stats, **extra, 'selection': 'fixed first validation probes; no test access'})
            status_suffix = f" | abs={info['code_tokens']} ok={extra.get('auto_verified')}" if can_decode else ''
            print(f'[validation phase {phase+1}] {index+1}/{len(rows)} | answer loss={stats["answer_loss"]:.4f}{status_suffix}', flush=True)
    finally:
        model.train(was_training)


def train(config, root, microbatch=None):
    import torch
    from .modeling import load_model, loss_parts, make_batch, sync
    assert_smoke(config, root)
    manifest = prepare(config, root)
    cfg = manifest['resolved_config']
    tokenizer = tokenizer_for(root)
    rows = json.loads((root/'data/train.json').read_text(encoding='utf-8'))
    initial = {'phase': 0, 'cursor': 0, 'updates': 0, 'complete': False,
               'config_hash': digest(config), 'source_hash': source_hash()}
    path = None
    if (root/'latest.json').exists():
        latest = json.loads((root/'latest.json').read_text(encoding='utf-8'))
        path, initial = root/latest['path'], latest['state']
        if initial['source_hash'] != source_hash() or initial['config_hash'] != digest(config):
            raise RuntimeError('Checkpoint code/config mismatch; choose a new output directory.')
        if initial['complete']:
            print('Training already complete. Next: python run.py full', flush=True)
            return
    profile = json.loads((root/'batch-profile.json').read_text(encoding='utf-8'))
    microbatch = microbatch or initial.get('microbatch_size') or profile['recommended']['microbatch_size']
    safe_sizes = [r['microbatch_size'] for r in profile['profiles'] if r['passed'] and r['peak_reserved_bytes'] < .85*r['total_bytes']]
    if microbatch not in safe_sizes or cfg['gradient_accumulation'] % microbatch:
        raise ValueError(f"Select a smoke-tested microbatch dividing effective batch {cfg['gradient_accumulation']}.")
    if path and initial.get('microbatch_size') != microbatch:
        raise ValueError('Do not change microbatch while resuming training.')
    initial['microbatch_size'] = microbatch
    model, embedding = load_model(cfg, tokenizer, adapter=path)
    token_parameter = embedding.rows
    lora = [p for p in model.parameters() if p.requires_grad and p is not token_parameter]
    optimizer = torch.optim.AdamW([{'params': lora, 'lr': cfg['lora_lr']},
                                  {'params': [token_parameter], 'lr': cfg['token_lr']}], weight_decay=0)
    resuming_grpo = initial.get('stage') == 'grpo'
    if path and not resuming_grpo:
        saved = torch.load(path/'training.pt', map_location='cpu', weights_only=True)
        optimizer.load_state_dict(saved['optimizer'])
        torch.set_rng_state(saved['torch_rng'])
        torch.cuda.set_rng_state_all(saved['cuda_rng'])
        random.setstate(saved['python_rng'])
    counts = {'total': sum(p.numel() for p in model.parameters()),
              'trainable': sum(p.numel() for p in model.parameters() if p.requires_grad),
              'token_rows': token_parameter.numel(), 'lora': sum(p.numel() for p in lora)}
    write_json(root/'parameters.json', counts)
    print(f"[train] Parameters: {counts}. Staged disjoint training subsets; no test-driven filtering.", flush=True)
    state = initial
    phases = 2*cfg['policy_iterations']
    cb_ids = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']) + ['<endabstract>']) if cfg.get('constrained_abstract_loss') else None
    rep_pen = float(cfg.get('abstract_repetition_penalty', 1.0))
    freq_pen = float(cfg.get('abstract_frequency_penalty', 0.0))
    ngram_sz = int(cfg.get('abstract_no_repeat_ngram_size', 0))
    cot_w = float(cfg.get('cot_anchor_weight', 0.0))
    v4_aux_on = any(float(cfg.get(k, 0.0)) > 0 for k in ('counterfactual_margin_weight', 'cf_state_repulsion_weight', 'answer_logit_cf_weight', 'bad_code_unlikelihood_weight', 'prefix_info_gain_weight', 'teacher_logit_kl_weight', 'teacher_hidden_align_weight')) or str(cfg.get('answer_prompt_mask_mode', 'none')).lower() != 'none'
    code_only_ids = cb_ids[:-1] if cb_ids else tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']))
    normal_vocab_size = int(manifest.get('original_vocab_size', len(tokenizer) - cfg['codebook_size'] - 2))
    for phase in range(state['phase'], phases):
        bottleneck = phase % 2 == 0
        bucket = rows[phase*len(rows)//phases:(phase+1)*len(rows)//phases]
        trace_path = root/'traces'/f'phase-{phase:02d}.json'
        if trace_path.exists():
            trajectories = json.loads(trace_path.read_text(encoding='utf-8'))
        else:
            trajectories = []
            rng = random.Random(cfg['seed']+phase)
            for i, row in enumerate(bucket):
                start = time.perf_counter()
                if phase == 0:
                    ids = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']))
                    codes = random_codes(row['solution'], lambda s: tokenizer.encode(s, add_special_tokens=False), ids,
                                         cfg['max_abstract_tokens'], rng,
                                         minimum=int(cfg.get('min_warmup_abstract_tokens', 1)),
                                         scale=int(cfg.get('random_code_divisor', 1)))
                    info = {'initialization': 'uniform_random_per_verbal_step'}
                else:
                    codes, info, _ = codes_for(model, tokenizer, row, cfg, bottleneck, True, cfg['seed']+phase*10000+i,
                                               min_tokens=int(cfg.get('min_warmup_abstract_tokens', 0)),
                                               repetition_penalty=rep_pen, frequency_penalty=freq_pen,
                                               no_repeat_ngram_size=ngram_sz)
                trajectories.append({'id': row['id'], 'codes': codes, 'info': info})
                append_jsonl(root/'trace-timing.jsonl', {'time': stamp(), 'phase': phase, 'id': row['id'],
                                                      'seconds': time.perf_counter()-start, **info})
                if (i+1) % 10 == 0 or i == 0:
                    print(f'[trace phase {phase+1}/{phases}] {i+1}/{len(bucket)}', flush=True)
            write_json(trace_path, trajectories)
        if [r['id'] for r in trajectories] != [r['id'] for r in bucket]:
            raise RuntimeError('Trace/sample identity mismatch.')
        work = [(row, trace) for _ in range(cfg['epochs_per_phase']) for row, trace in zip(bucket, trajectories)]
        cursor = state['cursor'] if phase == state['phase'] else 0
        model.train()
        while cursor < len(work):
            chunk = work[cursor:cursor+cfg['gradient_accumulation']]
            optimizer.zero_grad(set_to_none=True)
            sync()
            start = time.perf_counter()
            stats = []
            from .modeling import blocked_prompt_indices, compute_v4_aux_loss, loss_many, make_cot_batch
            if v4_aux_on:
                for ci, (row_c, trace_c) in enumerate(chunk):
                    batch_c = make_batch(tokenizer, row_c, trace_c['codes'], cfg, bottleneck)
                    b_cols = blocked_prompt_indices(tokenizer, row_c['problem'], cfg)
                    donor_c = chunk[(ci + 1) % len(chunk)][1]['codes'] if len(chunk) > 1 else None
                    loss, detail = loss_many(model, [batch_c], bottleneck,
                                             balance_losses=bool(cfg.get('balance_losses', False)),
                                             abstract_loss_weight=float(cfg.get('abstract_loss_weight', 1.0)),
                                             codebook_ids=cb_ids,
                                             codebook_balance_weight=float(cfg.get('codebook_balance_weight', 0.0)),
                                             codebook_label_smoothing=float(cfg.get('codebook_label_smoothing', 0.0)),
                                             return_aux=True, blocked_cols_list=[b_cols] if b_cols else None)
                    aux_items = detail.pop('_aux')
                    v4_aux, v4_detail = compute_v4_aux_loss(
                        model, tokenizer, row_c, trace_c['codes'], donor_c, aux_items[0], cfg,
                        cfg['seed'] + state['updates'] * 32 + ci,
                        codebook_ids=code_only_ids, normal_vocab_size=normal_vocab_size,
                        bottleneck=bottleneck, blocked_cols=b_cols,
                    )
                    total_c = loss + v4_aux
                    if not torch.isfinite(total_c):
                        raise FloatingPointError('Non-finite loss; stopped without marking training complete.')
                    (total_c / len(chunk)).backward()
                    detail.update(v4_detail)
                    stats.append(detail)
            else:
                packed = [make_batch(tokenizer, row, trace['codes'], cfg, bottleneck) for row, trace in chunk]
                packed.sort(key=lambda batch: len(batch[0]))
                for offset in range(0, len(packed), microbatch):
                    inputs = packed[offset:offset+microbatch]
                    loss, detail = loss_many(model, inputs, bottleneck,
                                             balance_losses=bool(cfg.get('balance_losses', False)),
                                             abstract_loss_weight=float(cfg.get('abstract_loss_weight', 1.0)),
                                             codebook_ids=cb_ids,
                                             codebook_balance_weight=float(cfg.get('codebook_balance_weight', 0.0)),
                                             codebook_label_smoothing=float(cfg.get('codebook_label_smoothing', 0.0)))
                    if not torch.isfinite(loss):
                        raise FloatingPointError('Non-finite loss; stopped without marking training complete.')
                    (loss*len(inputs)/len(chunk)).backward()
                    stats.append(detail)
            if cot_w > 0:
                from .modeling import cot_self_kl_loss
                use_self_kl = str(cfg.get('cot_anchor_mode', 'ce')).lower() == 'self_kl'
                max_cot_tok = int(cfg.get('cot_anchor_max_tokens', 128 if use_self_kl else 0))
                cot_batches = [b for row, _ in chunk if (b := make_cot_batch(tokenizer, row, cfg, include_eos=not use_self_kl, max_cot_tokens=max_cot_tok)) is not None]
                for offset in range(0, len(cot_batches), microbatch):
                    c_in = cot_batches[offset:offset+microbatch]
                    if use_self_kl:
                        c_loss, c_detail = cot_self_kl_loss(model, c_in, normal_vocab_size=normal_vocab_size)
                        val = c_detail['cot_self_kl']
                    else:
                        c_loss, c_detail = loss_many(model, c_in, False)
                        val = float(c_detail['answer_loss'])
                    if not torch.isfinite(c_loss):
                        raise FloatingPointError('Non-finite CoT anchor loss; stopped without marking training complete.')
                    (cot_w * c_loss * len(c_in) / len(cot_batches)).backward()
                    stats.append({'loss': val, 'cot_anchor_loss': val})
            norm = torch.nn.utils.clip_grad_norm_([p for p in model.parameters() if p.requires_grad], cfg['max_grad_norm'])
            if not torch.isfinite(norm):
                raise FloatingPointError('Non-finite gradient; optimizer step was not applied.')
            optimizer.step()
            sync()
            cursor += len(chunk)
            state = dict(state, phase=phase, cursor=cursor, updates=state['updates']+1)
            elapsed = time.perf_counter()-start
            append_jsonl(root/'training.jsonl', {'time': stamp(), **state, 'phase_name': 'bottleneck' if bottleneck else 'distill',
                                               'seconds': elapsed, 'gradient_norm': float(norm), 'samples': len(chunk),
                                               'losses': stats, 'allocated_bytes': torch.cuda.memory_allocated(),
                                               'reserved_bytes': torch.cuda.memory_reserved(),
                                               'peak_allocated_bytes': torch.cuda.max_memory_allocated()})
            print(f"[train phase {phase+1}/{phases}] {cursor}/{len(work)} | loss={sum(s['loss'] for s in stats)/len(stats):.4f} | update={elapsed:.1f}s | phase ETA~{elapsed*math.ceil((len(work)-cursor)/len(chunk))/60:.1f}min", flush=True)
            if state['updates'] % cfg['checkpoint_every_updates'] == 0:
                checkpoint(model, embedding, tokenizer, optimizer, state, root)
        validate(model, tokenizer, cfg, root, phase)
        state = dict(state, stage='warmup', phase=phase+1, cursor=0,
                     complete=(phase+1 == phases) and not cfg.get('grpo_enabled', False))
        checkpoint(model, embedding, tokenizer, optimizer, state, root)
    if cfg.get('grpo_enabled', False) and not state.get('complete', False):
        del optimizer
        if torch.cuda.is_available():
            torch.cuda.empty_cache()
        from .grpo import run_grpo
        state = run_grpo(model, embedding, tokenizer, rows, cfg, root, state, checkpoint, validate,
                         resume_optimizer=resuming_grpo)
    print(f'[train] Complete. Saved: {root / "latest.json"}. Next: python run.py full', flush=True)


def evaluate(config, root, smoke_mode=False, interventions=False):
    import torch
    from .modeling import blocked_prompt_indices, decode, decode_masked_answer, load_model, prompt_ids
    assert_smoke(config, root)
    manifest = prepare(config, root)
    cfg = manifest['resolved_config']
    tokenizer = tokenizer_for(root)
    latest = json.loads((root/'latest.json').read_text(encoding='utf-8'))
    if latest['state']['source_hash'] != source_hash() or latest['state']['config_hash'] != digest(config):
        raise RuntimeError('Checkpoint code/config mismatch; full evaluation was not started.')
    if not latest['state']['complete']:
        raise RuntimeError('Training is incomplete; full evaluation was not started.')
    adapter = root/latest['path']
    binding = {'config_hash': digest(config), 'source_hash': source_hash(), 'data_hash': manifest['data_hash'],
               'checkpoint': latest['path'], 'checkpoint_state': latest['state'], 'environment': environment()}
    receipt = root/'evaluation-binding.json'
    if receipt.exists() and json.loads(receipt.read_text(encoding='utf-8')) != binding:
        raise RuntimeError('Evaluation configuration/checkpoint changed; do not mix results.')
    write_json(receipt, binding)
    test = json.loads((root/'data/test.json').read_text(encoding='utf-8'))
    output = root/('interventions.jsonl' if interventions else 'answers.jsonl')
    completed = {(r['condition'], r['id']) for r in read_jsonl(output)}
    conditions = ('shuffled', 'random', 'other_question', 'repeated') if interventions else CONDITIONS
    from .reference_cache import reference_key, load_reference, save_reference
    reference_environment = dict(environment(), cuda=torch.version.cuda,
        gpu=torch.cuda.get_device_name(0) if torch.cuda.is_available() else None)
    trained = None
    model = None
    original_limit = manifest['original_vocab_size']
    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
    normal_ids = list(range(original_limit))
    abstract_rows = {(r['id']): r for r in read_jsonl(root/'answers.jsonl') if r['condition'] == 'trained_abstract'}
    for condition in conditions:
        if all((condition, row['id']) in completed for row in test):
            continue
        cache_key = reference_key(manifest, test, condition, reference_environment) if condition.startswith('original') and cfg.get('reuse_hf_references', False) else None
        cache_dir = ROOT / 'experiments' / 'hf-reference-cache'
        cached = load_reference(cache_dir, cache_key, test, condition) if cache_key else None
        if cached is not None:
            for record in cached:
                if (condition, record['id']) not in completed:
                    cached_record = dict(record, reference_cache_hit=True, timing_origin='cached_reference_run')
                    if 'diagnostic' in cached_record:
                        cached_record['cached_diagnostic_path'] = cached_record.pop('diagnostic')
                    append_jsonl(output, cached_record)
            print(f'[reference cache] Reused {condition}: {len(cached)} answers; stored timings are from the original reference run.', flush=True)
            continue
        needs_adapter = not condition.startswith('original')
        if model is None or needs_adapter != trained:
            if model is not None:
                del model, embedding
                torch.cuda.empty_cache()
            start = time.perf_counter()
            model, embedding = load_model(cfg, tokenizer, adapter=adapter if needs_adapter else None)
            if not needs_adapter:
                model.disable_adapter_layers()
            trained = needs_adapter
            append_jsonl(root/'events.jsonl', {'event': 'model_load', 'condition': condition, 'seconds': time.perf_counter()-start})
            # One unscored warm-up per loaded model; measured trial starts afterwards.
            warm_prefix = prompt_ids(tokenizer, 'What is 2 + 2?', DIRECT)
            decode(model, warm_prefix, normal_ids, 2, {tokenizer.eos_token_id})
        for index, row in enumerate(test):
            if (condition, row['id']) in completed:
                continue
            print(f'[full {condition}] {index+1}/{len(test)} | {row["id"]}', flush=True)
            torch.cuda.reset_peak_memory_stats()
            from .modeling import sync
            sync()
            start = time.perf_counter()
            codes, code_info, code_hidden = [], {}, []
            is_abstract = condition == 'trained_abstract' or interventions
            if is_abstract:
                if interventions:
                    if len(abstract_rows) != len(test):
                        raise RuntimeError('Complete the four-condition full test before interventions.')
                    codes = list(abstract_rows[row['id']]['abstract_ids'])
                    rng = random.Random(cfg['seed']+index)
                    vocab = tokenizer.convert_tokens_to_ids(code_names(cfg['codebook_size']))
                    if condition == 'shuffled':
                        rng.shuffle(codes)
                    elif condition == 'random':
                        codes = [rng.choice(vocab) for _ in codes]
                    elif condition == 'repeated':
                        codes = [vocab[0]]*len(codes)
                    else:
                        donors = [test[(index+offset) % len(test)]['id'] for offset in range(1, len(test))]
                        donor = next((key for key in donors if abstract_rows[key]['abstract_ids']), None)
                        if donor is not None:
                            other = abstract_rows[donor]['abstract_ids']
                            codes = (other*math.ceil(len(codes)/len(other)))[:len(codes)]
                            code_info['donor_id'] = donor
                        else:
                            code_info['intervention_note'] = 'No nonempty donor; original retained, no effective intervention.'
                    if not codes:
                        code_info['intervention_note'] = 'Empty abstract sequence; no effective intervention.'
                else:
                    codes, code_info, code_hidden = codes_for(model, tokenizer, row, cfg, False, False, cfg['seed'],
                                                              capture=False,
                                                              repetition_penalty=float(cfg.get('abstract_repetition_penalty', 1.0)),
                                                              frequency_penalty=float(cfg.get('abstract_frequency_penalty', 0.0)),
                                                              no_repeat_ngram_size=int(cfg.get('abstract_no_repeat_ngram_size', 0)))
                prefix = prompt_ids(tokenizer, row['problem'], ABSTRACT)+[begin]+codes+[end]
            else:
                prefix = prompt_ids(tokenizer, row['problem'], TEXT if condition in ('original_text', 'trained_text') else DIRECT)
            budget = cfg['max_text_tokens'] if condition in ('original_text', 'trained_text') else cfg['max_answer_tokens']
            b_cols = blocked_prompt_indices(tokenizer, row['problem'], cfg) if is_abstract else []
            if is_abstract and b_cols:
                from .modeling import decode_masked_answer
                tokens, answer_info, hidden = decode_masked_answer(
                    model, prompt_ids(tokenizer, row['problem'], ABSTRACT) + [begin] + codes,
                    end, b_cols, normal_ids, budget, {tokenizer.eos_token_id})
            else:
                tokens, answer_info, hidden = decode(model, prefix, normal_ids, budget, {tokenizer.eos_token_id},
                                                     capture=False)
            elapsed = time.perf_counter()-start
            answer = tokenizer.decode(tokens, skip_special_tokens=True)
            extracted = boxed(answer)
            score_hint = normalize(extracted if extracted is not None else answer) == normalize(row['gold'])
            record = {'time': stamp(), 'condition': condition, 'id': row['id'], 'problem': row['problem'],
                      'gold': row['gold'], 'reference_solution': row['solution'], 'abstract_ids': codes,
                      'abstract_text': tokenizer.decode(codes), 'answer_ids': tokens, 'answer': answer,
                      'extracted_box': extracted, 'exact_match_hint': score_hint,
                      'correct_manual': None, 'review_note': '', 'code_metrics': code_info,
                      'answer_metrics': answer_info, 'end_to_end_seconds': elapsed,
                      'question_to_first_answer_seconds': elapsed-answer_info['seconds']+answer_info['ttft_seconds'],
                      'answer_prefill_tokens': len(prefix), 'normal_generated_tokens': len(tokens),
                      'intervention_changed': (codes != abstract_rows[row['id']]['abstract_ids']) if interventions else None,
                      'abstract_code_tokens': len(codes), 'total_generated_tokens': code_info.get('generated_tokens',0)+len(tokens),
                      'allocated_bytes': torch.cuda.memory_allocated(), 'reserved_bytes': torch.cuda.memory_reserved(),
                      'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
                      'peak_reserved_bytes': torch.cuda.max_memory_reserved(),
                      'recomputed_answer_prefix': is_abstract,
                      'diagnostic_capture': index < cfg['diagnostic_samples'],
                      'closure_accounting': 'forced closing token is inserted, not an additional model forward',
                      'generation': 'greedy; native Qwen thinking disabled; plain CoT prompt for original_text'}
            if index < cfg['diagnostic_samples']:
                from .modeling import replay_predictors
                diagnostic_start = time.perf_counter()
                hidden = replay_predictors(model, prefix, tokens)
                if is_abstract:
                    code_prefix = prompt_ids(tokenizer, row['problem'], ABSTRACT)+[begin]
                    code_hidden = replay_predictors(model, code_prefix, codes)
                record['diagnostic_seconds'] = time.perf_counter()-diagnostic_start
                record['diagnostic_method'] = 'post-timing causal replay; not masked-answer states or cached online states'
                diagnostic = root/'diagnostics'/f'{condition}-{index:03d}.pt'
                diagnostic.parent.mkdir(exist_ok=True)
                torch.save({'answer_last_layer_states_fp32': torch.stack(hidden) if hidden else None, 'answer_ids': tokens,
                            'abstract_last_layer_states_fp32': torch.stack(code_hidden) if code_hidden else None,
                            'abstract_ids': codes, 'id': row['id'],
                            'meaning': 'pre-LM-head predictor states, not embeddings of the selected token'}, diagnostic)
                record['diagnostic'] = str(diagnostic.relative_to(root))
            append_jsonl(output, record)
            print(f"[saved] {condition} | {elapsed:.1f}s | abstract={len(codes)} answer={len(tokens)} | {output}", flush=True)
        if cache_key:
            save_reference(cache_dir, cache_key, [dict(r, reference_source_root=str(root.resolve())) for r in read_jsonl(output) if r['condition'] == condition], test, condition)
    if cfg.get('export_after_hf_evaluation', True):
        export(root)
    final = read_jsonl(output)
    expected = {(condition, row['id']) for condition in conditions for row in test}
    actual = {(r['condition'], r['id']) for r in final}
    write_json(root/('interventions-complete.json' if interventions else 'full-complete.json'),
               {'time': stamp(), 'complete': actual == expected and len(final) == len(expected),
                'expected': len(expected), 'recorded': len(final), 'missing': sorted(expected-actual)})


def export(root):
    from .verifier import verify_math_answer
    records = read_jsonl(root/'answers.jsonl')
    fields = ['condition','id','problem','gold','answer','abstract_text','exact_match_hint',
              'auto_verified','auto_extracted','auto_verify_reason','correct_manual','review_note',
              'end_to_end_seconds','question_to_first_answer_seconds','abstract_code_tokens','normal_generated_tokens',
              'total_generated_tokens','peak_allocated_bytes']
    path = root/'manual-review.csv'
    old = {}
    if path.exists():
        with path.open(encoding='utf-8-sig', newline='') as stream:
            old = {(r['condition'],r['id']):r for r in csv.DictReader(stream)}
    verified_rows = []
    with path.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for row in records:
            row = dict(row)
            ok, ext, reason = verify_math_answer(row['answer'], row['gold']) if row.get('gold') else (None, '', '')
            row.update({'auto_verified': ok, 'auto_extracted': ext, 'auto_verify_reason': reason})
            verified_rows.append(row)
            existing = old.get((row['condition'],row['id']), {})
            for key in ['correct_manual','review_note']:
                if existing.get(key):
                    row[key] = existing[key]
            writer.writerow(row)
    summaries = []
    for condition in CONDITIONS:
        rows = [r for r in verified_rows if r['condition'] == condition]
        if rows:
            with_gold = [r for r in rows if r['auto_verified'] is not None]
            auto_correct = sum(1 for r in with_gold if r['auto_verified'])
            summaries.append({'condition': condition, 'n': len(rows), 'accuracy': None,
                              'auto_accuracy': auto_correct/len(with_gold) if with_gold else None,
                              'auto_correct': auto_correct if with_gold else None,
                              'accuracy_note': 'Pending manual review; auto_accuracy uses symbolic verifier, not final manual adjudication.',
                              'mean_seconds': sum(r['end_to_end_seconds'] for r in rows)/len(rows),
                              'mean_total_generated_tokens': sum(r['total_generated_tokens'] for r in rows)/len(rows),
                              'length_capped_answers': sum(r['answer_metrics']['finish_reason']=='length' for r in rows)})
    write_json(root/'summary.json', summaries)
    print(f'[export] Saved: {path} and {root / "summary.json"}. Raw answers remain immutable JSONL.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['check','prepare','smoke','train','full','interventions','export'])
    parser.add_argument('--microbatch-size', type=int, choices=[1, 2, 4], help='Training only; must pass smoke batch profile.')
    parser.add_argument('--config', default=str(ROOT/'config.json'))
    args = parser.parse_args()
    if args.microbatch_size is not None and args.stage != 'train':
        parser.error('--microbatch-size applies only to train.')
    config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    root = Path(config['output'])
    if not root.is_absolute():
        root = ROOT/root
    root.mkdir(parents=True, exist_ok=True)
    print(f'[{args.stage}] Results: {root.resolve()}', flush=True)
    if args.stage == 'export':
        export(root)
        return
    with stage(root, args.stage, config['gpu_sample_seconds']):
        if args.stage == 'check':
            check(config, root)
        elif args.stage == 'prepare':
            prepare(config, root)
        elif args.stage == 'smoke':
            check(config, root)
            smoke(config, root)
        elif args.stage == 'train':
            train(config, root, args.microbatch_size)
        else:
            evaluate(config, root, interventions=args.stage == 'interventions')


if __name__ == '__main__':
    main()
