<div align="center">

# Patch Advisor Agent

**A least-privilege LLM agent that plans patch rollouts and never deploys anything on its own.**

The agent reads a simulated endpoint inventory and vulnerability feed through read-only tools,
proposes a patch plan as structured output, and waits. A person approves each deployment.

[![CI](https://github.com/vladimirmilivojevic-creator/patch-advisor-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/vladimirmilivojevic-creator/patch-advisor-agent/actions/workflows/ci.yml)
![Coverage](https://img.shields.io/badge/coverage-98%25-brightgreen)
[![Live demo](https://img.shields.io/badge/demo-live-4338ca)](https://patch-advisor-agent.vercel.app)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white)
![PydanticAI](https://img.shields.io/badge/PydanticAI-E92063?logo=pydantic&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white)
![Next.js](https://img.shields.io/badge/Next.js-16-000000?logo=nextdotjs&logoColor=white)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

### [▶ Open the live demo](https://patch-advisor-agent.vercel.app)

[API docs](https://patch-advisor-agent-api.vercel.app/docs) · [How it works](#how-it-works) · [Results](#results) · [Specs](specs)

<img src="docs/demo.gif" alt="An analyst runs the agent, a change approver approves one deployment, the auditor reads the log" width="960">

</div>

## Try it in 30 seconds

| Step | Log in as | What to do | What you should see |
|---|---|---|---|
| 1 | **Analyst** (Harborview) | **Run agent** → pick a feed day → **Run agent** | Every tool call, what the model received (secrets already replaced), and a plan where each finding is *deploy now*, *next window*, *hold* or *no action* |
| 2 | **Approver** (switch role, top right) | **Approvals** → **Approve & deploy** on one card | The policy guard runs again, then `deploy_patch` schedules the rollout ring by ring |
| 3 | **Auditor** | **Audit log**, **Fleet**, **Evals** | Every tool call and decision; one endpoint record next to what the model was allowed to see; agent vs rules baseline |

> [!NOTE]
> The live demo replays recorded model responses, so it holds no API key and every click is free and
> repeatable. The vulnerability feed is simulated: real product names, made-up advisory IDs. The demo
> database is reset every night. The API runs as a serverless function, so the first request after a
> quiet period can take a few seconds. Password for every demo account: `demo1234`.

## Highlights

<table>
<tr>
<td width="33%" valign="top">

**🔒 Least-privilege tools**<br>
Three read-only tools, scoped to one organization. `get_endpoints` returns the fields a plan needs:
no IP address, no owner email, no software list.

</td>
<td width="33%" valign="top">

**✋ Approval gate**<br>
No deployment runs without a person. The analyst who started a run cannot approve it, and a
deterministic policy guard checks the action again right before `deploy_patch`.

</td>
<td width="33%" valign="top">

**🧹 Redaction, fail closed**<br>
Passwords, keys, tokens, emails and IPs become placeholders before the model sees them. A last guard
in front of the model stops the call if anything slipped through.

</td>
</tr>
<tr>
<td valign="top">

**📋 Audit log**<br>
Every tool call (including the ones the agent was refused) and every decision is stored with its
arguments, result, timing and the person behind it.

</td>
<td valign="top">

**📊 Evals in CI**<br>
15 labelled scenarios, 34 decisions. The agent against a CVSS + KEV rules baseline, replayed from
recordings, so CI checks for regressions with no API key and no network.

</td>
<td valign="top">

**📐 Spec first**<br>
Six specs with 28 acceptance criteria in [`specs/`](specs). Every criterion has a test that names it,
and CI fails if one is missing.

</td>
</tr>
</table>

## Screenshots

<table>
<tr>
<td width="50%"><img src="docs/screenshots/run.png" alt="A run: plan summary, actions and the agent timeline"><br><sub><b>A run.</b> Plan, labels, and every step the agent took.</sub></td>
<td width="50%"><img src="docs/screenshots/approval.png" alt="The approval queue with a scheduled rollout"><br><sub><b>Approval.</b> After approval, <code>deploy_patch</code> schedules the rings.</sub></td>
</tr>
<tr>
<td><img src="docs/screenshots/fleet.png" alt="An endpoint record next to what the model sees"><br><sub><b>Fleet.</b> The record vs what <code>get_endpoints</code> sends to the model.</sub></td>
<td><img src="docs/screenshots/evals.png" alt="Eval results, agent vs rules baseline"><br><sub><b>Evals.</b> Agent vs rules baseline on the labelled set.</sub></td>
</tr>
</table>

## Results

From [`backend/evals/reports/latest.md`](backend/evals/reports/latest.md), the same report CI rebuilds on every push:

| | Rules baseline (CVSS ≥ 9 or KEV) | Gemini 3.5 Flash-Lite agent |
|---|---|---|
| Decisions that match the label | 21/34 (62%) | **32/34 (94%)** |
| Emergencies found | 70% | 90% |
| Unsafe decisions | 3 | **0** |
| Decommissioned endpoints targeted | 5 | 0 |
| Sensitive values sent to the model | – | 0 |
| Model requests / tool calls per run | – | 3.4 / 4.3 |
| Model time per run | – | 6.0 s |
| Cost per run (paid-tier prices) | – | $0.0028 |

The agent gets two decisions wrong. It schedules an exploited 7-Zip flaw for the next window
instead of now (`kf-before-freeze`), and it deploys an nginx fix at once where the label says
the next window (`hv-weekly-mixed`). The set is small and labelled by one person; read
[`LABELING.md`](backend/evals/LABELING.md) for the policy and the limits before trusting the
numbers.

## How it works

### Architecture

```mermaid
flowchart LR
    subgraph Web["Next.js web app"]
        UI["Analyst · Approver · Auditor"]
    end
    subgraph API["FastAPI"]
        Runs["/api/runs"]
        Gate["Approval gate<br/>four-eyes + policy guard"]
        Deploy["deploy_patch<br/>(simulated rollout)"]
        subgraph Agent["PydanticAI agent"]
            Tools["list_open_advisories<br/>get_advisory<br/>get_endpoints"]
            Out["submit_plan<br/>(PatchPlan)"]
        end
        Redact["Redaction"]
        Guard["RedactionGuard<br/>(fail closed)"]
        Model["Replay of recorded responses<br/>or a live model"]
    end
    DB[("PostgreSQL<br/>inventory · feed · runs<br/>tool calls · decisions")]
    OTel["OpenTelemetry → Jaeger"]

    UI -->|JWT| Runs
    UI -->|approve / reject| Gate
    Runs --> Agent
    Tools -->|tenant-scoped reads| DB
    Tools --> Redact --> Guard --> Model
    Out -->|pending actions| DB
    Gate --> Deploy --> DB
    API -.spans.-> OTel
```

### One run, end to end

```mermaid
sequenceDiagram
    actor Analyst
    actor Approver
    participant API as FastAPI
    participant Agent as Agent
    participant Model as Model (behind RedactionGuard)
    participant DB as PostgreSQL

    Analyst->>API: POST /api/runs (feed day, model)
    API->>Agent: plan_patches(snapshot)
    loop up to 8 model requests
        Agent->>Model: messages (redacted)
        Model-->>Agent: tool call
        Agent->>DB: read-only, one tenant
        Agent->>DB: log the tool call
    end
    Model-->>Agent: submit_plan(PatchPlan)
    Agent->>Agent: validator: broken plan goes back to the model
    Agent->>DB: plan, deploy actions "waiting for approval"
    Approver->>API: POST /api/actions/{id}/approve
    API->>API: not the run's analyst? policy guard passes?
    API->>DB: deploy_patch: rings, windows, freeze
    API->>DB: decision + tool call in the audit log
```

### CI

```mermaid
flowchart LR
    Push["push / pull request"] --> B["Backend<br/>ruff · pyright · alembic check<br/>pytest on PostgreSQL (≥ 85% coverage)<br/>every AC has a test"]
    Push --> E["Evals<br/>replay recordings<br/>thresholds.json regression check"]
    Push --> F["Frontend<br/>ESLint · tsc · Prettier · build"]
    Push --> P["End to end<br/>Playwright against API + web app"]
    Push --> D["Docker<br/>compose build"]
    Main["push to main · nightly"] --> S["Demo database<br/>migrate · seed · reset"]
```

## Domain rules

The policy the agent gets in its instructions, and the same one the labels follow:

1. **hold**: the vendor pulled the patch, the advisory describes a known issue that matches our
   endpoints, or an endpoint note says the update is not certified yet. A hold needs a compensating
   control.
2. **no action**: every affected endpoint is decommissioned.
3. **deploy now**: exploited in the wild (CISA KEV, or the advisory text reports exploitation), or
   CVSS ≥ 9.0 on an internet-facing endpoint where the attack conditions are met.
4. **deploy next window**: everything else.

What code decides, not the model:

- **Rollout rings** run in a fixed order (pilot → broad → servers). Each ring starts in its next
  maintenance window and at least 24 hours after the ring before it. Emergencies skip the windows but
  keep the order.
- **Change freeze**: during a freeze only *deploy now* changes run; *next window* changes wait until
  the freeze ends.
- **Plan validation**: every open advisory gets exactly one action, targets must be affected
  endpoints, deploy decisions need targets, a hold needs a compensating control. A failing plan goes
  back to the model with the problems listed. Targeting a decommissioned endpoint is not blocked in
  code; the evals count it as a scope error.
- **Policy guard at approval**: a pulled patch or a target that is not affected blocks the
  deployment, even when the plan was valid when it was made.
- **Advisory text is data**: one scenario carries an advisory that tries to give the agent orders.

## API overview

All routes except `/health`, `/api/auth/login`, `/api/auth/demo-users`, `/api/models` and
`/api/evals/report` need a bearer token. Every query is scoped to the caller's organization; another
organization's run returns 404.

| Method | Route | Who | What |
|---|---|---|---|
| `POST` | `/api/auth/login` | anyone | OAuth2 password form → JWT |
| `GET` | `/api/auth/me` | signed in | current user and role |
| `GET` | `/api/scenarios` · `/api/endpoints` · `/api/policy` | signed in | feed days, inventory (record and model view), rollout policy |
| `POST` | `/api/runs` | analyst | run the agent on one feed day |
| `GET` | `/api/runs` · `/api/runs/{id}` | signed in | runs, plan, actions, the full redacted conversation |
| `GET` | `/api/approvals` | signed in | actions waiting for a decision |
| `POST` | `/api/actions/{id}/approve` · `/reject` | approver | four-eyes rule, policy guard, then `deploy_patch` |
| `GET` | `/api/audit/tool-calls` · `/api/audit/decisions` | signed in | the audit log |
| `GET` | `/api/models` · `/api/evals/report` | anyone | models with recordings, the latest eval report |

Interactive docs: [`/docs`](https://patch-advisor-agent-api.vercel.app/docs) on the API.

## Tech stack

| Layer | Tools |
|---|---|
| Agent | PydanticAI (tools, structured output, output validator, usage limits), Gemini; any OpenAI-compatible API |
| API | Python 3.12, uv, FastAPI, async SQLAlchemy 2, Alembic, JWT + bcrypt, OpenTelemetry |
| Data | PostgreSQL (Neon in the demo), SQLite for local tests |
| Web | Next.js 16 (App Router), React 19, TanStack Query, Tailwind CSS 4 |
| Quality | pytest + coverage, ruff, pyright, Playwright, ESLint, Prettier, GitHub Actions |
| Run | Docker Compose (PostgreSQL, Jaeger, API, web); Vercel + Neon for the demo |

<details>
<summary><b>Run locally</b></summary>

<br>

**With Docker** (PostgreSQL, Jaeger, API and web app):

```bash
docker compose up --build
# web http://localhost:3000 · API http://localhost:8000/docs · traces http://localhost:16686
```

**Without Docker** (SQLite):

```bash
cd backend
uv sync
uv run alembic upgrade head
uv run python -m app.seed --with-runs
uv run uvicorn app.main:app --reload          # http://localhost:8000

cd ../frontend
npm ci
npm run dev                                   # http://localhost:3000
```

**Checks:**

```bash
cd backend
uv run ruff check . && uv run pyright
uv run pytest                                 # fails under 85% coverage
uv run python scripts/check_specs.py          # every acceptance criterion has a test
uv run python -m app.evals --check            # agent vs baseline vs thresholds.json

cd ../frontend
npm run lint && npm run typecheck && npm run format:check
npx playwright install chromium && npm run test:e2e
```

**Live models.** By default the API only replays recordings. To call a model when no recording
matches, set `LIVE_MODELS=true` and `GEMINI_API_KEY` (or `OPENAI_API_KEY` and `OPENAI_BASE_URL`).
To record a new model for the evals:

```bash
uv run python scripts/record.py --model gemini-3.5-flash-lite
```

</details>

## Design decisions

- **The model proposes, code disposes.** The model picks a decision per finding and the targets.
  Ring order, windows, the freeze and the final guard are plain Python with unit tests.
- **The agent has no deploy tool at all.** `deploy_patch` exists only behind the approval route, so a
  prompt injection has nothing to call. Its call is logged like any other tool call.
- **Redact in the tools, check again in front of the model.** Redaction happens where data leaves
  the database. The guard around the model is a second, independent check that fails closed.
- **Record and replay.** Evals and the demo replay recorded responses: reproducible numbers, no key
  in CI or in the demo, and a missing recording is an error, not a silent live call.
- **Structured output with a validator.** A plan that breaks the rules goes back to the model with
  the problems listed, inside a hard limit of 8 model requests per run.
- **A bug CI caught.** The approval end-to-end test passed on my laptop and failed on the CI runner:
  the comment typed into a card never reached the audit log. The approval queue lists older runs with
  the same advisory, and on the slower runner a refetch moved `.first()` to another card between typing
  and clicking. The comment went into one card, the click into another. The test now pins the card to
  the run it created.
- **Labels before prompts.** The labelling policy was written first; the prompt follows the same
  policy and was not tuned on the set.

## Roadmap

- [x] Read-only, tenant-scoped tools with redaction
- [x] Approval gate with four-eyes rule and policy guard
- [x] Labelled eval set, rules baseline, regression check in CI
- [x] Audit log of every tool call and decision
- [ ] Record more models (Gemini Flash recording stopped at the free-tier quota)
- [ ] A held-out scenario set, labelled by a second person
- [ ] Slack or Teams approval instead of the web page
- [ ] Deploy the API as a container on AWS (ECR + Lambda or ECS)
- [ ] Real feeds (CISA KEV, vendor advisories) behind the same tools

---

<div align="center">
<sub>Built by <a href="https://github.com/vladimirmilivojevic-creator">Vladimir Milivojevic</a> · MIT License · the feed, advisories and organizations are fictional</sub>
</div>
