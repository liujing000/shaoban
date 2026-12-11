# Workspace UI Implementation Plan

Use writing-plans / executing-plans; user approved recommended warm visual + workbench layout. Current checkout preserves prior authorized work.

1. Verify existing markup/controller contracts; build a thin embedded page surface and sidebar/content/today layout. Preserve element IDs and tested feature controllers.
2. Add owner-scoped read-only fixed-city weather endpoint and actual-data dashboard; RED→GREEN tests for routing/async ownership and weather identity.
3. Add warm responsive CSS and update welcome/chat presentation. Desktop and mobile native Chrome harness visual QA. Never use fake activity or arbitrary weather numbers.
4. Existing module regressions + full pytest/golden, fresh review and verified fixes, browser preview if Chrome host is accessible. No commits/push/deploy.

Review focus: native custom element lifecycle/close cancellation, async result visibility across pages, account/session leakage and stale responses, mobile menu focus/inert/overflow, submit/loading state, existing confirmation cards and draft flows, actual weather time/source.


Ledger:
- Implemented embedded workspace-panel elements preserving existing controller IDs and open/close contract; new warm three-column shell and local CSS. Right rail queries only owned read APIs and existing fixed-city weather tool; no automatic brief creation or model calls.
- RED→GREEN: current-owner weather read endpoint, page open/close and input focus, stale owner and session-expiry suppression, independent weather requests.
- Native Chrome software regression (synthetic local APIs, isolated temporary profiles): desktop1440 and actual390px iframe viewport, embedded morning/todo/worklog pages, mobile menu/profile focus, no horizontal overflow, composer reachable, real JS async chat/memory return visibility. Browser's macOS window minimum500px required a390px iframe fixture; this is a test fixture adjustment, not a product layout rule.
- CUA Chrome host unavailable; no live browser tab was operated. Native Chrome tests generated desktop/mobile screenshots under /private/tmp for visual QA. Preview data is synthetic and never inserted into the user's account.
- Fresh read-only review found three Important UI regressions. Reproducing tests observed failures for mobile profile/nav overlap, weather cancelled by todo-only refresh, async memory/redraft/decision/error visibility; fixes and tests passed. Confirmation errors reveal their existing card after the existing owner/revision guard.
- Screenshot QA: stable high-contrast welcome heading, sidebar and summary, warm form surfaces; compact desktop city fields and mobile single-column fields. Existing interactive focus rings preserved; static headings focused for screen-reader routing without a decorative outline.
- Service restarted to expose new GET /api/morning/weather. Existing module harnesses PASS; full pytest/golden in progress. No push/deployment/commits.

- Full regression found Node-only transcript tests had no global window; new event dispatch guards now check window existence. Restored the existing revealEntry hook shape and moved page revelation inside the explicit-user reveal helper, preserving scroll/focus contracts. Sensitive storage + scroll + workspace checks:62 passed. Final full rerun in progress.
- Browser fixtures also verified delayed chat and memory replies while another feature page is active; replies switch to visible chat and preserve session ownership checks. Mobile profile opening/closing and pane close now have deterministic focus targets.

- COMPLETE: final full pytest 1808 passed,112 skipped; rules/hybrid golden45/45 with safety22/22, harness golden PASS. Actual local HTML/CSS/JS, authenticated todo read and current Taiyuan weather GET verified; no morning snapshot created by dashboard requests. Isolated native Chrome tests cover desktop1440/mobile390, feature pages, profile menu focus and delayed chat/memory navigation; all7 workspace checks PASS. Service remains running at http://127.0.0.1:8787. No commits, push or deployment.
