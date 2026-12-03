"""Check real-model attention behavior at the shifted first-answer boundary, not merely the mask tensor's shape."""

import torch
from .protocol import PROMPT, COT, ABS, END, ANSWER, allowed_edge


@torch.inference_mode()
def check_actual_mask(model):
    was_training = model.training
    model.eval()
    segments = [PROMPT, PROMPT, COT, COT, ABS, ABS, END, ANSWER]
    ids = torch.tensor([[100, 101, 102, 103, 104, 105, 106, 107]], device=model.device)
    allow = torch.tensor([[allowed_edge(q,k,segments,True) for k in range(8)] for q in range(8)], device=model.device)
    mask = torch.zeros((1,1,8,8), device=model.device, dtype=model.dtype)
    mask.masked_fill_(~allow, torch.finfo(model.dtype).min)
    def states(x):
        return model(input_ids=x, attention_mask=mask, output_hidden_states=True, use_cache=False).hidden_states
    try:
        reference = states(ids)
        changed = ids.clone()
        changed[:,2:4] = torch.tensor([202,203], device=model.device)
        modified = states(changed)
        first_end = (reference[1][:,6]-modified[1][:,6]).abs().max().item()
        first_abstract = (reference[1][:,5]-modified[1][:,5]).abs().max().item()
        final_end = (reference[-1][:,6]-modified[-1][:,6]).abs().max().item()
        changed_future = ids.clone()
        changed_future[:,7] = 207
        future = states(changed_future)
        future_difference = (reference[-1][:,6]-future[-1][:,6]).abs().max().item()
        checks = [
            {'name': 'first-answer query cannot directly read CoT', 'passed': first_end < 1e-5, 'detail': {'layer1_end_delta':first_end}},
            {'name': 'abstract query reads CoT', 'passed': first_abstract > 0, 'detail': {'layer1_abstract_delta':first_abstract}},
            {'name': 'CoT reaches answer boundary indirectly', 'passed': final_end > 0, 'detail': {'final_end_delta':final_end}},
            {'name': 'future gold does not leak', 'passed': future_difference < 1e-5, 'detail': {'future_delta':future_difference}}]
        for item in checks:
            print(f"{'PASS' if item['passed'] else 'FAIL'} {item['name']}: {item['detail']}", flush=True)
        return checks
    finally:
        model.train(was_training)
