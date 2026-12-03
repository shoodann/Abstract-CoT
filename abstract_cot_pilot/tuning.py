"""Measure disposable worst-length training batches and recommend a tested microbatch without changing the dataset or training checkpoint."""

import time
import torch
from .modeling import loss_many, make_batch, sync
from .protocol import COT, write_json


def select_profile(rows):
    safe = [r for r in rows if r['passed'] and r['peak_reserved_bytes'] < .85*r['total_bytes']]
    return max(safe, key=lambda r: r['samples_per_second']) if safe else None


def profile_batches(model, tokenizer, row, config, root):
    ids = tokenizer.convert_tokens_to_ids([f'<token_{i}>' for i in range(1, 65)])
    batches = []
    for bottleneck in [True, False]:
        raw = make_batch(tokenizer, row, ids*2, config, bottleneck)
        tokens, segments, targets = map(list, raw)
        extra = config['max_length']-len(tokens)
        at = 1
        tokens[at:at] = [tokens[0]]*extra
        segments[at:at] = [COT if bottleneck else segments[0]]*extra
        targets[at:at] = [False]*extra
        batches.append((tokens, segments, targets))
    results = []
    for size in [n for n in [1, 2, 4] if config['gradient_accumulation'] % n == 0]:
        optimizer = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-4)
        model.train()
        model.zero_grad(set_to_none=True)
        torch.cuda.empty_cache()
        torch.cuda.reset_peak_memory_stats()
        result = {'microbatch_size': size, 'sequence_length': config['max_length'],
                  'total_bytes': torch.cuda.get_device_properties(0).total_memory}
        loss = None
        try:
            elapsed = 0
            for bottleneck, batch in zip([True, False], batches):
                for repeat in range(2):
                    optimizer.zero_grad(set_to_none=True)
                    sync()
                    start = time.perf_counter()
                    loss, _ = loss_many(model, [batch]*size, bottleneck)
                    loss.backward()
                    optimizer.step()
                    sync()
                    if repeat == 1:
                        elapsed += time.perf_counter()-start
                    loss = None
            result.update(passed=True, seconds_per_microbatch=elapsed/2,
                          samples_per_second=2*size/elapsed)
        except torch.cuda.OutOfMemoryError:
            result.update(passed=False, error='CUDA OOM; no recommendation for this batch')
        finally:
            loss = None
            result['peak_allocated_bytes'] = torch.cuda.max_memory_allocated()
            result['peak_reserved_bytes'] = torch.cuda.max_memory_reserved()
            optimizer.zero_grad(set_to_none=True)
            del optimizer
            model.zero_grad(set_to_none=True)
            torch.cuda.empty_cache()
        results.append(result)
        print(f"[batch probe] batch={size}: {result}", flush=True)
        if not result['passed']:
            break
    chosen = select_profile(results)
    report = {'profiles': results, 'recommended': chosen,
              'scope': 'Training only; synthetic max-length repeated example, not an accuracy test or full-run ETA.',
              'effective_batch_target': config['gradient_accumulation'],
              'command': f"python run.py train --microbatch-size {chosen['microbatch_size']}" if chosen else None}
    write_json(root/'batch-profile.json', report)
    if chosen:
        print(f"[recommended] {report['command']} | effective batch={config['gradient_accumulation']} | then: python run.py full", flush=True)
    else:
        raise RuntimeError('No batch passed with 15% VRAM headroom. Reduce max_length in a NEW experiment config.')
    return report
