# Morning Brief Implementation Plan

Spec: ../specs/2026-12-10-morning-brief-design.md
User chose fixed city and every day08:00 Beijing. Implement in current checkout preserving authorized dirty work; no commit, push, IM or deployment.

1. RED/GREEN tests: owned settings/brief snapshots, weather degradation, deadline filters, plans, dedup, schedule isolation and stale-day skip.
2. DAL settings/briefs + service + authenticated API; structured schedule kind and dedicated background switch; owner/RLS metadata.
3. Tools/chat, panel/settings/candidate selector/history/manual generation and schedule confirmation card; docs/contracts/golden.
4. Focused tests and full suite/golden/harness, independent review and fixes, restart and fictional smoke.

Review focus: ownership, city ID validation/no arbitrary coords, duplicate generation and snapshots, midnight/stale automatic tasks, weather failure, hidden activation of old reminders, UI owner races and persistent source verification.

Ledger:
- Ruling: automatic activation uses the existing in-product schedule confirmation card because the conversation does not expose a trusted browser account identifier. Cost: one explicit enable click from the user's own session.

- Backend TDD: missing service RED, ownership/weather/snapshot/cron tests GREEN. Frontend harness fixed city/manual/history/proposal flow GREEN.
- Fresh independent review completed. Important source privacy, singleton duplicate schedules, database conflict recovery, midnight evidence, morning station-only delivery, and stale claims addressed; reproduced privacy/duplicate/external/midnight defects RED then GREEN in test_morning.py, plus conflict recovery/stranded claim coverage. UI stale city candidate fixed as an input/race correctness issue with regression harness.
- Ruling: authenticated direct schedule API writes retain the existing explicit user-action semantics. Model tools only propose; the new morning panel uses a confirmation card. Cost: direct API clients can explicitly save without the UI card, as before.
- Background MORNING_BRIEFS_ENABLED=1 enabled locally; full PROACTIVE switch and existing reminder permissions unchanged. This allows only the morning category in addition to already-enabled daily reports; no per-user task silently created.

- Live public-provider check found name=太原,山西省 returns no results; name=太原 returns several provinces. Added combined-query-empty fallback plus strict normalized-region filter; tests/test_weather.py reproduces RED→GREEN. This also corrects existing weather requests that specify a province.
- Full suite caught raw SQL index predicate outside DAL. Moved predicate to app.data_access.morning; test_no_direct_db_access and focused morning/weather checks PASS (148).

- Boundary self-check: changing another existing task to morning could trigger the unique index and then read expired ORM attributes in an aborted transaction. Captured the kind before flush; reproducer test_existing_other_task_cannot_be_converted_to_duplicate_morning RED→GREEN. Targeted morning/schedule/tool/DAL checks pass; final full run in progress.
- Live synthetic acceptance PASS: saved verified 太原/山西 (official place ID), real weather with data time/source, fictional due task, saved/read snapshot, web-only daily08:00 proposal without silently activating a task, real model morning-tool routing. Last server restart loaded final patch.

- COMPLETE: final pytest 1800 passed, 112 skipped (125.01s). Golden rules 45/45, safety22/22; hybrid45/45 + routing probes; harness golden and proactive memory smoke PASS. Frontend morning UI harness PASS; actual public Taiyuan weather + real model + fictional todo acceptance PASS. Service running at http://127.0.0.1:8787 with final implementation. No per-user automatic schedule created without in-product confirmation; no commits, push or deployment.
