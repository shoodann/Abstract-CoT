"""Run pure-vLLM streaming inference with explicit token phases and isolated four-condition jobs; diagnose saved trajectories only after generation workers exit."""
import argparse
import asyncio
import importlib.metadata
import json
import os
import platform
import random
import signal
import subprocess
import sys
import time
import uuid
from pathlib import Path

from .protocol import ABSTRACT, DIRECT, TEXT, CONDITIONS, code_names, digest, write_json, append_jsonl, read_jsonl
from .runner import ROOT, source_hash, environment, stage, stamp
from .inference import file_hash, report

VERSION = '0.11.2'
INTERVENTIONS = ('shuffled', 'random', 'other_question', 'repeated')


def intervene(codes, mode, vocab, sources, current_id, seed, order=None):
    result = list(codes)
    rng = random.Random(seed)
    note = {}
    if mode == 'shuffled':
        rng.shuffle(result)
    elif mode == 'random':
        result = [rng.choice(vocab) for _ in result]
    elif mode == 'repeated':
        result = [vocab[0]]*len(result)
    elif mode == 'other_question':
        ordered = list(order) if order is not None else sorted(sources)
        if len(ordered) != len(set(ordered)) or set(ordered) != set(sources) or current_id not in sources:
            raise ValueError('Donor order must contain each source ID exactly once.')
        index = ordered.index(current_id)
        candidates = [ordered[(index+offset) % len(ordered)] for offset in range(1, len(ordered))]
        donor = next((key for key in candidates if sources[key]['abstract_ids']), None)
        if donor is not None:
            other = sources[donor]['abstract_ids']
            result = (other*((len(codes)+len(other)-1)//len(other)))[:len(codes)]
            note['donor_id'] = donor
        else:
            note['intervention_note'] = 'No nonempty donor; original retained.'
    else:
        raise ValueError('Unknown intervention.')
    if not codes:
        note['intervention_note'] = 'Empty original; no effective intervention.'
    return result, note


async def stream_decode(engine, prefix, allowed, budget, stops, params_type=None, delta=None,
                        repetition_penalty=1.0, frequency_penalty=0.0, presence_penalty=0.0):
    if params_type is None:
        from vllm import SamplingParams
        from vllm.sampling_params import RequestOutputKind
        params_type, delta = SamplingParams, RequestOutputKind.DELTA
    extra = {}
    if float(repetition_penalty) > 1.0:
        extra['repetition_penalty'] = float(repetition_penalty)
    if float(frequency_penalty) > 0.0:
        extra['frequency_penalty'] = float(frequency_penalty)
    if float(presence_penalty) > 0.0:
        extra['presence_penalty'] = float(presence_penalty)
    params = params_type(temperature=0.0, max_tokens=budget, allowed_token_ids=allowed,
                         stop_token_ids=list(stops), output_kind=delta, detokenize=False,
                         ignore_eos=False, **extra)
    start = time.perf_counter()
    first, tokens, finish, stop_reason = None, [], None, None
    async for update in engine.generate({'prompt_token_ids': prefix}, params, request_id=uuid.uuid4().hex):
        for output in update.outputs:
            if output.token_ids:
                if first is None:
                    first = time.perf_counter()-start
                tokens.extend(output.token_ids)
            if output.finish_reason is not None:
                finish = output.finish_reason
                stop_reason = getattr(output, 'stop_reason', None)
    elapsed = time.perf_counter()-start
    if finish is None or (not tokens and not (finish == 'stop' and (stop_reason in stops or stop_reason is None))):
        raise RuntimeError('Incomplete vLLM token stream; not a completed observation.')
    if any(t not in allowed for t in tokens):
        raise RuntimeError('vLLM violated allowed-token constraints.')
    return tokens, {'seconds': elapsed, 'ttft_seconds': first, 'generated_tokens': len(tokens),
                    'finish_reason': finish, 'stop_reason': stop_reason, 'terminal_without_returned_token': not tokens, 'count_basis': 'returned token IDs, including any returned stop ID',
                    'ttft_definition': 'request submission to first token-bearing DELTA; includes engine IPC/queue',
                    'tokens_per_second': len(tokens)/elapsed}


async def worker(job, output):
    from transformers import AutoTokenizer
    from vllm.engine.arg_utils import AsyncEngineArgs
    from vllm.v1.engine.async_llm import AsyncLLM
    from .modeling import prompt_ids
    condition = job['condition']
    original = condition.startswith('original')
    tokenizer = AutoTokenizer.from_pretrained(job['model'], revision=job.get('revision'), local_files_only=not original)
    engine_args = dict(model=job['model'], tokenizer=job['model'], revision=job.get('revision'),
                       dtype='bfloat16', tensor_parallel_size=1, seed=job['cfg']['seed'],
                       gpu_memory_utilization=job['engine']['gpu_memory_utilization'],
                       max_model_len=job['engine']['max_model_len'], max_num_seqs=job['engine']['concurrency'],
                       max_num_batched_tokens=4096, enable_chunked_prefill=True,
                       enable_prefix_caching=False, enforce_eager=job['engine']['eager'])
    saved = read_jsonl(output/'answers.jsonl')
    completed = {r['id'] for r in saved}
    expected = {r['id'] for r in job['questions']}
    if len(saved) != len(completed) or not completed <= expected:
        raise RuntimeError('Duplicate or foreign saved answers.')
    if completed == expected:
        return
    start = time.perf_counter()
    engine = AsyncLLM.from_engine_args(AsyncEngineArgs(**engine_args))
    append_jsonl(output/'events.jsonl', {'event': 'engine_load', 'seconds': time.perf_counter()-start})
    try:
        normal = list(range(job['original_vocab_size']))
        await stream_decode(engine, prompt_ids(tokenizer, 'What is 2 + 2?', DIRECT), normal, 2, {tokenizer.eos_token_id})
        semaphore = asyncio.Semaphore(job['engine']['concurrency'])
        async def answer(index, row):
            if row['id'] in completed:
                return
            async with semaphore:
                start = time.perf_counter()
                codes, code_info, code_prefix = [], {}, []
                instruction = TEXT if condition in ('original_text', 'trained_text') else DIRECT
                prefix = prompt_ids(tokenizer, row['problem'], instruction)
                if condition == 'trained_abstract' or condition in INTERVENTIONS:
                    begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
                    code_prefix = prefix+[begin]
                    allowed = tokenizer.convert_tokens_to_ids(code_names(job['cfg']['codebook_size']))+[end]
                    if condition in INTERVENTIONS:
                        source = job['source_rows'][row['id']]
                        codes, note = intervene(source['abstract_ids'], condition, allowed[:-1],
                                                job['source_rows'], row['id'], job['cfg']['seed']+index,
                                                order=[question['id'] for question in job['questions']])
                        code_info = {'generated_tokens': 0, 'shared_preparation_seconds': source['code_metrics']['seconds'],
                                     'intervention_changed': codes != source['abstract_ids'], **note}
                    else:
                        raw, code_info = await stream_decode(
                            engine, code_prefix, allowed, job['cfg']['max_abstract_tokens'], {end},
                            repetition_penalty=float(job['cfg'].get('abstract_repetition_penalty', 1.0)),
                            frequency_penalty=float(job['cfg'].get('abstract_frequency_penalty', 0.0)),
                            presence_penalty=float(job['cfg'].get('abstract_presence_penalty', 0.0)),
                        )
                        codes = raw[:-1] if raw and raw[-1] == end else raw
                    code_info.update(code_tokens=len(codes), unique_codes=len(set(codes)),
                                     empty_abstract=not codes, forced_closure=code_info.get('finish_reason')=='length')
                    prefix = prefix+[begin]+codes+[end]
                budget = job['cfg']['max_text_tokens'] if condition in ('original_text', 'trained_text') else job['cfg']['max_answer_tokens']
                tokens, metrics = await stream_decode(engine, prefix, normal, budget, {tokenizer.eos_token_id})
                elapsed = time.perf_counter()-start
                record = {'time': stamp(), 'id': row['id'], 'mode': condition, 'condition': condition,
                          'problem': row['problem'], 'gold': row.get('gold'), 'reference_solution': row.get('solution'),
                          'answer': tokenizer.decode(tokens, skip_special_tokens=True), 'answer_ids': tokens,
                          'abstract_ids': codes, 'abstract_text': tokenizer.decode(codes),
                          'answer_prefix_ids': prefix, 'code_prefix_ids': code_prefix,
                          'answer_metrics': metrics, 'code_metrics': code_info, 'seconds': elapsed,
                          'end_to_end_seconds': elapsed,
                          'question_to_first_answer_seconds': elapsed-metrics['seconds']+metrics['ttft_seconds'] if metrics['ttft_seconds'] is not None else None,
                          'shared_preparation_seconds': code_info.get('shared_preparation_seconds', 0),
                          'cost_note': 'Intervention seconds measure modified-answer execution; shared abstract preparation is separate.' if condition in INTERVENTIONS else '',
                          'answer_input_tokens': len(prefix), 'generated_tokens': len(tokens)+code_info.get('generated_tokens',0),
                          'normal_generated_tokens': len(tokens), 'abstract_code_tokens': len(codes),
                          'total_generated_tokens': len(tokens)+code_info.get('generated_tokens',0),
                          'diagnostic_capture': False, 'diagnostics_status': 'postprocess ledger: diagnostics.jsonl', 'backend': 'vllm', 'engine': job['engine'],
                          'peak_allocated_bytes': None, 'peak_reserved_bytes': None,
                          'resource_note': 'Engine is a child process; parent torch counters are invalid. See timestamped gpu.jsonl.',
                          'correct_manual': None, 'recomputed_answer_prefix': bool(code_prefix)}
                append_jsonl(output/'answers.jsonl', record)
                print(f"[saved vLLM] {condition} {index+1}/{len(job['questions'])} | {elapsed:.2f}s | {record['generated_tokens']} tokens", flush=True)
        start = time.perf_counter()
        tasks = [asyncio.create_task(answer(i, row)) for i, row in enumerate(job['questions'])]
        try:
            await asyncio.gather(*tasks)
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        append_jsonl(output/'events.jsonl', {'event': 'generation_batch', 'seconds': time.perf_counter()-start,
                                          'note': 'All questions in this worker; sum of latencies is not throughput wall time.'})
    finally:
        engine.shutdown()


def diagnostics(job, output, count):
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer
    from .modeling import replay_predictors
    rows = read_jsonl(output/'answers.jsonl')
    chosen = {row['id'] for row in job['questions'][:count]}
    done = {r['id'] for r in read_jsonl(output/'diagnostics.jsonl')
            if (output/r['path']).exists() and file_hash(output/r['path']) == r['sha256']}
    todo = [r for r in rows if r['id'] in chosen and r['id'] not in done]
    if not todo:
        return
    start = time.perf_counter()
    model = AutoModelForCausalLM.from_pretrained(job['model'], revision=job.get('revision'),
             dtype=torch.bfloat16, attn_implementation='sdpa').to('cuda').eval()
    append_jsonl(output/'events.jsonl', {'event': 'diagnostic_model_load', 'seconds': time.perf_counter()-start,
                                      'note': 'vLLM process has exited; no simultaneous model copy.'})
    positions = {row['id']: i for i, row in enumerate(job['questions'])}
    for row in todo:
        index = positions[row['id']]
        start = time.perf_counter()
        answer = replay_predictors(model, row['answer_prefix_ids'], row['answer_ids'])
        codes = replay_predictors(model, row['code_prefix_ids'], row['abstract_ids']) if row['abstract_ids'] else []
        path = output/'diagnostics'/f"{index:04d}-{digest(row['id'])[:10]}.pt"
        path.parent.mkdir(exist_ok=True)
        torch.save({'id': row['id'], 'answer_predictor_states_fp32': torch.stack(answer) if answer else None,
                    'abstract_predictor_states_fp32': torch.stack(codes) if codes else None,
                    'answer_ids': row['answer_ids'], 'abstract_ids': row['abstract_ids'],
                    'method': 'HF post-timing teacher-forced replay of vLLM token IDs; not native vLLM activations'}, path)
        append_jsonl(output/'diagnostics.jsonl', {'id': row['id'], 'seconds': time.perf_counter()-start,
                                                'path': path.relative_to(output).as_posix(), 'sha256': file_hash(path)})


def check():
    import torch
    failures = []
    try:
        installed = importlib.metadata.version('vllm')
    except importlib.metadata.PackageNotFoundError:
        print('FAIL vLLM missing: python -m pip install -r requirements-vllm.txt', flush=True)
        raise RuntimeError('Use the separate Linux/WSL vLLM environment from README.')
    for name, passed, detail in [
        ('Linux/WSL', sys.platform == 'linux', platform.platform()),
        ('vLLM version', installed == VERSION, installed),
        ('CUDA', torch.cuda.is_available(), torch.__version__)]:
        print(f"{'PASS' if passed else 'FAIL'} {name}: {detail}", flush=True)
        if not passed:
            failures.append(name)
    if torch.cuda.is_available():
        torch.randn((32,32), device='cuda', dtype=torch.bfloat16).square().sum().item()
        print(f'PASS CUDA BF16 kernel: {torch.cuda.get_device_name(0)}', flush=True)
    if failures:
        raise RuntimeError('Fix FAIL items; see README vLLM setup.')


def invoke(args):
    if args.stage == 'check':
        check()
        return
    if args.stage in ('worker', 'diagnose'):
        job = json.loads(Path(args.job).read_text(encoding='utf-8'))
        output = Path(args.output)
        if args.stage == 'worker':
            try:
                with stage(output, 'vllm-generation'):
                    asyncio.run(worker(job, output))
            finally:
                report(output, len(job['questions']))
        else:
            try:
                with stage(output, 'diagnostic-replay'):
                    diagnostics(job, output, args.diagnostic_samples)
            finally:
                report(output, len(job['questions']))
        return
    check()
    config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    experiment = Path(config['output'])
    if not experiment.is_absolute():
        experiment = ROOT/experiment
    bundle = Path(args.model_dir) if args.model_dir else experiment/'exported-model'
    if not bundle.is_absolute():
        bundle = ROOT/bundle
    export = json.loads((bundle/'abstract_cot_export.json').read_text(encoding='utf-8'))
    if args.stage == 'infer' and args.model_dir:
        manifest = {'data_hash': export['data_hash'], 'resolved_config': export['resolved_config'],
                    'original_vocab_size': export['original_vocab_size']}
        experiment = bundle.parent
        if not args.question and not args.questions:
            raise ValueError('Standalone inference requires --question or --questions.')
    else:
        manifest = json.loads((experiment/'manifest.json').read_text(encoding='utf-8'))
        frozen = {name: json.loads((experiment/'data'/f'{name}.json').read_text(encoding='utf-8'))
                  for name in ['train','validation','test']}
        if digest(frozen) != manifest['data_hash'] or manifest['requested_config'] != config:
            raise ValueError('Frozen data/config changed; do not mix with exported training checkpoint.')
    if export['data_hash'] != manifest['data_hash'] or export['resolved_config'] != manifest['resolved_config']:
        raise ValueError('Export and dataset/config identities differ.')
    for name, expected_hash in export['files'].items():
        if file_hash(bundle/name) != expected_hash:
            raise ValueError(f'Export hash mismatch: {name}')
    if args.stage == 'infer' and args.question:
        rows = [{'id': 'custom-001', 'problem': args.question}]
    elif args.stage == 'infer' and args.questions:
        from .inference import questions
        rows = questions(args, experiment)
    else:
        rows = json.loads((experiment/'data/test.json').read_text(encoding='utf-8'))
        if args.stage == 'smoke':
            rows = rows[:3]
        elif args.stage == 'infer':
            rows = rows[:args.test_limit]
    conditions = INTERVENTIONS if args.stage == 'interventions' else CONDITIONS if args.stage != 'infer' else (
        ('trained_direct', 'trained_abstract') if args.mode == 'both' else ('trained_'+args.mode,))
    engine = {'gpu_memory_utilization': args.gpu_memory_utilization, 'max_model_len': args.max_model_len,
              'concurrency': args.concurrency, 'eager': args.eager, 'prefix_caching': False,
              'dtype': 'bfloat16', 'max_num_batched_tokens': 4096, 'enable_chunked_prefill': True}
    from transformers import AutoTokenizer
    from .modeling import prompt_ids
    tokenizer = AutoTokenizer.from_pretrained(bundle, local_files_only=True)
    has_text_cond = any(c in conditions for c in ('original_text', 'trained_text'))
    required = max(len(prompt_ids(tokenizer, row['problem'], TEXT if has_text_cond else DIRECT))
                   + max(manifest['resolved_config']['max_text_tokens'] if has_text_cond else 0,
                         manifest['resolved_config']['max_answer_tokens']+manifest['resolved_config']['max_abstract_tokens']+2)
                   for row in rows)
    if required > args.max_model_len:
        raise ValueError(f'Context budget needs at least {required} positions; increase --max-model-len.')
    env = environment()
    env['packages']['vllm'] = importlib.metadata.version('vllm')
    import torch
    device = torch.cuda.get_device_properties(0)
    env['hardware'] = {'gpu': device.name, 'total_bytes': device.total_memory,
                       'compute_capability': [device.major, device.minor], 'torch_cuda': torch.version.cuda}
    identity = {'source_hash': source_hash(), 'model_export_sha256': file_hash(bundle/'abstract_cot_export.json'),
                'data_hash': manifest['data_hash'], 'engine': engine, 'environment': env,
                'diagnostic_samples': args.diagnostic_samples}
    signature = digest(identity)
    base = experiment/'vllm'
    default_output = base/'infer'/digest(dict(identity, questions=rows, conditions=conditions))[:12] if args.stage == 'infer' else base/args.stage
    output = Path(args.output) if args.output else default_output
    if not output.is_absolute():
        output = ROOT/output
    receipt = (Path(args.smoke_output) if args.smoke_output else base/'smoke')/'complete.json'
    if not receipt.is_absolute():
        receipt = ROOT/receipt
    if args.stage == 'full':
        ready = json.loads(receipt.read_text(encoding='utf-8'))
        if ready.get('signature') != signature or not ready.get('complete'):
            raise ValueError('Run matching vllm_run.py smoke before full; do not mix profiles.')
    output.mkdir(parents=True, exist_ok=True)
    sources = {}
    source_hash_value = None
    if args.stage == 'interventions':
        full_output = Path(args.full_output) if args.full_output else base/'full'
        if not full_output.is_absolute():
            full_output = ROOT/full_output
        completed_full = json.loads((full_output/'complete.json').read_text(encoding='utf-8'))
        if not completed_full.get('complete') or completed_full['signature'] != signature:
            raise ValueError('Interventions require completed full results with matching backend/profile/model/code.')
        sources = {row['id']: row for row in read_jsonl(full_output/'answers.jsonl') if row['condition']=='trained_abstract'}
        if set(sources) != {row['id'] for row in rows}:
            raise ValueError('Source abstract sample identities do not match.')
        source_hash_value = file_hash(full_output/'answers.jsonl')
    binding = dict(identity, questions=rows, conditions=conditions, source_answers_sha256=source_hash_value)
    root_receipt = output/'run.json'
    if root_receipt.exists() and json.loads(root_receipt.read_text(encoding='utf-8')) != json.loads(json.dumps(binding)):
        raise ValueError('Run identity changed; use a new output directory.')
    write_json(root_receipt, binding)
    write_json(output/'manifest.json', dict(binding, modes=list(conditions)))
    all_rows = []
    for condition in conditions:
        folder = output/condition
        folder.mkdir(exist_ok=True)
        original = condition.startswith('original')
        job = {'condition': condition, 'questions': rows, 'modes': [condition], 'cfg': manifest['resolved_config'],
               'original_vocab_size': manifest['original_vocab_size'], 'engine': engine, 'identity': identity,
               'model': manifest['resolved_config']['model'] if original else str(bundle.resolve()),
               'revision': manifest['resolved_config']['model_revision'] if original else None}
        if sources:
            job['source_rows'] = {key: {'abstract_ids': row['abstract_ids'], 'code_metrics': row['code_metrics']} for key, row in sources.items()}
        write_json(folder/'manifest.json', job)
        for step in ['worker']+(['diagnose'] if args.diagnostic_samples else []):
            command = [sys.executable, '-u', str(ROOT/'vllm_run.py'), step, '--job', str(folder/'manifest.json'),
                       '--output', str(folder), '--diagnostic-samples', str(args.diagnostic_samples)]
            print(f"[{step}] {condition} | logs: {folder}", flush=True)
            with (folder/f'{step}.stdout.log').open('a', encoding='utf-8') as out, (folder/f'{step}.stderr.log').open('a',encoding='utf-8') as err:
                process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=err, text=True,
                                           encoding='utf-8', start_new_session=True)
                try:
                    for line in process.stdout:
                        print(line, end='', flush=True)
                        out.write(line)
                        out.flush()
                    if process.wait():
                        raise RuntimeError(f'{step} failed; inspect {folder}/{step}.stderr.log')
                finally:
                    if process.poll() is None:
                        try:
                            os.killpg(process.pid, signal.SIGINT)
                            process.wait(timeout=10)
                        except subprocess.TimeoutExpired:
                            os.killpg(process.pid, signal.SIGKILL)
                            process.wait(timeout=10)
                        except ProcessLookupError:
                            pass
                    refresh_root(output, conditions, len(rows)*len(conditions))
            report(folder, len(rows))
        summary = json.loads((folder/'summary.json').read_text(encoding='utf-8'))
        if not summary['complete']:
            raise RuntimeError(f'Incomplete condition: {condition}')
        all_rows.extend(read_jsonl(folder/'answers.jsonl'))
        refresh_root(output, conditions, len(rows)*len(conditions))
    write_json(output/'complete.json', {'complete': len(all_rows)==len(rows)*len(conditions), 'signature': signature,
                                      'recorded': len(all_rows), 'expected': len(rows)*len(conditions)})
    from .verifier import verify_math_answer
    comparison = []
    for c in conditions:
        cond_rows = [r for r in all_rows if r['condition'] == c]
        cond_gold = [r for r in cond_rows if r.get('gold')]
        auto_ok = sum(1 for r in cond_gold if verify_math_answer(r['answer'], r['gold'])[0])
        comparison.append({
            'condition': c,
            'n': len(cond_rows),
            'mean_seconds': sum(r['seconds'] for r in cond_rows)/len(rows),
            'mean_tokens': sum(r['generated_tokens'] for r in cond_rows)/len(rows),
            'mean_abstract_tokens': sum(r.get('abstract_code_tokens', 0) for r in cond_rows)/len(rows),
            'mean_shared_preparation_seconds': sum(r.get('shared_preparation_seconds',0) for r in cond_rows)/len(rows),
            'cost_scope': 'modified-answer execution; shared preparation separate' if c in INTERVENTIONS else 'whole question generation',
            'accuracy': None,
            'auto_accuracy': auto_ok/len(cond_gold) if cond_gold else None,
            'review': f'{c}/manual-review.csv',
        })
    write_json(output/'comparison.json', comparison)
    refresh_root(output, conditions, len(rows)*len(conditions))
    print(f'PASS {args.stage}: {len(all_rows)} answers. Saved: {output}', flush=True)


def refresh_root(output, conditions, expected):
    rows = [r for condition in conditions for r in read_jsonl(output/condition/'answers.jsonl')]
    temporary = output/'answers.jsonl.tmp'
    temporary.write_text(''.join(json.dumps(r, ensure_ascii=False)+'\n' for r in rows), encoding='utf-8')
    temporary.replace(output/'answers.jsonl')
    report(output, expected)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage', choices=['check','smoke','full','infer','interventions','worker','diagnose'])
    parser.add_argument('--config', default=str(ROOT/'config.json'))
    parser.add_argument('--model-dir')
    parser.add_argument('--output')
    parser.add_argument('--job')
    parser.add_argument('--full-output', help='Completed matching vLLM full directory for interventions.')
    parser.add_argument('--smoke-output', help='Smoke run directory whose matching receipt gates full.')
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--question')
    group.add_argument('--questions')
    parser.add_argument('--test-limit', type=int, default=3)
    parser.add_argument('--mode', choices=['direct','abstract','both'], default='both')
    parser.add_argument('--diagnostic-samples', type=int, default=3)
    parser.add_argument('--gpu-memory-utilization', type=float, default=.8)
    parser.add_argument('--max-model-len', type=int, default=8192)
    parser.add_argument('--concurrency', type=int, default=1)
    parser.add_argument('--eager', action='store_true')
    args = parser.parse_args()
    if not 0 < args.gpu_memory_utilization < 1 or args.concurrency < 1 or args.diagnostic_samples < 0 or args.test_limit < 1:
        parser.error('Invalid memory fraction/concurrency/diagnostic count.')
    invoke(args)

if __name__ == '__main__':
    main()
