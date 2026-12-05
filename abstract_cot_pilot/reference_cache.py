"""Reuse complete HF reference runs only under matching data, model and execution identities."""
import hashlib
import json
from pathlib import Path
from .protocol import DIRECT, TEXT, SYSTEM, digest, write_json

def reference_key(manifest, questions, condition, environment):
    cfg = manifest['resolved_config']
    folder = Path(__file__).parent
    return digest(dict(backend='hf', schema=1, condition=condition,
        model=cfg['model'], revision=cfg['model_revision'],
        questions=questions, original_vocab_size=manifest['original_vocab_size'],
        prompt=TEXT if condition == 'original_text' else DIRECT, system=SYSTEM,
        budget=cfg['max_text_tokens'] if condition == 'original_text' else cfg['max_answer_tokens'],
        attention=cfg['attention'], seed=cfg['seed'], environment=environment,
        generation_sources={name:hashlib.sha256((folder/name).read_bytes()).hexdigest()
                            for name in ['modeling.py','protocol.py']}))

def _valid(rows, questions, condition):
    return (len(rows)==len(questions) and len({r['id'] for r in rows})==len(rows)
            and {r['id'] for r in rows}=={q['id'] for q in questions}
            and all(r['condition']==condition for r in rows))

def load_reference(folder, key, questions, condition):
    path = Path(folder)/f'{key}.json'
    if not path.exists(): return None
    saved=json.loads(path.read_text(encoding='utf-8'))
    if saved['key']!=key or digest(saved['rows'])!=saved['rows_hash'] or not _valid(saved['rows'],questions,condition):
        raise ValueError(f'Invalid reference cache: {path}')
    return saved['rows']

def save_reference(folder, key, rows, questions, condition):
    if not _valid(rows,questions,condition): raise ValueError('Cannot cache incomplete or duplicate references.')
    path=Path(folder)/f'{key}.json';path.parent.mkdir(parents=True,exist_ok=True)
    write_json(path,dict(key=key,rows_hash=digest(rows),rows=rows))
