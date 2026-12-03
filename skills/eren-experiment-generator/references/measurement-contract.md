# Measurement contract

Adapt names to the project; retain the distinctions below. Missing or unsupported metrics are null with an explanation, never fabricated zeros.

| Scope | Useful evidence |
|---|---|
| Run identity | UTC timestamps, run/attempt IDs, exact resolved config, code/source hash, immutable model/data revisions, tokenizer and checkpoint identities, package versions, hardware/backend/precision |
| Example | Stable sample ID and question; benchmark gold and reference solution if available; condition, role, actual prompts or recoverable prompt IDs, decoding parameters and seeds |
| Generation | Complete raw text and token IDs, intermediate messages where relevant, actual input/generated counts, stage-wise budgets, stop/EOS versus length, forced transitions or inserted delimiters |
| Latency | Model load and warm-up separately; prefill/first token timing with precise boundaries; answer TTFT versus intermediate-reasoning TTFT; generation, shared preparation and end-to-end time; synchronization and instrumentation overhead |
| Training | Phase, sample/update cursor, loss components and denominators, gradient norm/nonfinite status, trainable parameter groups, actual/effective batch, optimizer/scheduler state, reproducible checkpoint/RNG state |
| Resources | CUDA allocated/reserved/peaks separately from device-wide VRAM; timestamped utilization, memory, power and temperature when supported; sampling interval and instrumentation gaps |
| Diagnostics | Fixed bounded sample policy; layer/position identities, predictor-state versus token-embedding distinction, dtype and transform stage. Store enough vectors for the accepted geometry question without unbounded full-KV archives |
| Review | Human decision, reason, answer/reference identity; separate parser hints and heuristic labels; missing reference is not an incorrect answer |
| Completion | Expected keys versus saved unique keys, duplicates/missing/error records, partial/final marker, output inventory with sizes and hashes |

Timing conventions must describe whether tokenization, host/device transfer, prefill, forced transitions, cache replay and diagnostic CPU copies are included. For agent graphs, retain role-level times and shared work so parallel wall time is not confused with summed compute time. Do not call a hybrid multi-copy deployment pure-backend performance.

Keep the initial dataset/sampling protocol and protocol deviations visible. Preserve the full denominator for primary accuracy; show completed-only or budget-censored analyses separately. Record the practical effect of caps without claiming what the model would have answered with more tokens.

A concise log entry uses: date/run ID; hypothesis/change; command/config; revisions; expected/completed; time/token/resources; review method/results; limitations; artifact locations.
