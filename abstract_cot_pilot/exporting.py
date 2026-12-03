"""Merge LoRA and custom tied token rows into a standard Hugging Face Qwen3 checkpoint, preserving provenance and export file hashes."""

import argparse
import json
from pathlib import Path
import torch
from .modeling import load_model
from .protocol import digest, write_json
from .runner import ROOT, tokenizer_for, stamp


def merge_model(model):
    embedding = model.get_input_embeddings()
    head = model.get_output_embeddings()
    with torch.no_grad():
        embedding.base.weight.index_copy_(0, embedding.ids, embedding.rows.to(embedding.base.weight.dtype))
        if head.base.weight.data_ptr() != embedding.base.weight.data_ptr():
            head.base.weight.index_copy_(0, embedding.ids, embedding.rows.to(head.base.weight.dtype))
    model.set_input_embeddings(embedding.base)
    model.set_output_embeddings(head.base)
    merged = model.merge_and_unload(safe_merge=True)
    merged.tie_weights()
    merged.gradient_checkpointing_disable()
    merged.config.use_cache = True
    merged.eval()
    return merged


def main():
    from .inference import file_hash
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config', default=str(ROOT/'config.json'))
    parser.add_argument('--output')
    args = parser.parse_args()
    config = json.loads(Path(args.config).read_text(encoding='utf-8-sig'))
    root = Path(config['output'])
    if not root.is_absolute():
        root = ROOT/root
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    latest = json.loads((root/'latest.json').read_text(encoding='utf-8'))
    if not latest['state']['complete'] or latest['state']['config_hash'] != digest(config):
        raise ValueError('A completed checkpoint matching this config is required.')
    source = root/latest['path']
    output = Path(args.output) if args.output else root/'exported-model'
    if not output.is_absolute():
        output = ROOT/output
    temporary = output.with_name(output.name+'.exporting')
    if output.exists() or temporary.exists():
        raise ValueError('Export destination or unfinished export exists. Choose a new --output; nothing was overwritten.')
    print(f'[export] Loading checkpoint: {source}', flush=True)
    tokenizer = tokenizer_for(root)
    model, _ = load_model(manifest['resolved_config'], tokenizer, adapter=source)
    merged = merge_model(model)
    temporary.mkdir(parents=True)
    print(f'[export] Saving merged model: {output} (base weights are included)', flush=True)
    merged.save_pretrained(temporary, safe_serialization=True, max_shard_size='2GB')
    tokenizer.save_pretrained(temporary)
    provenance = {'time': stamp(), 'resolved_config': manifest['resolved_config'],
                  'original_vocab_size': manifest['original_vocab_size'], 'checkpoint_state': latest['state'],
                  'source_checkpoint': str(source.resolve()), 'data_hash': manifest['data_hash'],
                  'source_weights': {p.name: file_hash(p) for p in source.glob('*.safetensors')},
                  'token_rows_sha256': file_hash(source/'token_rows.pt'),
                  'files': {p.name: file_hash(p) for p in temporary.iterdir() if p.is_file()},
                  'mode_control': 'Use infer.py --model-dir PATH --mode abstract/direct/both; native thinking remains off.',
                  'merge_note': 'Standard HF weights; LoRA merge can introduce floating-point rounding differences.'}
    write_json(temporary/'abstract_cot_export.json', provenance)
    temporary.rename(output)
    print(f'[export] Complete: {output}\n[export] File hashes and provenance: {output/"abstract_cot_export.json"}', flush=True)


if __name__ == '__main__':
    main()
