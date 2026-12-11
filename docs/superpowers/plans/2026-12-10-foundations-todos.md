# Foundations and Todos Implementation Plan

> Inline execution with superpowers:executing-plans; preserve current local changes. User explicitly selected confirm-before-worklog linkage.

**Goal:** 时间不猜、执行结果可核对、待办可管理并关联日报。
**Spec:** ../specs/2026-12-10-foundations-todos-design.md
**Architecture:** shared time resolver + owner-scoped todo DAL/services + factual execution receipts + existing tool/chat adapters and local UI.
**Tech Stack:** Python, datetime/zoneinfo, SQLAlchemy, FastAPI, native JS.

## Global Constraints
No IM integration/deployment; Asia/Shanghai default; missing clock clarified; no implicit next-day rollover; completion→worklog requires explicit confirmation.

## Review Focus
Midnight/year/week boundaries; ambiguous/past/DST times; wrong model date; cross-user access; stale concurrent writes; duplicate completions/linking; unknown network writes not called failure or success.

### Task 1: Shared time review
- [x] Add failing table-driven parser and schedule-date mismatch tests.
- [x] Implement app/time_resolution.py and apply schedule chat time review.
- [x] Verify focused tests and preserve direct API validation.

### Task 2: Todos and worklog linkage
- [x] Test CRUD, deadlines, isolation, version conflicts, completion and confirmed/idempotent worklog link.
- [x] Add app/data_access/todos.py and app/todos service/API/tools/chat.
- [x] Register private metadata and tool contracts.

### Task 3: Capabilities, factual receipts and UI
- [x] Test configuration-dependent capabilities and all execution outcome classes.
- [x] Add capability/status service and transcript receipts, todos panel, explicit worklog-link cards.
- [x] Run frontend harness, all pytest/golden gates and independent review; restart and test synthetic local workflows.

## Ledger
- Work in current checkout to retain active local app and prior user-requested edits; no commits, pushes or deployment.
- User chose asking before adding completed todos to work records.

- Task 1: time tests observed RED (missing module, wrong model date, latest clarification, conflicting evidence, explicit year/offset), then GREEN. Schedule tests: 112 passed (native Chrome covered by full suite).
- Task 2: todo lifecycle/ownership/CAS/atomic rollback/explicit confirmation/retry tests observed RED then GREEN. Added UI harness and golden lifecycle cases.
- Task 3: runtime capability/receipt tests observed RED then GREEN. Full pre-final suite 1776 passed, 104 skipped; rules and hybrid golden 44/44; harness golden and proactive memory smoke PASS. Final full suite rerun after narrow redraft-receipt correction pending final entry.
- Independent review: first reviewer unavailable (usage limit); fresh fallback reviewer completed read-only review. Accepted Important findings fixed with reproducing tests: stale/multi-option/midnight/foreign-zone time evidence; contradictory clocks/year/offset; relative-time retry idempotency; skipped/decided schedule receipts; malformed model args, invalid timezone and pending checkpoint checks. Tests/test_time_resolution.py, test_todos.py, test_execution_status.py reproduce these. No owner-isolation or transaction blocker found.
- Ruling: Confirming worklog linkage is done through the existing top-level todo panel, with a separate explicit confirmation step; chat directs the user to that decision. This keeps approval outside model arguments. Cost: one extra navigation step after chat completion.
- Ruling: Reopening starts a new completion cycle and preserves earlier confirmed work records; a later completion may be separately confirmed again. Cost: users should correct an earlier work record in the work panel if the original completion was mistaken.
- Final: minor (deferred): todo operation-history panel shows timestamps and versions; action keys are persisted and exposed by API but not yet translated/displayed in that panel.
- Live synthetic smoke: fresh session, fictional 纸飞机小队/折三只纸飞机; actual configured model selected and created deadline, completed without recording work, explicit confirmation created one work entry, duplicate confirmation kept one entry; capability question returned actual limits. PASS.

- Final verification: full pytest 1777 passed, 104 skipped; rules golden 44/44 with safety 22/22 and unchanged 100% mock baseline; hybrid golden 44/44 and routing probes PASS; frontend todo/worklog harness PASS; final local health/page/modules/authenticated endpoints PASS. Service restarted at http://127.0.0.1:8787. No push or deployment.
