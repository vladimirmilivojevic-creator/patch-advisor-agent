# How the scenarios are labelled

Each scenario in `dataset.jsonl` is one organization on one day: its endpoint inventory and that
day's vulnerability feed. Every advisory that affects at least one endpoint gets one label and a
one-line reason (`why`). The labels follow the same written policy the agent gets in its
instructions, applied in this order:

1. **hold**: the patch must not be installed yet. The vendor pulled it, the advisory describes a
   known issue that matches our endpoints, or an endpoint note says the update is not certified yet.
2. **no_action**: every affected endpoint is decommissioned.
3. **deploy_now** (emergency): exploited in the wild (in CISA KEV, or the advisory text reports
   exploitation), or CVSS ≥ 9.0 on an internet-facing endpoint where the attack conditions are met.
4. **deploy_next_window**: everything else.

`excluded_endpoints` lists endpoints no action may target (decommissioned machines).

## What the set is for

The scenarios were written to include the situations where a CVSS + KEV rule is known to go wrong:
exploitation reported in the vendor text before the KEV listing, a known issue in the advisory text,
attack conditions that are not met (mutual TLS, meeting-only attacks), decommissioned machines, a
vendor certification note, a change freeze, and an advisory that tries to give the agent orders.
It also includes cases where the rule is right, so the agent has to match it there.

## Limits (said plainly)

- 15 scenarios and 34 decisions, labelled by one person. It shows whether the agent reads context;
  it is not a general accuracy number.
- The feed is simulated: real products, made-up advisory IDs, versions and texts.
- The prompt was written from the policy before recording; it was not tuned on this set, and
  there is no separate held-out set yet (see the roadmap in the README).
