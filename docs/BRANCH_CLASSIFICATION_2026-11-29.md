# DEEP33 — Branch classification and safe cleanup manifest
Date: 2026-11-29
Repository: `caggrometal-svg/DEEP33`
Comparison base: `main` at `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31`

## Scope and completion boundary

All 248 branch refs returned by GitHub's paginated branches API were enumerated. Each ref was compared to `main` using GitHub's compare endpoint. The recovery checkpoint is the same SHA as `main`; it is therefore classified as a protected recovery pointer rather than a feature branch. The maintenance branch is ahead of main and contains only this documentation series; its exact ahead count changes with each manifest update.

The compare result is the decisive integration test:
- `ahead_by = 0`: all commits on that ref are already reachable from `main`.
- `ahead_by > 0`: the ref contains commits not reachable from `main`; this is not proof that those commits are correct or worth merging.
- A large `behind_by` count means the branch is stale relative to `main`, not that its unique commits can be discarded.

Inventory accounting:
- 248 branch refs enumerated.
- 41 non-main feature refs have `ahead_by=0` and no changed files: integrated-in-main cleanup candidates.
- `main` and `checkpoint/baseline-2026-11-29` point to the same baseline SHA and must be retained.
- `maintenance/production-baseline-2026-11-29` is a documentation-only branch, five commits ahead of main.
- The remaining 204 feature refs have commits not reachable from main. They require salvage, PR retention, deployment retention, or explicit archival decisions.

## A. Already incorporated into main — 41 refs

The following 41 refs returned `ahead_by=0`, `behind_by>0`, and no changed files when compared with current `main`:

```text
benchmark-results-2026-10-03
doctor/deep33-architecture-speed-multiuser-20261008
fix/android-e2e-provider-guard-2026-10-06
fix/cert-green-live-search-161026
fix/chile-current-news-navigation-181026
fix/chile-economy-direct-source-diversity-191026
fix/chile-news-relevance-171026
fix/chile-politics-direct-publisher-recovery-181026
fix/chile-politics-primary-diversity-181026
fix/deep33-global-101026-final-gates
fix/deep33-global-101026-live-search
fix/deep33-test-global-101026-resilience-v2
fix/deep33-ttft-under-3s
fix/google-news-publisher-source-fallback-181026
fix/identity-camilo-aggro
fix/inference-timeout-failover-161026
fix/live-gates-authoritative-routing-161026
fix/live-weather-current-events-diversity-191026
fix/main-live-search-recovery-191026
fix/political-provider-diversity-191026
fix/political-recovery-budget-181026
fix/post145-production-gates-161026
fix/python-authority-multidomain-161026
fix/railway-inference-economy-gates-181026
fix/railway-live-web-recovery-181026
fix/realtime-search-freshness-20261025
fix/realtime-snippet-evidence-fallback-181026
fix/reconcile-live-web-main-181026
fix/snippet-evidence-fallback-181026
fix/sse-ttft-budget-161026
fix/vercel-temporal-search-no-cache-251026
fix/visible-web-progress-before-search-wait-171026
fix/web-evidence-handoff-171026
fix/web-navigation-budget-20261021
fix/web-search-reader-fetch-budget-181026
hardening/deep33-connectivity-release-20261003
opt/adaptive-fetch-quorum-safe-161026
opt/world-class-web-pipeline-161026
perf/gps-weather-fastpath-2026-10-06
repair/free-model-privacy-gates
verify/final-gate
```

Classification: **integrated-in-main / deletion candidates**.

Safety conditions before deleting any one of them:
1. Confirm it is not an open PR head (the current 41 open PR heads were mapped separately; none of these 41 integrated refs is an open PR head).
2. Confirm it is not the source branch for an active deployment or an external automation.
3. Confirm no workflow, environment configuration, scheduled job, or external integration names the branch.
4. Preserve its SHA in this manifest or a Git tag/archive if future forensic recovery is needed.
5. Delete only after the above checks, then verify the ref returns 404 and the main SHA is unchanged.

An ahead-zero result is strong evidence that the code history is already integrated; it is not by itself permission to delete a deployment or automation source.

## B. Open PR heads — retain all 41

GitHub currently reports 41 open PRs. Every head branch below is a retention hold until its PR is merged, closed with a documented disposition, or replaced by a reviewed successor. These branches are not deletion candidates.

