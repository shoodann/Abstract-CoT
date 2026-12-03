---
name: eren-experiment-generator
description: Design and implement Eren's reproducible LLM experiments, with scientific controls, smoke/full/inference workflows, resumable runs and inspectable measurement artifacts. Use when Eren requests an experiment setup or a substantive extension to one.
---

# Eren-Experiment-Generator (EEG)

Turn an agreed research question into runnable experiments with evidence the user can inspect. Adapt the workflow to the current paper and hardware; previous LatentMAS or Abstract-CoT settings are examples, not universal defaults.

## Establish the experiment

- Recover the latest accepted decisions from the conversation and existing code. Preserve subsequent corrections; do not reintroduce rejected datasets, roles, sampling, or token limits.
- State the hypothesis, independent variables, matched controls, outputs and limits of inference. Separate the paper's method, the reference implementation and local changes. Verify unfamiliar/current technical claims against primary sources.
- Inspect role/system/user prompts explicitly. Show their exact wording when requested. Give models task instructions; implement cache, masking and token-mode mechanics in code rather than expecting a model to understand newly invented mechanism names.
- Freeze held-out examples before observing their results. Record source revision, split, IDs, filtering and seed. Do not select failures or remove truncated answers to improve a headline result. A completed-only subset is a separately labelled conditional analysis.
- Match paired questions and budgets where the hypothesis requires it. Record unavoidable differences in backend, prompts, sampling, numerical precision and available reasoning. Do not label a materially different mechanism as an equivalent optimization.

## Build the runnable workflow

- Keep independent research projects in independent roots when requested. Use a project-local environment; avoid global Windows policy, driver or package changes. Existing authorization does not override actual filesystem/network permissions.
- Use small modules, minimal English comments, and a brief English module docstring explaining each script. Provide simple progress messages showing stage, counts, errors and save paths.
- Supply environment checks with PASS/FAIL and actionable installation guidance, a bounded smoke test, the full experiment and saved-checkpoint inference as applicable. Document exact commands and flags in the same change. Show how training artifacts reconstruct a usable model, including token rows/tokenizer alongside adapters when necessary.
- Smoke tests establish implementation invariants, not model quality. Test real mask behavior and autoregressive boundaries, gradients/frozen weights, checkpoint round-trips, mode restrictions and result recovery where relevant. Test batched semantics against single-example semantics before suggesting batch changes.
- Recommend performance settings only from measured, compatible candidates. Record workload, warm-up, synchronization, precision, instrumentation overhead and memory headroom. Extrapolate runtime from representative phases, including preparation and intermediate generation, rather than only one decode speed.
- In this user's normal workflow, prepare code and let the user run GPU work. Run costly workloads yourself only when authorized for that task. Never claim remote/GPU tests ran when only CPU tests did.

## Preserve evidence and resumption

Follow [measurement-contract.md](references/measurement-contract.md) when designing output schemas. Collect useful evidence with bounded overhead; do not dump every activation or KV tensor by default. Explain each metric's meaning and practical limits.

- Bind resumed results to configuration, data, code, model/tokenizer/checkpoint and environment identities. Refuse incompatible mixtures. Record interrupted attempts and distinguish them from completed observations.
- Append completed answers durably; checkpoint optimizer, cursor and RNG for training where useful. State exactly what restarts: a question, unfinished generation, training updates or an intermediate trace batch. Do not promise token-level resume unless implemented.
- Reuse genuinely identical shared preparation for ablations when authorized, with explicit per-condition and amortized cost accounting. Recompute context after interventions; stale KV states must not preserve the information supposedly removed.
- Save raw answers and benchmark gold/reference evidence. A string appearing in reasoning is not correctness. Keep heuristics labelled as hints; preserve manual decisions and reasons. If asked to read every answer, actually review each requested row and record the review; automated checks or partial inspection do not satisfy that request.
- Supply a human-readable output inventory plus machine-readable sizes/hashes. Update a concise experiment log with command, purpose, completion, measurements, limitations and artifact paths.

## Deliver and interpret

Report what changed, what was tested, what remains untested, how to run it and where files land. Push only when authorized; verify the remote branch after pushing. Do not silently version model caches, large checkpoints or credentials.

Analysis should compare accuracy with latency, token use, truncation and resource costs. Use simple labelled tables and scientific plots with units, sample counts and captions. Distinguish representation geometry from semantic coverage or proof of reasoning. Preserve negative results and confounds. Give concrete next controls before stronger claims.
