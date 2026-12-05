# 03 · Redaction

## Problem

Endpoint notes and tickets contain what people type: passwords, tokens, emails. None of it may
reach a model provider.

## Rules

- Every tool result passes the Redactor before it enters the conversation.
- Placeholders keep meaning without the value: `[EMAIL_3f2a91]`. The same value always maps to the
  same placeholder, so recorded runs stay reproducible.
- A guard in front of the model scans the whole request again and fails closed.

## Acceptance criteria

- **AC-3.1** Emails, IPv4 addresses, password / token / API key values, AWS access keys and private
  keys are replaced with placeholders.
- **AC-3.2** Placeholders are stable for the same value, and redacting twice changes nothing.
- **AC-3.3** Version numbers such as `156.0.7778.140` are not treated as IP addresses.
- **AC-3.4** The guard blocks a model request that still contains sensitive data, before the call.
- **AC-3.5** The recorded conversations used by the demo and CI contain no sensitive values.