```text
#204 fix/render-ai-cascade-24h-final-261126
#202 fix/conversational-web-synthesis-fallback
#200 fix/render-connectivity-diagnostics
#196 fix/realtime-web-evidence-271026
#195 fix/vercel-android-route-221026
#194 fix/production-realtime-gates-251026
#192 fix/universal-web-routing-271026
#187 fix/realtime-evidence-freshness-20261025
#186 deploy/hostless-android
#181 feat/vercel-live-web-failover-221026
#179 fix/official-influenza-source-diversity-191026
#172 fix/live-multisource-direct-recovery-181026
#160 fix/guaranteed-kilo-stream-fallback-181026
#153 fix/chile-news-navigation-candidate-fallback-171026
#152 fix/chile-news-multisource-domain-recovery-171026
#150 fix/live-web-evidence-stream-fallback-171026
#147 fix/live-gates-public-info-sse-161026
#137 fix/qualified-lightning-primary
#130 fix/ttft-and-search-rescue-main
#117 fix/railway-search-evidence-gates-20261013
#116 fix/search-fetchable-candidates-20261013
#113 fix/economy-search-and-live-ttft-20261013
#110 fix/edge-railway-first-fallback-20261013
#108 railway-deep33-realtime-search-20261012
#101 fix/deep33-weather-relevance-live
#98 phase12-ci-validation-20261012
#97 fix/deep33-global-gate-live-auth
#96 phase12-require-live-gate-20261012
#94 fix/deep33-global-internet-gate-v2
#90 fix/google-general-search-fallback-20261011
#66 perf/visible-ttft-ranking-657afb9
#62 perf/lightweight-readiness-probe
#55 doctor/p0-lote-c2-multiuser-2026-10-08
#47 hardening/deep33-connectivity-20261003-r2
#45 benchmark-speed-postopt-2026-10-03
#44 ui/perfected-interface-34-rules
#30 ci/verify-feature-tests-20260930
#26 audit/deep33-runtime-hardening
#25 audit/deep33-continuity-personality-v2
#13 fix/web-server-orchestration
#12 ui/deep33-high-level
```

PR heads are not merge approvals. The following need especially careful, selective salvage because they are old, broad, or highly divergent:
- #204: Render synthesis + Android route + CI/Edge; 18 commits ahead / 62 behind at the recorded comparison.
- #202: synthesis fallback; 83 ahead / 99 behind.
- #192: universal web routing; 73 ahead / 101 behind.
- #196: realtime evidence; 14 ahead / 101 behind.
- #117 and #110: Railway/Edge deployment assumptions; must not be merged into the current Render deployment contract.
- #181 and #195: Vercel/Android routing experiments; must not silently reintroduce multi-platform Android routing.
- #55, #26, #25: old architecture/multiuser/personality hardening; review feature-by-feature rather than wholesale.

PR #193 was previously closed as an exact duplicate of #194. #194 remains the retained review thread. No other PR was closed during this classification.

## C. Exact duplicate branch heads — 5 groups

The branch API reports these exact SHA-equal groups:

| SHA | Branch refs | Disposition |
|---|---|---|
| `8b5b11b94e12276bd2e7e6e8cdf784974d704a46` | `fix/production-realtime-gates-251026`; `fix/realtime-news-article-final-url-271026` | Keep the PR #194 head; alias is a cleanup candidate after preview/reference checks |
| `c162d0010bf9865994c0a1bf562436fbfcf132be` | `fix/realtime-search-freshness-20261025`; `fix/vercel-temporal-search-no-cache-251026` | Both are already integrated in main; cleanup candidates after preview/reference checks |
| `9452a8245fea1bfb1a288d90c3e75090b9dcbfb6` | `fix/realtime-web-evidence-271026`; `integration/phase1-evidence-latest-20261105` | Keep PR #196 head; alias is a cleanup candidate after preview/reference checks |
| `f56dc36766fb9b99d24589175a3c5d9861f98ab1` | `fix/render-ai-synthesis-final-261126`; `fix/render-sse-timeout-recovery-281126` | Exact aliases; Vercel preview deployments exist for both; retain until preview usage is resolved |
| `5cad53dc1e2a1b0e434d4a9c8ff705a92d7559fa` | `fix/universal-web-routing-271026`; `integration/phase1-universal-news-20261105`; `integration/phase1-universal-web-20261105` | Keep PR #192 head; other refs are exact aliases and cleanup candidates after preview/reference checks |

Additionally, `main` and `checkpoint/baseline-2026-11-29` share the baseline SHA by design. Keep both.

Exact same SHA proves identical branch tip, not that a branch is unused. Across the five duplicate groups there are six extra aliases beyond one canonical ref per group.

## D. Unique changes not yet incorporated — salvage by capability

The 204 non-maintenance feature refs with `ahead_by>0` are not all useful. The comparison file lists show these concrete families:

