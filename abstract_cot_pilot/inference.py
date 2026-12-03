"""Load the saved LoRA/token checkpoint for resumable direct/abstract inference, preserving answers, timings, diagnostics and a hashed output inventory."""

import argparse
import csv
import hashlib
import json
import time
from pathlib import Path

from .protocol import ABSTRACT, DIRECT, digest, read_jsonl, append_jsonl, write_json
from .runner import ROOT, environment, source_hash, stage, stamp, codes_for, tokenizer_for


def file_hash(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024*1024), b''):
            h.update(block)
    return h.hexdigest()


def questions(args, experiment):
    if args.question:
        raw = [{'id': 'custom-001', 'problem': args.question}]
    elif args.questions:
        raw = json.loads(Path(args.questions).read_text(encoding='utf-8-sig'))
    else:
        raw = json.loads((experiment/'data/test.json').read_text(encoding='utf-8'))[:args.test_limit]
    if not isinstance(raw, list) or not raw:
        raise ValueError('Provide a nonempty JSON list of questions.')
    result, seen = [], set()
    for index, row in enumerate(raw):
        if not isinstance(row, dict) or not isinstance(row.get('problem'), str) or not row['problem'].strip():
            raise ValueError('Each question requires a nonempty problem string.')
        row = dict(row, id=str(row.get('id', f'custom-{index+1:03d}')))
        if row['id'] in seen:
            raise ValueError('Question IDs must be unique.')
        seen.add(row['id'])
        result.append(row)
    return result


def report(output, expected):
    from .verifier import verify_math_answer
    rows = read_jsonl(output/'answers.jsonl')
    review = output/'manual-review.csv'
    previous = {}
    if review.exists():
        with review.open(encoding='utf-8-sig', newline='') as stream:
            previous = {(r['mode'], r['id']): r for r in csv.DictReader(stream)}
    fields = ['id', 'mode', 'problem', 'gold', 'answer', 'abstract_text', 'seconds',
              'question_to_first_answer_seconds', 'generated_tokens',
              'auto_verified', 'auto_extracted', 'auto_verify_reason', 'correct_manual', 'review_note']
    verified = []
    with review.open('w', encoding='utf-8-sig', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, extrasaction='ignore')
        writer.writeheader()
        for row in rows:
            ok, ext, reason = verify_math_answer(row['answer'], row['gold']) if row.get('gold') else (None, '', '')
            verified.append(ok)
            existing = previous.get((row['mode'], row['id']), {})
            writer.writerow(dict(row, auto_verified=ok, auto_extracted=ext, auto_verify_reason=reason,
                                 correct_manual=existing.get('correct_manual', ''),
                                 review_note=existing.get('review_note', '')))
    with_gold = [v for v in verified if v is not None]
    auto_acc = (sum(1 for v in with_gold if v) / len(with_gold)) if with_gold else None
    lines = ['# Inference çıktıları', '', 'Doğruluk elle değerlendirilir; biçimsel eşleşme başarı sayılmaz.', '']
    for row in rows:
        lines += [f"## {row['id']} — {row['mode']}", '', f"Soru: {row['problem']}", '',
                  f"Gold: {row.get('gold') or 'Verilmedi'}", '',
                  f"Süre: {row['seconds']:.3f} s; üretilen token: {row['generated_tokens']}", '',
                  'Abstract dizi:', '', '````text', row['abstract_text'] or '(yok)', '````', '',
                  'Ham cevap:', '', '````text', row['answer'], '````', '']
    (output/'answers.md').write_text('\n'.join(lines), encoding='utf-8')
    binding = json.loads((output/'manifest.json').read_text(encoding='utf-8'))
    expected_keys = {(r['id'], mode) for r in binding['questions'] for mode in binding['modes']}
    actual_keys = {(r['id'], r['mode']) for r in rows}
    write_json(output/'summary.json', {'recorded': len(rows), 'expected': expected,
               'complete': actual_keys == expected_keys and len(rows) == expected,
               'missing': sorted(expected_keys-actual_keys), 'unexpected': sorted(actual_keys-expected_keys),
               'duplicate_records': len(rows)-len(actual_keys), 'accuracy': None,
               'auto_accuracy': auto_acc,
               'answer_length_caps': sum(r['answer_metrics']['finish_reason'] == 'length' for r in rows),
               'mean_seconds': sum(r['seconds'] for r in rows)/len(rows) if rows else None,
               'accuracy_note': 'Manual adjudication required; auto_accuracy is symbolic verifier only.'})
    entries = []
    for path in sorted(output.rglob('*')):
        if path.is_file() and path.name not in ('outputs.json', 'outputs.md'):
            entries.append({'path': path.relative_to(output).as_posix(), 'bytes': path.stat().st_size,
                            'sha256': file_hash(path)})
    write_json(output/'outputs.json', {'created': stamp(), 'files': entries,
                                      'note': 'Inventory files exclude themselves. Rebuilt after each invocation.'})
    lines = ['# Kaydedilen dosyalar', '', '| Dosya | Bayt | SHA-256 |', '|---|---:|---|']
    lines += [f"| {r['path']} | {r['bytes']} | `{r['sha256']}` |" for r in entries]
    lines += ['', 'Bu iki envanter dosyası kendilerini hash listesine katmaz.',
              'Ham cevaplar: answers.jsonl / answers.md; inceleme: manual-review.csv; bağlam: manifest.json;',
              'tamamlanma: summary.json; aşama/GPU: events.jsonl / gpu.jsonl; varsa vektörler: diagnostics/.']
    (output/'outputs.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')


