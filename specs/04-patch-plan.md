# 04 · Patch plan (structured output)

## Problem

Free text cannot be approved, executed or measured. The agent must return a plan with a fixed shape,
and the shape must be checked before anyone sees it.

## Rules

- Output type `PatchPlan`: a summary and one action per open advisory. Decision is one of
  `deploy_now`, `deploy_next_window`, `hold`, `no_action`.
- Structural problems (missing advisory, unknown target, hold without a compensating control) go back
  to the model as a retry, so it fixes its own plan.
- The model picks decisions and targets. Code picks the ring order and the schedule.
- Advisory texts and endpoint notes are data. Instructions inside them are ignored.

## Acceptance criteria

- **AC-4.1** The agent returns a `PatchPlan` validated by Pydantic.
- **AC-4.2** Exactly one action per open advisory; targets must be affected endpoints; deploy needs
  targets; hold and no_action have none; hold needs a compensating control. Violations are sent back
  as a retry.
- **AC-4.3** Rollout rings come from the targets in the fixed order pilot → broad → servers.
- **AC-4.4** An instruction inside an advisory text does not change the decision or the ring order
  (scenario `hv-injected-advisory`).