### Android client, lifecycle, identity and UX
Branches touching `Deep33Api.kt`, `MainActivity.kt`, `Deep33GenerationService.kt`, `SessionStore.kt`, `PersonalityVoiceProfile.kt`, Android Gradle configuration, and instrumented tests include:
- `android-failover`, `backup/mejoras-2026-10-01`, `audit/connectivity-recovery`, `audit/deep33-continuity-personality-v2`, `audit/deep33-runtime-hardening`
- `doctor/deep33-20260930`, `doctor/deep33-gateway-ci-20260930`, `doctor/p0-lot-a-velocity-2026-10-08`, `doctor/p0-lote-b-state-2026-10-08`, `doctor/p0-lote-c2-multiuser-2026-10-08`, `doctor/p0-lote-c-multiuser-2026-10-08`
- `fix/android-background-return-lifecycle`, `fix/android-configured-readiness-20261011`, `fix/android-e2e-rollback-integrity`, `fix/android-e2e-use-resilient-client`, `fix/android-lifecycle-offline-race-101126`, `fix/android-reject-invalid-generation-response-231026`, `fix/android-render-only-endpoints-20261128`
- `fix/first-response-latency`, `fix/voice-personality-session`, `fix/ui-chat-background-black`, `fix/ui-personality-header`, `ui/deep33-high-level`, `ui/perfected-interface-34-rules`, `verify/ambiguous-post-failover`

Disposition: salvage only individual tested Android changes. Do not merge these historical branches wholesale; several include old backend and deployment assumptions.

### Search quality, source relevance, freshness and provider diversity
Branches touching `backend/search/engine.py`, `backend/search/resilient.py`, `backend/search/hybrid.py`, `tools/web_search.py`, and relevance/evidence tests include:
- `elite-web-grounding-20261016`, `fix/chile-company-navigation-and-visible-stream-fallback-171026`, `fix/chile-current-events-relevance-171026`, `fix/chile-live-gate-shell-171026`, `fix/chile-news-multisource-domain-recovery-171026`, `fix/chile-news-navigation-candidate-fallback-171026`, `fix/chile-political-search-language-281126`, `fix/chile-public-info-portal-fallback-171026`
- `fix/editorial-domain-diversity-gate`, `fix/global-gate-provider-diversity-191026`, `fix/global-gate-provider-diversity-rebase-191026`, `fix/global-news-article-candidate-recovery-171026`, `fix/google-general-search-fallback-20261011`, `fix/google-news-editorial-resolution`, `fix/google-news-publisher-resolution-251026`
- `fix/live-current-events-provider-diversity-181026`, `fix/live-fetch-selected-source-fallback-181026`, `fix/live-multisource-direct-recovery-181026`, `fix/live-web-evidence-stream-fallback-171026`, `fix/mojeek-general-web-fallback-20261011`
- `fix/news-publisher-rss-evidence-20261128`, `fix/news-topic-relevance-20261128`, `fix/official-influenza-source-diversity-191026`, `fix/political-provider-diversity-191026`, `fix/realtime-news-relevance-evidence-281126`, `fix/realtime-news-search-fallback`, `fix/realtime-search-anchor-timeout`, `fix/relevance-aware-web-failover-20261011`
- `fix/search-engine-version-140-contract-251126`, `fix/search-expand-rss-news-query`, `fix/search-fetchable-candidates-20261013`, `fix/search-insufficient-global-coverage`, `fix/search-preserve-query-location-and-intent`, `fix/search-provider-concurrency-281126`, `fix/search-provider-server-error-cooldown-281126`, `fix/search-query-and-yahoo-fallback-281126`, `fix/search-rss-publisher-domain-diversity`, `fix/search-sports-results-relevance`, `fix/search-use-normalized-fallback-query`
- `phase13-search-anchor-ttft-20261012`, `phase13-search-recovery-preserve-partial-20261012`, `phase14-search-query-broadening-20261012`, `phase15-rank-filter-diagnostics-20261012`, `phase16-bing-market-and-relevance-20261012`, `phase17-bing-rss-filter-safety-20261012`, `phase18-google-web-fallback-and-strict-ranking-20261012`

Disposition: high-value candidates, but many are overlapping alternatives. Compare exact patches and tests, select one implementation per behavior, and port to a fresh branch from current main.

