# Research audit across experimental versions

Use when reviewing an evolving project or assessing a causal claim. Apply only relevant checks; this is not a fixed protocol for every experiment.

## History and independence

- Reconstruct which versions changed which mechanisms and distinguish completed evidence from plans, diagnostics and partial runs. Preserve running experiments.
- Verify important aggregates against observation-level records and compatible input identities. State what was actually inspected.
- Data repeatedly used to choose a design is development evidence, even without direct training on it. Use fresh confirmatory evidence for a fixed design.
- Treat selected winners and repeated significance tests as exploratory unless the analysis accounts for selection. Retain sample sizes, effect sizes and relevant paired outcomes.
- Several simultaneous changes rarely identify a unique cause. Separate observations, plausible mechanisms and isolated causal findings.

## Objectives, mechanisms and outcomes

- Check whether the optimized proxy measures the intended outcome. A system may improve the proxy, exploit a shortcut or become sensitive to perturbation without becoming more useful.
- Evaluate preservation of relevant baseline capabilities across major stages. Improvement on one task can conceal regression elsewhere.
- Compare quality-cost frontiers under compatible success criteria and budgets. Less work with much poorer outcomes is not automatically useful efficiency.
- Interpret geometry, entropy, correlation and intermediate representations according to what they measure; do not treat them as automatic evidence of semantic or causal structure.
- Test whether an apparent bottleneck or exclusion leaves indirect information paths, cached state or confounded inputs. Include appropriate null and matched controls.
- Distinguish the actual intervention from the claimed one and identify what remains unchanged or accessible.

## Execution and measurement alignment

- Verify the same scientific procedure is implemented across preparation, optimization, validation and deployment. A unit test in one execution path does not establish parity elsewhere.
- Inspect actual callers, not just the existence of a correct helper. Unsupported behavior should fail clearly or be labelled as a different procedure.
- Ensure measurement boundaries and instrumentation policies match across conditions. Separate shared work, administrative overhead and diagnostic reconstruction from the target metric.
- Verify that saved state and versions are sufficient for the claimed reproducibility or recovery, including meaningful interruption tests.

## Conditional checks for learned or sampled systems

- If optimization depends on samples from a policy or distribution, verify the scoring distribution matches sampling transformations and constraints. Otherwise justify and document the correction.
- Identify every regularizer's reference, direction, support and conditioning. Familiar formula names do not establish unbiasedness or correctness.
- Assess auxiliary rewards and external evaluators for missing context, truncation, shared biases and opportunities for exploitation. Keep primary and auxiliary outcomes separately observable.
- Intermediate diversity, stable losses, more optimizer steps or evaluator agreement do not by themselves establish useful task performance.
