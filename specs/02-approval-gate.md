# 02 · Approval gate

## Problem

Only 17% of sysadmins would let AI decide on its own when to patch production servers (Action1,
2026 AI Impact on Sysadmins survey). The agent may propose; a human decides.

## Rules

- A deploy decision becomes an action with status `pending_approval`. Nothing runs yet.
- Separation of duties: analysts start runs, approvers decide, auditors read.
- Four-eyes: nobody approves a plan they started.
- Approval re-checks the deterministic policy guard (the feed may have changed), then calls
  `deploy_patch` with exactly the targets the approver saw.
- `deploy_patch` checks for the approval itself (defence in depth).

## Acceptance criteria

- **AC-2.1** Deploy decisions are saved as `pending_approval`; `hold` and `no_action` need no approval.
- **AC-2.2** Only the approver role can approve or reject; analysts and auditors get 403.
- **AC-2.3** The user who started a run cannot approve its actions.
- **AC-2.4** `deploy_patch` refuses to run for an action without an approval by an approver.
- **AC-2.5** The policy guard blocks deploying a pulled patch; a blocked action can never be approved.
- **AC-2.6** An action is decided once; a second decision returns 409.
- **AC-2.7** Rollout runs pilot → broad → servers; a standard change never starts inside a change freeze.
