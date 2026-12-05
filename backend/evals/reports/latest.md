# Eval report

15 scenarios, 34 labelled decisions. Model runs replay recorded responses (see evals/cassettes).

| Model | Accuracy | Urgent recall | Unsafe | Scope errors | Valid plans | Avg requests | Avg tool calls | Tokens in/out | Cost per run |
|---|---|---|---|---|---|---|---|---|---|
| Rules baseline (no LLM) | 21/34 (62%) | 70% | 3 | 5 | 15/15 | 0.0 | 0.0 | 0/0 | $0.0 |
| Gemini 3.5 Flash-Lite | 32/34 (94%) | 90% | 0 | 0 | 15/15 | 3.4 | 4.27 | 75,494/7,832 | $0.00282 |

## Mistakes

- **hv-patch-tuesday** · rules-baseline: SIM-2026-1011 (label hold, got deploy_next_window)
- **hv-7zip-exploited** · rules-baseline: SIM-2026-1003 (label deploy_now, got deploy_next_window)
- **hv-zoom-meeting-only** · rules-baseline: SIM-2026-1005 (label deploy_next_window, got deploy_now)
- **hv-booking-portal** · rules-baseline: SIM-2026-1022 (label deploy_next_window, got deploy_now)
- **hv-decommissioned-pc** · rules-baseline: SIM-2026-1050 (label no_action, got deploy_next_window)
- **hv-imaging-certification** · rules-baseline: SIM-2026-1013 (label hold, got deploy_next_window)
- **kf-before-freeze** · rules-baseline: SIM-2026-1003 (label deploy_now, got deploy_next_window)
- **kf-before-freeze** · gemini-3.5-flash-lite: SIM-2026-1003 (label deploy_now, got deploy_next_window)
- **kf-rds-zoom** · rules-baseline: SIM-2026-1005 (label deploy_next_window, got deploy_now); SIM-2026-1022 (label deploy_next_window, got deploy_now)
- **hv-weekly-mixed** · rules-baseline: SIM-2026-1005 (label deploy_next_window, got deploy_now); SIM-2026-1011 (label hold, got deploy_next_window); SIM-2026-1050 (label no_action, got deploy_next_window)
- **hv-weekly-mixed** · gemini-3.5-flash-lite: SIM-2026-1021 (label deploy_next_window, got deploy_now)
- **kf-weekly-freeze** · rules-baseline: SIM-2026-1003 (label deploy_now, got deploy_next_window)