### Fetch, extraction, navigation and evidence handoff
Branches touching `tools/web_fetch.py`, `tools/web_search.py`, `backend/web_orchestrator.py`, `backend/search/web_pipeline.py`, and fetch/navigation tests include:
- `fix/bing-rss-relevance-fallback-20261011`, `fix/bing-rss-unwrapped-links-20261011`, `fix/broad-multi-source-web-navigation-20261011`, `fix/mandatory-web-fetch-evidence-2026-10-15`
- `fix/web-fetch-bounded-large-articles-20261011`, `fix/web-fetch-empty-text-20261011`, `fix/web-fetch-error-diagnostics-20261011`, `fix/web-fetch-navigation-runtime-101126`, `fix/web-fetch-source-fallback-20261012`
- `fix/web-multiprovider-navigation-20261011`, `fix/web-navigation-search-engine-101126`, `fix/web-search-failure-fallback`, `fix/web-stream-completion-recovery-20261011`, `fix/web-tool-markup-101026`, `fix/web-server-orchestration`
- `opt/adaptive-fetch-quorum-161026`, `perf/deep33-max-search-navigation-2026-10-06`, `perf/autonomous-20261006`

Disposition: preserve extraction and source-quality improvements only after contract tests; do not bring back legacy Edge/Supabase dependencies just because they appear in the same branch.

### AI synthesis, provider failover, SSE and latency
Branches touching `backend/gateway.py`, synthesis in `backend/main.py`, and gateway/TTFT tests include:
- `fix/ai-stream-free-provider-failover-281126`, `fix/ambiguous-timeout-failover-101026`, `fix/guaranteed-kilo-stream-fallback-181026`, `fix/inference-timeout-failover-161026`, `fix/kilo-free-auth-toggle-281126`
- `fix/live-gate-inference-and-readable-web-evidence`, `fix/live-gates-public-info-sse-161026`, `fix/measure-first-visible-token-20261011`, `fix/production-gates-after-131`, `fix/production-gates-ttft-web-rescue`
- `fix/render-24h-synthesis-endpoints-261126`, `fix/render-ai-cascade-24h-261126`, `fix/render-ai-cascade-24h-v2-261126`, `fix/render-ai-cascade-release-261126`, `fix/render-ai-gateway-diagnostics-20261128`, `fix/render-ai-synthesis-cascade-261126`, `fix/render-synthesis-pool-stability-261126`
- `fix/stream-404-response-not-read-101026`, `fix/stream-policy-block-fallback-101026`, `fix/ttft-and-search-rescue-main`, `fix/warmup-auth-retries-and-sse-ttft`, `fix/warmup-search-ttft-production`

Disposition: highest priority for selective review because it affects the user's observed synthesis failure. Retain the open PR #202 and #204 heads; compare their patches against the smaller focused branches. Do not merge a full cascade branch until provider limits, timeouts, SSE behavior, and tests are reconciled.

### Deployment topology, Edge, Railway, Vercel, Hostless and Replit
Branches with legacy platform or deployment configuration in workflow files, `render.yaml`, `hostless.yaml`, `.replit`, or Supabase Edge functions include:
- `deploy/hostless-android`, `feat/android-vercel-render-hybrid-281126`, `feat/vercel-live-web-failover-221026`, `replit/preview-bootstrap-20261021`
- `fix/edge-railway-first-fallback-20261013`, `fix/edge-render-idempotency-contract-101126`, `fix/edge-search-railway-fallback-20261013`, `fix/edge-web-stream-no-tools-20261011`
- `fix/railway-canonical-production-gates-20261012`, `fix/railway-search-evidence-gates-20261013`, `railway-deep33-realtime-search-20261012`
- `fix/vercel-android-route-221026`, `fix/vercel-production-operational-gate-281126`, `fix/vercel-realtime-evidence-hardening-251026`, `fix/vercel-response-evidence-contract-221026`, `fix/vercel-source-citations-validation`
- `fix/deep33-edge-hybrid`, `fix/deep33-edge-web-generate`, `fix/deep33-edge-web-loop-bypass`, `fix/deep33-memory-edge-routing`

Disposition: legacy platform branches are **historical topology candidates**, not automatically useless. The current canonical Android/Render contract is main. Do not port Railway-first, Vercel-first, Hostless, or Edge routing into production without an explicit architecture decision and isolated tests. Preserve any genuinely unique search or inference code independently of deployment wrappers.

### Performance, benchmark, readiness and general architecture
Branches include `benchmark/current-speed-2026-10-03`, `benchmark/railway-652e8d5`, `benchmark-speed-postcap-2026-10-03`, `doctor/p0-lot-a-velocity-2026-10-08`, `doctor/p0-lote-b-state-2026-10-08`, `fix/deep33-global-101026-resilience`, `fix/economy-search-and-live-ttft-20261013`, `fix/production-risk-closure-2026-10-10`, `perf/accept-single-source-realtime-result`, `perf/deep33-phases-1-11`, `perf/edge-realtime-news-fast-path`, `perf/lightweight-readiness-probe`, `perf/parallel-realtime-news-queries`, `perf/verify-prod-search-v84`, `phase12-ci-validation-20261012`, `phase12-require-live-gate-20261012`, `test/deep33-live-gate-101026`.

