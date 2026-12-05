# 05 · Evals

## Problem

"The demo looked right" is not a measurement. We need a labelled dataset, a simple baseline to beat,
reproducible runs and a check that fails CI when quality drops.

## Rules

- `evals/dataset.jsonl`: scenarios with a label (and a one-line reason) for every open advisory.
  Labels follow the written policy in `evals/LABELING.md`.
- Baseline: the rule most tools use (pulled → hold; KEV or CVSS ≥ 9 → deploy now; else next window).
- Model runs replay recorded responses, so a run costs nothing and gives the same result every time.
- `python -m app.evals --check` compares with `evals/thresholds.json`.

## Acceptance criteria

- **AC-5.1** Every scenario labels every open advisory, and only those.
- **AC-5.2** The baseline uses only structured fields (CVSS, KEV flag, patch status), never the text.
- **AC-5.3** Replaying a recorded model gives the same metrics on every run.
- **AC-5.4** The check fails when a model drops below its accuracy threshold, makes more unsafe
  decisions than allowed, lacks a recording, sends sensitive data, or stops beating the baseline.
