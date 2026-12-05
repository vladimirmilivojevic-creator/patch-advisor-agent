# 06 · Audit log

## Problem

When an agent is involved, "who did what, based on what" must be answerable months later.

## Rules

- Every tool call is a row: arguments, the redacted result the model saw, status, duration and how
  many values were redacted.
- `deploy_patch` rows name the approver as the actor.
- Every run keeps the conversation exactly as the model saw it, token usage, the mode (replay, live
  or rules) and an OpenTelemetry trace id.

## Acceptance criteria

- **AC-6.1** Every agent tool call is logged with arguments, redacted result, status, duration and
  redaction count.
- **AC-6.2** `deploy_patch` calls are logged with the approver as the actor.
- **AC-6.3** A run stores the conversation, token usage, mode and a trace id.
