# 01 · Least-privilege tools

## Problem

An LLM agent with broad tools is one prompt injection away from doing damage. Patch planning only
needs to *read*: which advisories apply, what the vendor says, what the endpoints look like.

## Rules

- The agent gets read-only tools. Nothing it can call changes state.
- Tenant scope comes from the logged-in user, never from the model. The tools see a snapshot of one
  organization and one day's feed; there is no parameter to name another tenant.
- Tools return only what a decision needs (data minimisation). IP addresses and owner emails are
  never sent.

## Acceptance criteria

- **AC-1.1** The agent has exactly three tools: `list_open_advisories`, `get_advisory`,
  `get_endpoints`. None of them writes, and there is no deployment tool in the agent.
- **AC-1.2** Users only see their own organization: another tenant's scenarios, runs and actions
  return 404.
- **AC-1.3** Endpoint data sent to the model has no IP address and no owner email.
- **AC-1.4** Unknown ids from the model are refused with a retry message and logged as an error.
- **AC-1.5** One run makes at most `MODEL_REQUEST_LIMIT` model requests.
