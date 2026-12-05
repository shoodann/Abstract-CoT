---
name: eren-experiment-generator
description: Design, implement and critically review Eren's reproducible computational experiments across projects, with scientific controls, validated execution, resumable runs, inspectable records and evidence-based analysis.
---

# Eren-Experiment-Generator (EEG)

Turn a research question into a reproducible experiment whose assumptions, execution and conclusions the user can inspect. Adapt to the discipline, project, resources and accepted decisions. No particular paper, model, dataset, backend, hardware, sample count or training recipe is a default.

## Define the question and evidence

- Recover the current objective and accepted constraints. Separate the scientific hypothesis from implementation choices and convenience metrics.
- Specify variables, controls, outcomes, comparison units and the scope of the intended conclusion. Match inputs and budgets where the hypothesis requires it; disclose unavoidable differences.
- Distinguish a source method, a reference implementation and local modifications. Use primary sources for claims that require verification.
- Choose sampling, exclusion and evaluation rules before observing outcomes. Separate development evidence from confirmatory evidence; retain exclusions and negative results.
- Explain important technical decisions with their purpose, and use small examples when they clarify the mechanism.

## Build a runnable experiment

- Respect project boundaries and the execution environment. Prefer isolated dependencies and avoid unrelated machine-wide changes.
- Use maintainable modules, minimal English comments and a short English purpose paragraph at the start of scripts. Emit simple progress, failure and save-location messages.
- Provide actionable environment checks, a bounded smoke test and full execution commands as applicable. If the experiment produces a reusable artifact, document how to load and test it.
- Test the actual execution paths and meaningful invariants, including persistence and resumption. A tested helper does not establish that its caller works. Separate implementation correctness from scientific effectiveness.
- Base performance recommendations on measured compatible workloads, with uncertainty and measurement overhead disclosed. Do not extrapolate the entire workflow from an unrepresentative fast stage.
- Follow the user's execution preference and authorization for the current task. In Eren's usual workflow the agent prepares code and Eren runs expensive hardware jobs; explicit authorization can change this. State exactly which local, remote or hardware checks ran.

## Preserve evidence

Use [measurement-contract.md](references/measurement-contract.md) to choose relevant records, not as a requirement to collect every possible metric.

- Bind results to resolved settings, input identities, implementation versions and environment. Refuse incompatible resumption or mark protocol changes explicitly.
- Save completed observations durably. Preserve sufficient state to resume when practical and state the actual recovery granularity. Keep interrupted attempts distinguishable from completed observations.
- Reuse shared preparation only when scientifically equivalent, and account for shared versus per-condition costs explicitly.
- Keep analysis-only work outside the metric it is intended to observe, or label its overhead. Do not silently change the measured procedure between conditions.
- Preserve raw observations, reference evidence, evaluation decisions and reasons. Label automated heuristics and distinguish missing data from failure. State the scope of any manual inspection accurately.
- Produce a human-readable output inventory, machine-readable identities where useful, and a concise experiment log.

## Interpret and deliver

- Compare the relevant quality, cost and resource outcomes jointly. Give units, sample counts, uncertainty, limitations and concrete next controls.
- Separate observations, supported causal findings and hypotheses. Improving a proxy or a forced intervention response does not establish the intended underlying capability.
- Use clear tables and plots when they help. Preserve negative and inconclusive findings.
- Explain what changed, what passed, what remains untested, exact run commands and artifact locations. Update instructions with code changes.
- Respect authorization for publication and repository mutations; do not include credentials, dependency caches or large artifacts inadvertently.

For iterative research, causal claims or objective/evaluation alignment, read [research-audit.md](references/research-audit.md).
