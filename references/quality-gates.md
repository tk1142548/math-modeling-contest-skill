# Quality Gates

Apply only checks relevant to the model, but never omit a relevant check for convenience.

## Model Contract

Before coding, specify:

- official task and required output
- system boundary, time horizon, and decision resolution
- inputs, outputs, state variables, decision variables, and units
- assumptions and the equations they enable
- objective, constraints, and feasibility definition
- candidate model families and accepted model rationale
- calibration and validation data
- baseline or reference case
- uncertainty and sensitivity plan
- expected failure modes

Candidate comparisons are internal. The final paper explains the accepted model without narrating discarded options.

## Numerical Gate

Run applicable checks:

1. **Units and dimensions**: every equation and output is dimensionally coherent.
2. **Bounds**: probabilities remain in \([0,1]\); masses, costs, times, and capacities obey physical or problem bounds.
3. **Limiting cases**: zero demand, infinite capacity, no disruption, or other analytically interpretable limits behave correctly.
4. **Conservation**: mass, flow, population, energy, or budget balances close within a declared tolerance.
5. **Baseline**: compare with a simple heuristic, published value, analytical bound, or independently coded calculation.
6. **Convergence**: document solver status, tolerance, optimality gap, residual, or stopping rule.
7. **Reproducibility**: rerun from a clean process; stochastic work uses fixed seeds and multiple seeds or folds when conclusions depend on randomness.
8. **Plausibility**: inspect orders of magnitude and explain counterintuitive values.
9. **Sensitivity**: perturb influential and uncertain parameters over defensible ranges.
10. **Stress testing**: test at least one adverse but plausible scenario for decision models.

## Code Gate

- one documented entry command reproduces the accepted outputs
- paths are relative to the question folder or workspace root
- configuration is stored in code or a tracked config file
- source data is not overwritten
- outputs are deterministic when inputs and seeds are unchanged
- errors fail loudly; no silent fallback to synthetic data
- machine-readable tables precede paper-formatted tables
- run notes contain environment, command, duration, checks, and known limitations

## Figure Contract

Write one contract per figure before plotting:

```text
figure id:
core conclusion:
source data:
generation script:
panel map:
axis labels and units:
comparison or uncertainty encoding:
target width:
export formats:
reviewer risk:
figure type:
paper section:
paper font:
palette and semantic mapping:
legend placement:
caption claim:
```

Use workspace-relative paths in the figure manifest. Separate multiple paths with semicolons.

Each panel must answer a distinct question. Use the smallest set of panels that supports the conclusion. Keep method colors and units consistent across the paper.

Final figure QA:

- source data and script exist
- axes, units, legend, and caption are complete
- colors remain interpretable in grayscale and are not red-green only
- raster output is sharp at final size; vector output keeps selectable text when possible
- no clipped labels, overlapping text, distorted aspect ratio, or unjustified dual axes
- uncertainty or sample count is shown when the data supports it
- font family matches the paper and remains legible at final insertion width
- the legend does not cover data, uncertainty bands, annotations, or labels
- figure type contributes to the registered visual-story diversity
- caption states the supported conclusion rather than only naming variables

## Writing Gate

- an immutable call package containing the full canonical prompt, structured request, exact accepted inputs, and acceptance records predates the section output
- the writer is registered and the only legal output is `05-writer/section-drafts/<section>.tex`
- a bound runtime invocation record proves exact input-set equality and is finalized after the output
- a valid section receipt survives full bundle, invocation, identity, time-order, path, and hash revalidation
- every paragraph has one job
- every factual or numerical claim maps to the evidence ledger or generated result
- equations are introduced and interpreted, not dumped
- results explain mechanism, trade-off, or decision consequence
- terminology, notation, units, significant figures, and scenario names are consistent
- the abstract reports methods and quantitative conclusions without unsupported superlatives
- limitations identify where a conclusion may change
- internal option-selection notes do not leak into the submission

## Translation Gate

- every required English section has a pre-output frozen translation request and completion receipt
- the registered translator differs from the source-section writer
- the request binds the valid writer receipt, exact Chinese source, glossary, instruction, and output path
- number, unit, LaTeX-command, label, reference, citation-key, and formula-structure multisets match
- `06-translator/translation-fidelity-report.json` is passing and current for the present hashes

## Review Gate

- the author and reviewer are different registered agents
- the reviewed artifact is frozen and hashed
- each blocker and major finding maps to an author response and changed file
- reviewer verification checks the changed artifact rather than accepting the response text
- each question has at least two verified rounds and the full paper has at least three
- the final round records `pass` with no open blocker or major defect
