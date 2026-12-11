# Web Reading Reliability Fix

User asks to fix webpage reading after DSML/fetch_url markup was emitted. Root evidence: tool selection correctly chose web_fetch, but system DNS mapped public website to nonpublic198.18/2001:2 addresses and the SSRF guard correctly refused it. Main trafilatura dependency absent; three crawl adapters yielded no evidence, and text model could imitate a native tool call rather than return a summary/failure.

Implementation:
1. Opt-in application-only CRAWL_DNS_MODE=public_https uses fixed Cloudflare HTTPS resolver at1.1.1.1; TLSverified, redirect-disabled, responsebounded, validate all A/AAAA records. System mode unchanged/default; no private address fallback, original hostname TLS and IP pin remain. No system DNS/proxy modifications; only domain sent to resolver, never chat/path/body/credentials.
2. Install existing pinned trafilatura optional dependency without core downgrade; verify title/body extraction via guarded origin fetch respecting robots. No browser crawler required.
3. Preserve bounded model-selected crawl plan and registry. Add structured status to string-compatible source context; deterministic user-facing failure when retrieval fails; DSML native-call text can never execute or be returned as a summary. Ground successful summaries in source results and include actual URL.
4. RED→GREEN tests: DNS answers public/mixed/private/empty/error/response limits, existing SSRF/redirect/robots unchanged; unavailable sources no phantom tool calls, DSML output suppressed, successful source context; full offline/golden/independent review, real-user URL in synthetic account, restart.

Network probe already verified user's public article over pinned public IP with valid TLS and allowed robots: HTTP200, title 中央经济工作会议在北京举行 习近平发表重要讲话. Work in existing checkout, preserve prior changes, no commits/push/deploy.

Validation completed:
- HTTPS DNS regression RED: 7 failed / 1 passed before implementation; focused DNS and source-flow checks pass afterward.
- Full suite: 1848 passed, 112 skipped; six existing native Chrome/local HTTP tests hit sandbox restrictions. Isolated escalated rerun: 8 passed, covering all six failures and workspace contracts. Four additional ordinary-DSML/spaced-marker regressions pass.
- Golden and hybrid: 47/47 including new malformed-protocol case, safety zero failures; harness golden and proactive-memory smoke pass. Baseline quality threshold remains 1.0.
- Fresh independent review found one P2 false-positive matcher; narrowed protocol delimiters and added regression coverage. No security/critical findings.
- Restarted local service on 8787. Original user URL + adjacent Chinese instruction selected web_fetch; guarded retrieval returned ok with one article, real-model HTTP chat returned Chinese summary plus original source, no DSML. No user-facing schedules or system DNS/proxy changed.
