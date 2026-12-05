# Measurement contract

Choose fields that answer the current research question. Unsupported measurements are absent or null with an explanation, never fabricated zeros.

| Scope | Relevant records |
|---|---|
| Identity | Run/attempt IDs, timestamps, resolved parameters, source/input versions, software and hardware environment |
| Observation | Stable unit ID, input, assigned condition, raw output, reference or target where applicable |
| Procedure | Actual operations and parameters, randomization, seeds, stage order, limits, stopping and exclusion reasons |
| Quality | Primary outcome, evaluation method, automated hints versus adjudicated decisions, uncertainty and failure categories |
| Time | Explicit start/end boundaries, initialization and warm-up, stage times, total wall time, shared work, analysis/recording overhead |
| Resources | Applicable memory, utilization, energy, storage, network, API or monetary costs; sampling method and gaps |
| State | Progress cursor, artifact/checkpoint identities, recovery state and actual resumption granularity |
| Diagnostics | Bounded selection policy, representation/measurement definition, transformation stages, precision and instrumentation effects |
| Completion | Expected versus completed unique observations, duplicates, missing records, failures and artifact inventory |

Avoid universal schemas tied to one domain. For example, token counts and first-output latency matter for generation systems; throughput and numerical error may matter for simulations. Define the terms before comparing them.

Distinguish component time, user-visible latency and whole-workflow wall time. Concurrent operation times cannot generally be summed to obtain elapsed time. Shared preparation, external services and analysis-only processing need separately visible costs. Resource readings from a controller may not describe child workers or the whole device.

Keep sampling and protocol deviations visible. Do not silently improve results by removing incomplete or difficult observations. Report conditional subset analyses separately from the primary denominator.

A concise log entry records: date/run ID; hypothesis/change; command/settings; versions; expected/completed; principal measurements; evaluation method; limitations; artifact locations.