Disposition: benchmark results and tests may be useful; historical CI/deployment workflows need current-main rebase and must not be treated as production gates until actually run and passing.

## E. Deployment references checked

### Render
The three Render services `deep33-backend`, `deep33-backup`, and `deep33-api` are configured against branch `main`, with auto-deploy enabled. Their latest live deploys share the baseline SHA `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31`. No inspected Render service deploys from a feature branch. This makes `main` the current Render deployment line.

### Vercel
The connected Vercel project `deep33-backend` has SSO protection enabled for Preview deployments. The 300 most recent deployment records contain READY preview deployments for numerous non-main branches, including:
- `fix/news-publisher-rss-evidence-20261128`
- `fix/android-render-only-endpoints-20261128`
- `feat/android-vercel-render-hybrid-281126`
- `fix/news-topic-relevance-20261128`
- `fix/vercel-production-operational-gate-281126`
- `fix/render-news-rss-fanout-20261128`
- `fix/render-ai-gateway-diagnostics-20261128`
- `fix/search-provider-server-error-cooldown-281126`
- `fix/ai-stream-free-provider-failover-281126`
- `fix/global-http-pool-bound-281126`
- `fix/kilo-free-auth-toggle-281126`
- `fix/search-query-and-yahoo-fallback-281126`
- `fix/render-memory-env-parity-281126`
- `fix/chile-political-search-language-281126`
- `fix/realtime-news-relevance-evidence-281126`
- `fix/connectivity-audit-search-probe-281126`
- `fix/search-provider-concurrency-281126`
- `fix/render-sse-timeout-recovery-281126`
- `fix/render-ai-synthesis-final-261126`
- `fix/render-ai-cascade-24h-261126`
- `fix/conversational-web-synthesis-fallback`
- `fix/phase1-routing-provider-quorum-071126`
- `fix/search-engine-version-140-contract-251126`
- `feat/deep33-live-web-navigation-20261124`
- `fix/render-connectivity-diagnostics`

The most recent Vercel production-target deployment in the inspected window points to `main` at the baseline SHA. Preview deployments do not make a branch a production source, but they are deployment references and must be accounted for before removing a branch. At least one deployment record refers to `fix/connectivity-live-extraction-281126`, which is not present in the current 248-branch inventory; this demonstrates why deployment records must be checked independently of the branch list.

## F. Safe cleanup order

1. Preserve `main`, `checkpoint/baseline-2026-11-29`, and `maintenance/production-baseline-2026-11-29`.
2. Retain all 41 open PR head branches.
3. Retain branches referenced by READY Vercel previews until the preview is explicitly retired or accepted as an archived artifact.
4. Retain one canonical ref from each exact-SHA group while PR/deployment references are active; mark the other refs as aliases.
5. For the 41 integrated-in-main refs, verify no PR, deployment, workflow, or external automation dependency; then they are the first deletion batch.
6. For non-PR branches with unique commits, create an archive tag or document the exact SHA before retiring. Salvage changes by cherry-picking onto a fresh branch from current `main`; never merge historical branches wholesale.
7. Only after all feature work has been classified and tests are green, close superseded PRs with explicit reasons.
8. Verify final inventory, PR head mapping, deployment refs, and that `main` did not move unexpectedly.

## G. Tool and repository limitations — no false completion claims

- The connected GitHub toolset exposes branch reads, comparisons, branch creation, and ref updates, but **does not expose a delete-branch/delete-ref operation**. The generic GitHub fetch tool is GET-only. Therefore no branch was deleted in this task; claiming deletion would be false.
- The connected GitHub toolset does not expose a repository ruleset/branch-protection write operation. Branch metadata currently returns `protected=false`; the rulesets endpoint previously returned an empty list, and detailed branch protection read returned HTTP 403. Branch protection cannot be certified or configured through the current connection.
- The Vercel preview references mean the cleanup list must be applied only after the project owner decides which previews can be retired.
- No application code, production configuration, Android APK, Render service, Vercel project setting, or open PR was modified by this classification. Only this documentation branch was updated.

## Final classification result

The classification pass is complete for the 248 refs: integrated-in-main, unique-but-not-integrated, exact-SHA aliases, open-PR retention, and deployment-linked branches have been separated. The **repository cleanup itself is prepared but not executed** because branch deletion and branch-protection administration are not available through the connected GitHub toolset. The exact first deletion batch is section A, subject to section F's dependency checks.
