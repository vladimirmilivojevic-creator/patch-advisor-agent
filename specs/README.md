# Specs

Every feature started here, before the code: the problem, the rules, and numbered acceptance
criteria (`AC-x.y`). Each criterion is covered by at least one test marked
`@pytest.mark.ac("AC-x.y")`. `backend/scripts/check_specs.py` runs in CI and fails when a
criterion has no test, or when a test names a criterion that does not exist.

| Spec | What it fixes in place |
|---|---|
| [01 Least-privilege tools](01-least-privilege-tools.md) | What the agent may read, and nothing more |
| [02 Approval gate](02-approval-gate.md) | No deployment without a human approval |
| [03 Redaction](03-redaction.md) | No sensitive data reaches a model |
| [04 Patch plan](04-patch-plan.md) | The structured output and its checks |
| [05 Evals](05-evals.md) | Dataset, baseline, reproducible runs, regression check |
| [06 Audit log](06-audit-log.md) | Every tool call and decision can be traced |

How a change goes: edit the spec (new or changed criteria) → write the failing tests with the
criterion id → implement → `pytest`, `python scripts/check_specs.py`, `python -m app.evals --check`.