def run(args):
    import torch
    from .modeling import load_model, decode, prompt_ids, sync
    exported = Path(args.model_dir).resolve() if args.model_dir else None
    if exported:
        export = json.loads((exported/'abstract_cot_export.json').read_text(encoding='utf-8'))
        cfg = export['resolved_config']
        experiment = exported
        checkpoint = exported
        latest = {'state': export['checkpoint_state']}
        manifest = {'original_vocab_size': export['original_vocab_size']}
        weight_files = sorted(exported.glob('*.safetensors'))+[exported/'config.json', exported/'tokenizer.json']
        for path in weight_files:
            if export['files'].get(path.name) != file_hash(path):
                raise ValueError('Exported model file hash mismatch.')
        weights = {p.name: export['files'][p.name] for p in weight_files}
        if not args.question and not args.questions:
            raise ValueError('Standalone model inference requires --question or --questions.')
    else:
        config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
        experiment = Path(config['output'])
        if not experiment.is_absolute():
            experiment = ROOT/experiment
        manifest = json.loads((experiment/'manifest.json').read_text(encoding='utf-8'))
        latest = json.loads((experiment/'latest.json').read_text(encoding='utf-8'))
        if not latest['state']['complete']:
            raise ValueError('Training is incomplete; inference requires the completed checkpoint.')
        if latest['state']['config_hash'] != digest(config) or manifest['requested_config'] != config:
            raise ValueError('Config differs from the trained checkpoint.')
        checkpoint = experiment/latest['path']
        cfg = manifest['resolved_config']
        weights = {name: file_hash(checkpoint/name) for name in
                   ['adapter_model.safetensors', 'adapter_config.json', 'token_rows.pt']}
    rows = questions(args, experiment)
    modes = ['direct', 'abstract'] if args.mode == 'both' else [args.mode]
    binding = {'checkpoint': str(checkpoint.resolve()), 'checkpoint_state': latest['state'],
               'weights': weights, 'load_kind': 'merged_hf' if exported else 'adapter_plus_base',
               'questions': rows, 'modes': modes, 'resolved_config': cfg, 'environment': environment(),
               'source_hash': source_hash(), 'diagnostic_samples': args.diagnostic_samples,
               'system': 'You solve mathematical problems carefully and accurately.',
               'instruction': DIRECT, 'decoding': 'greedy; native thinking off',
               'timing': 'Includes answer re-prefill; excludes diagnostic replay/transfer/save and model load/warmup.'}
    output = Path(args.output) if args.output else experiment/'inference'/digest(binding)[:12]
    if not output.is_absolute():
        output = ROOT/output
    output.mkdir(parents=True, exist_ok=True)
    receipt = output/'manifest.json'
    if receipt.exists() and json.loads(receipt.read_text(encoding='utf-8')) != binding:
        raise ValueError('Output belongs to another invocation; choose a new --output.')
    write_json(receipt, binding)
    expected = len(rows)*len(modes)
    print(f'[inference] Checkpoint: {checkpoint}\n[inference] Output: {output}', flush=True)
    try:
        with stage(output, 'inference', cfg['gpu_sample_seconds']):
            saved = read_jsonl(output/'answers.jsonl')
            completed = {(r['id'], r['mode']) for r in saved}
            expected_keys = {(r['id'], mode) for r in rows for mode in modes}
            if not completed <= expected_keys or len(completed) != len(saved):
                raise ValueError('Unexpected or duplicate saved answers; results were not mixed.')
            if len(completed) == expected:
                print('[resume] All requested answers already exist.', flush=True)
                return
            start = time.perf_counter()
            if exported:
                from transformers import AutoTokenizer, AutoModelForCausalLM
                tokenizer = AutoTokenizer.from_pretrained(exported, local_files_only=True)
                model = AutoModelForCausalLM.from_pretrained(exported, local_files_only=True,
                          dtype=torch.bfloat16, attn_implementation=cfg['attention']).to('cuda').eval()
            else:
                tokenizer = tokenizer_for(experiment)
                model, _ = load_model(cfg, tokenizer, adapter=checkpoint)
            append_jsonl(output/'events.jsonl', {'event': 'model_load', 'seconds': time.perf_counter()-start})
            normal = list(range(manifest['original_vocab_size']))
            decode(model, prompt_ids(tokenizer, 'What is 2 + 2?', DIRECT), normal, 2, {tokenizer.eos_token_id})
            begin, end = tokenizer.convert_tokens_to_ids(['<beginabstract>', '<endabstract>'])
            for index, row in enumerate(rows):
                for mode in modes:
                    if (row['id'], mode) in completed:
                        continue
                    print(f'[inference] {index+1}/{len(rows)} {row["id"]} — {mode}', flush=True)
                    capture = index < args.diagnostic_samples
                    torch.cuda.reset_peak_memory_stats()
                    sync()
                    start = time.perf_counter()
                    codes, code_info, code_states = [], {}, []
                    prefix = prompt_ids(tokenizer, row['problem'], DIRECT)
                    if mode == 'abstract':
                        codes, code_info, code_states = codes_for(model, tokenizer, row, cfg, False, False,
                                                                 cfg['seed'], capture=False)
                        prefix = prompt_ids(tokenizer, row['problem'], ABSTRACT)+[begin]+codes+[end]
                    tokens, metrics, states = decode(model, prefix, normal, cfg['max_answer_tokens'],
                                                    {tokenizer.eos_token_id}, capture=False)
                    elapsed = time.perf_counter()-start
                    record = {'time': stamp(), 'id': row['id'], 'mode': mode, 'problem': row['problem'],
                              'gold': row.get('gold'), 'reference_solution': row.get('solution'),
                              'answer': tokenizer.decode(tokens, skip_special_tokens=True), 'answer_ids': tokens,
                              'abstract_ids': codes, 'abstract_text': tokenizer.decode(codes),
                              'code_metrics': code_info, 'answer_metrics': metrics, 'seconds': elapsed,
                              'question_to_first_answer_seconds': elapsed-metrics['seconds']+metrics['ttft_seconds'],
                              'answer_input_tokens': len(prefix), 'generated_tokens': len(tokens)+code_info.get('generated_tokens',0),
                              'allocated_bytes': torch.cuda.memory_allocated(), 'reserved_bytes': torch.cuda.memory_reserved(),
                              'peak_allocated_bytes': torch.cuda.max_memory_allocated(),
                              'peak_reserved_bytes': torch.cuda.max_memory_reserved(), 'diagnostic_capture': capture,
                              'forced_closure_is_inserted_not_generated': code_info.get('forced_closure', False)}
                    if capture:
                        from .modeling import replay_predictors
                        diagnostic_start = time.perf_counter()
                        states = replay_predictors(model, prefix, tokens)
                        if mode == 'abstract':
                            code_states = replay_predictors(model, prompt_ids(tokenizer, row['problem'], ABSTRACT)+[begin], codes)
                        record['diagnostic_seconds'] = time.perf_counter()-diagnostic_start
                        record['diagnostic_method'] = 'post-timing teacher-forced replay; not cached online states'
                        path = output/'diagnostics'/f'{index:04d}-{mode}.pt'
                        path.parent.mkdir(exist_ok=True)
                        torch.save({'answer_predictor_states_fp32': torch.stack(states) if states else None,
                                    'abstract_predictor_states_fp32': torch.stack(code_states) if code_states else None,
                                    'answer_ids': tokens, 'abstract_ids': codes}, path)
                        record['diagnostic'] = path.relative_to(output).as_posix()
                    append_jsonl(output/'answers.jsonl', record)
                    print(f'[saved] {elapsed:.2f}s | tokens={record["generated_tokens"]}\n{record["answer"]}', flush=True)
    finally:
        report(output, expected)
        print(f'[inventory] {output / "outputs.md"}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model-dir', help='Standalone merged model created by export_model.py.')
    parser.add_argument('--config', default=str(ROOT/'config.json'))
    source = parser.add_mutually_exclusive_group()
    source.add_argument('--question')
    source.add_argument('--questions', help='JSON list: id, problem, optional gold/solution.')
    parser.add_argument('--test-limit', type=int, default=3)
    parser.add_argument('--mode', choices=['direct', 'abstract', 'both'], default='both')
    parser.add_argument('--diagnostic-samples', type=int, default=3)
    parser.add_argument('--output')
    args = parser.parse_args()
    if args.test_limit <= 0 or args.diagnostic_samples < 0:
        parser.error('test-limit must be positive and diagnostic-samples nonnegative.')
    run(args)


if __name__ == '__main__':
    main()
