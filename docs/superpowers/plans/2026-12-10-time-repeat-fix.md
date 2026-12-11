# Repeated tomorrow parsing bugfix

User screenshot request: 给我记一条明天的待办事项，明天早晨9点去上班。 Followup: 明天嘛，明天的待办，你自己不知道日期吗？

Root cause: resolve_time counted raw date/clock occurrences instead of distinct meanings, merge_time_evidence marked repeated dates as ambiguous, and period vocabulary missed早晨/清晨/早间. Original live running service reproducedneeds_input for exact first utterance.

Fix: normalize morning synonyms, deduplicate equivalent anchored dates and clocks before detecting actual conflicting times, preserve original date anchor and clock through followup. Model selection, permissions and risk gates unchanged.

RED evidence:9 regression tests failed (duplicates, synonyms, equivalence, persisted pending recovery); distinct-time refusal cases stayed passing. GREEN after implementation; HTTP conversation integration test added. Existing parser/todo/schedule focused tests and golden screenshot regression are required. One fresh focused review requested; full gates/restart/live old-thread recovery before final claim.


- Fresh focused review caught potential over-deduplication of independent09:00 vs afternoon9, offset-aware timestamps with different instants/seconds, explicit24h precision loss and unresolved ambiguity sentinel. Six reproducing tests observed RED then GREEN. Explicit24h tokens no longer inherit unrelated periods; aware instants compared exactly; unresolved ambiguity cannot become implicit today; latest corrections can still resolve it.
- Live reproduction found a third root cause in pending workflow: a date complaint could be selected as assistant.status or todo.list on its single-turn surface and discard pending context. Regressions reproduced both; selected read tools are now contextual suggestions when a todo is pending. The existing extractor judges continuation vs explicit switch, with a precise instruction to return unrelated for explicit list/status/topic changes. Original selected read operation is executed only after unrelated; no keyword routing or new write permission introduced. HTTP tests protect explicit list/status switch from executing a pending write.
- Actual model smoke PASS: exact screenshot original one-turn creates tomorrow09:00 Beijing; separate fresh test account with reconstructed legacy pending state recovers from exact followup. No user's existing data touched. Service restarted with final parser and context adapter.
- Focused parser/todo/schedule tests PASS, final whole-suite/golden gates pending final entry.

- COMPLETE: final full pytest1831 passed,112 skipped; rules/hybrid golden46/46 (safety22/22), harness golden PASS. Real configured model exact screenshot request saved tomorrow09:00 in one turn; legacy-pending followup restored successfully in a separate synthetic account. Final local service running with parser and pending-context fix; user records were not auto-created or modified. No commits, push or deployment.
