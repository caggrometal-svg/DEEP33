# DEEP33 Engineering Baseline — 2026-11-29

## Purpose

This document establishes the safe starting point for the next DEEP33 development phase. It records verified repository facts and the rules for consolidating work without losing useful changes or destabilizing production.

## Canonical repository and branch model

- Repository: `caggrometal-svg/DEEP33`.
- Default branch: `main`.
- Production code must be derived from `main`; no historical feature branch is a production source of truth.
- Baseline commit inspected on 2026-11-29: `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31`.
- Recovery ref created: `checkpoint/baseline-2026-11-29`.
- Consolidation work ref: `maintenance/production-baseline-2026-11-29`.

The checkpoint is a recovery pointer, not a second development branch. Do not deploy it independently.

## Current deployment contract found in main

- Android build configuration declares the Render cluster as its canonical transport:
  - Primary: `https://deep33-backend.onrender.com`
  - Secondary: `https://deep33-backup.onrender.com`
  - Tertiary: `https://deep33-api.onrender.com`
- `render.yaml` declares all three services and `/health` health checks.
- `.github/workflows/ci.yml` uses the three Render URLs for production checks and Android validation.
- The Vercel realtime-search job in the current CI file is disabled with `if: false`.
- Backend deployment identity code still recognizes both Render and Vercel environment metadata. This is compatibility code and must not be mistaken for proof that both platforms are active production targets.
- The three Render services have separate service identities but currently build the same repository. Their operational roles, runtime configuration parity, and failover behavior must be tested independently before describing them as true redundancy.

## Repository condition observed

- 248 branches were enumerated, including `main` and the two new maintenance refs.
- 42 open pull requests were returned by GitHub search at the start of the baseline work; after closing duplicate PR #193, 41 remain open.
- Several old branches and pull requests refer to earlier Vercel, Railway, Edge, and Hostless deployment designs. They are not automatically safe to merge into the current Render deployment model.
- PR #193 and PR #194 pointed to the same head commit (`8b5b11b94e12276bd2e7e6e8cdf784974d704a46`) and changed the same two files. PR #193 was closed as duplicate; #194 remains the canonical review thread.
- PR #204 is not mergeable and its branch is 18 commits ahead / 62 behind its recorded base at inspection; it changes backend inference, Android routing, Render configuration, Edge functions, CI, and tests.
- PR #202 is not mergeable and its branch is 83 commits ahead / 99 behind its recorded base at inspection; it overlaps backend synthesis, search and test contracts. Do not merge it wholesale.
- PR #200 is marked mergeable by GitHub but its branch is 4 commits ahead / 101 behind its recorded base at inspection; it adds a scheduled Render diagnostics workflow. Its old base means it still requires a fresh review against current `main`.
- Other old open PRs remain review references, not merge authorization. Their heads must be retained until their unique changes are classified.
- GitHub branch metadata returned `protected: false` for every branch object. The rulesets endpoint returned an empty list. The dedicated branch-protection endpoint returned HTTP 403 for the connected integration, so detailed protection settings are not certified here.

## Mandatory branch policy from this baseline

1. `main` is the only integration branch and the only branch eligible for production deployment.
2. One active task = one short-lived branch created from the latest `main`.
3. Branch names use one of: `fix/`, `feat/`, `perf/`, `test/`, `docs/`, `maintenance/`.
4. Every PR must state: problem, root cause, exact files changed, tests executed, deployment impact, rollback method, and whether Android or Render configuration changes.
5. PRs must be rebased or recreated from current `main` before merge. Do not merge a branch with unexplained divergence.
6. No PR may mix unrelated concerns such as Android UI, search ranking, provider credentials, deployment topology, and CI restructuring.
7. No direct production changes from feature branches. Render auto-deploy remains tied to the configured production branch until an explicit deployment policy is reviewed.
8. Preserve useful commits from old branches by selectively porting reviewed changes onto a fresh branch. Do not merge long-lived historical branches wholesale.
9. A branch is eligible for deletion only after confirming it is not `main`, not a checkpoint, not an active PR head, not referenced by a deployment, and that its unique commits are either integrated or explicitly archived.
10. A pull request is eligible for closure only after its unique changes have been classified as integrated, superseded, rejected, or archived.

## Required gates before production integration

- Python syntax/import and full backend unit/contract tests.
- Android lint, debug build, unit tests, and instrumented tests where applicable.
- Edge function type checks and tests when Edge code changes.
- Render deployment identity check: all intended services must report the exact expected commit SHA.
- HTTP checks for `/health` and `/ready` on each service.
- Authenticated end-to-end test for search and answer synthesis, not just health checks.
- Live search evidence must include usable source URLs, fetchable page content, freshness where required, relevance, and final AI synthesis.
- Verify primary failure and failover behavior independently; three URLs alone do not prove redundancy.

## Consolidation order

1. Freeze the current baseline and preserve recovery refs.
2. Inventory all open PRs and map each PR head to its branch.
3. Compare every active branch with current `main`; classify unique commits and file overlap.
4. Select one canonical implementation per capability and port only validated changes.
5. Close duplicate/superseded PRs after their unique changes are accounted for.
6. Archive or delete obsolete branches only after the safety checks above.
7. Establish CI and deployment gates, then validate Render service parity and Android end-to-end behavior.

## Explicitly not certified

This baseline does not claim that production is fully operational, that all 248 branches have been individually reviewed at commit level, that branch protection is configured, that Render failover works, or that Android end-to-end behavior passes. Those claims require separate live checks and evidence.

## Consolidation actions performed on 2026-11-29

- Created and verified this baseline document on `maintenance/production-baseline-2026-11-29`.
- Verified the maintenance branch contains exactly one documentation commit on top of `main`; no application or production configuration files were changed.
- Verified `checkpoint/baseline-2026-11-29` is identical to the inspected `main` baseline commit.
- Closed PR #193 after recording that it is an exact duplicate of PR #194 at the same head SHA and with the same diff. PR #194 remains open as the single review thread. The branch and commit were not deleted.

## Additional Git ref inventory

A direct paginated GitHub branches API read confirmed 248 refs and returned `protected: false` for every branch object. The repository rulesets endpoint returned an empty list. The dedicated branch-protection endpoint returned HTTP 403 for the connected integration, so the detailed protection configuration could not be read.

Duplicate branch-head groups found by identical commit SHA:

- `fix/production-realtime-gates-251026` and `fix/realtime-news-article-final-url-271026` — `8b5b11b94e12276bd2e7e6e8cdf784974d704a46`.
- `fix/realtime-search-freshness-20261025` and `fix/vercel-temporal-search-no-cache-251026` — `c162d0010bf9865994c0a1bf562436fbfcf132be`.
- `fix/realtime-web-evidence-271026` and `integration/phase1-evidence-latest-20261105` — `9452a8245fea1bfb1a288d90c3e75090b9dcbfb6`.
- `fix/render-ai-synthesis-final-261126` and `fix/render-sse-timeout-recovery-281126` — `f56dc36766fb9b99d24589175a3c5d9861f98ab1`.
- `fix/universal-web-routing-271026`, `integration/phase1-universal-news-20261105`, and `integration/phase1-universal-web-20261105` — `5cad53dc1e2a1b0e434d4a9c8ff705a92d7559fa`.

Identical head SHAs prove that those refs currently point to the same commit; they do not by themselves prove that deleting every ref is safe. Keep the branch referenced by the retained PR or task and remove aliases only after confirming no deployment, workflow, or external integration depends on them.

## Branch classification — evidence pass 1, 2026-11-29

### Active deployment references

Render was queried directly in the connected workspace. All three services are configured for the same repository and branch `main`, with auto-deploy on commit:

| Service | Branch | Auto-deploy | Latest live SHA |
|---|---|---|---|
| `deep33-backend` | `main` | yes | `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31` |
| `deep33-backup` | `main` | yes | `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31` |
| `deep33-api` | `main` | yes | `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31` |

The latest deploy on each service is `live` at the same SHA. The immediately preceding deploys are deactivated. No inspected Render service is configured to deploy a feature branch. This establishes `main` as the only current Render deployment branch. It does not prove the services are healthy or that failover works. All three services currently report an empty `healthCheckPath` in the Render service configuration.

### Branches retained because they are open PR heads

The current open PR collection contains 41 PRs. Their head branches are reserved from cleanup until each PR is reviewed, superseded, or explicitly closed. This includes recent PR heads `fix/render-ai-cascade-24h-final-261126` (#204), `fix/conversational-web-synthesis-fallback` (#202), and `fix/render-connectivity-diagnostics` (#200), plus older review branches for realtime search, Vercel, Railway, Android, CI, UI, and historical hardening. Open PR status is a retention reason, not evidence that a branch is safe to merge.

### Changes already incorporated into main — confirmed sample

- `hardening/deep33-connectivity-release-20261003`: compare against current `main` returned `ahead_by=0`, `behind_by=1038`, and no changed files. Its commits are already reachable from `main`; this branch is a strong cleanup candidate after confirming it is not referenced by an open PR, workflow, or external deploy.
- No broader claim is made for other old branches without a direct comparison. Age or a branch name is not proof of integration.

### Duplicate refs — confirmed exact-head duplicates

The five SHA groups in the preceding section are confirmed duplicate refs at the Git commit level. PR association is material:
- `fix/production-realtime-gates-251026` is the retained head for PR #194; its same-SHA alias must not replace or delete the retained review head.
- `fix/realtime-web-evidence-271026` is the head for PR #196; `integration/phase1-evidence-latest-20261105` is an exact-SHA alias.
- `fix/universal-web-routing-271026` is the head for PR #192; the two `integration/phase1-universal-*` refs are exact-SHA aliases.
- The render synthesis duplicate pair has no current open PR head among the three newest Render PRs inspected; retain the pair until workflow and external references are checked.
- The realtime freshness duplicate pair has no open PR head in the current PR inventory; retain until all workflow/deployment references are checked.

### Unique changes worth salvaging — confirmed candidates, not merge approvals

Direct compare against current `main` shows these branches still contain unique commits and changes in important files:
- `fix/android-render-only-endpoints-20261128`: 6 commits ahead; Android API routing, Gradle version/config, CI and connectivity tests. Candidate for focused Android routing review.
- `fix/news-topic-relevance-20261128`: 12 commits ahead; backend search relevance, web search and tests. Candidate for search-quality salvage.
- `fix/render-ai-gateway-diagnostics-20261128`: 7 commits ahead; backend gateway and synthesis tests. Candidate for inference diagnostics review.
- `fix/global-http-pool-bound-281126`: 3 commits ahead; HTTP pool, search orchestration and tests. Candidate for reliability review.
- `fix/ai-stream-free-provider-failover-281126`: 4 commits ahead; gateway, Render config and gateway tests. Candidate for inference failover review.
- `fix/kilo-free-auth-toggle-281126`: 2 commits ahead; gateway and tests. Candidate only after confirming current provider architecture.
- `fix/chile-political-search-language-281126`: 1 commit ahead; search normalization and evidence contract tests. Candidate for a narrowly scoped fix.
- `fix/connectivity-audit-search-probe-281126`: 1 commit ahead; backend health/search probe and connectivity tests. Candidate for diagnostics review.
- `fix/realtime-news-relevance-evidence-281126`: 4 commits ahead; backend relevance and evidence tests. Candidate for current search pipeline review.
- `fix/render-synthesis-pool-stability-261126`: 5 commits ahead; backend gateway/synthesis and web fetch/search. Candidate for stability review.
- `feat/deep33-live-web-navigation-20261124`: 12 commits ahead; backend gateway, Render config and tests. Candidate for selective salvage.
- `feat/universal-decision-router`: 26 commits ahead; decision router, backend API, weather and tests. Large, cross-cutting candidate; do not merge wholesale.
- `integration/phase1-evidence-first-20261105`: 92 commits ahead; broad backend, Android, CI and web evidence changes. High-risk historical integration candidate; salvage by capability only.
- `feat/free-inference-fallbacks`: 11 commits ahead; inference fallback code and tests. Historical provider implementation requires compatibility review.
- `fix/realtime-evidence-freshness-20261025`: 26 commits ahead; search engine, decision router, fetch and evidence tests. Historical branch; review concepts and patches selectively.

These are candidates because their diffs are not fully contained in current `main`; they are not certified correct, tested, or compatible. Several are substantially behind current `main` and must be ported onto a fresh branch rather than merged directly.

### Historical / obsolete platform lines — candidates for retirement, not yet deletable

Branches explicitly tied to superseded deployment experiments include `fix/edge-railway-first-fallback-20261013`, `fix/edge-search-railway-fallback-20261013`, `railway-deep33-realtime-search-20261012`, `fix/railway-canonical-production-gates-20261012`, `fix/railway-inference-economy-gates-181026`, `fix/railway-live-web-recovery-181026`, `fix/railway-search-evidence-gates-20261013`, `feat/vercel-live-web-failover-221026`, `fix/vercel-android-route-221026`, `fix/vercel-production-operational-gate-281126`, `fix/vercel-realtime-evidence-hardening-251026`, `fix/vercel-response-evidence-contract-221026`, `fix/vercel-source-citations-validation`, `fix/vercel-temporal-search-no-cache-251026`, and `deploy/hostless-android`.

These names identify old deployment directions, not proof that every code change is obsolete. Some are open PR heads and some contain unique Android/search changes. Do not delete until their useful changes are ported or explicitly rejected and all references are cleared.

### Scope still open

This pass has not yet compared every one of the 248 branch refs against current `main`, inspected all workflow files for every ref, or checked external provider deployment references outside Render. Therefore the complete branch-by-branch retirement list is not yet certified. No branch was deleted in this pass. The next safe step is to finish per-ref compare for the remaining branches, map every open PR and workflow reference, then prepare a deletion batch containing only proven-safe aliases and fully integrated historical refs.


## Branch classification — evidence pass 2, 2026-11-29

Additional direct `main...branch` comparisons were completed. GitHub compare reports `ahead_by=0` and no changed files for the following refs, proving their commits are already reachable from current `main`:

- `hardening/deep33-connectivity-release-20261003`
- `fix/chile-current-news-navigation-181026`
- `fix/chile-economy-direct-source-diversity-191026`
- `fix/chile-politics-direct-publisher-recovery-181026`
- `fix/chile-politics-primary-diversity-181026`
- `fix/google-news-publisher-source-fallback-181026`
- `fix/deep33-global-101026-final-gates`
- `fix/deep33-global-101026-live-search`

These eight refs are **integrated-in-main cleanup candidates**. They remain subject to the open-PR, workflow, deployment and external-reference checks before deletion. In particular, the current list of 41 open PR heads must be cross-checked before any retirement.

Further unique-change candidates from the second comparison batch:

- `fix/chile-current-events-relevance-171026`: 5 commits ahead; search engine and relevance tests, but includes a legacy Railway workflow file.
- `fix/chile-public-info-portal-fallback-171026`: 4 commits ahead; search resilient path and search-engine tests.
- `fix/google-news-editorial-resolution`: 8 commits ahead; backend publisher/editorial resolution and API tests.
- `fix/google-news-publisher-resolution-251026`: 6 commits ahead; backend search hybrid, fetch and tests.
- `fix/global-news-article-candidate-recovery-171026`: 3 commits ahead; resilient search and tests.
- `fix/bing-rss-relevance-fallback-20261011` and `fix/bing-rss-unwrapped-links-20261011`: 2 commits ahead each; web search behavior/tests. Their close overlap warrants patch comparison before choosing one.
- `fix/mojeek-general-web-fallback-20261011`: 1 commit ahead; general web fallback in search engine and tests.
- `fix/search-expand-rss-news-query`, `fix/search-preserve-query-location-and-intent`, and `fix/search-use-normalized-fallback-query`: each 1 commit ahead; adjacent resilient-search behavior. Treat as one feature family and compare exact patches before salvaging.
- `fix/search-rss-publisher-domain-diversity`: 2 commits ahead; publisher diversity in engine and web search.
- `fix/web-fetch-empty-text-20261011`: 15 commits ahead; web extraction/fetch and Edge integration. Broad, high-risk salvage only.
- `fix/web-fetch-error-diagnostics-20261011`: 1 commit ahead; backend fetch diagnostics.
- `fix/deep33-global-101026-resilience`: 21 commits ahead; broad backend, workflow, fetch/search and test changes. High-risk, not mergeable wholesale.
- `fix/economy-search-and-live-ttft-20261013`: 15 commits ahead; backend search, Edge, CI and performance tests. High-risk, not mergeable wholesale.
- `fix/live-search-provider-reliability-20261013`: 10 commits ahead; search resilience, Edge and provider reliability tests.
- `fix/production-risk-closure-2026-10-10`: 13 commits ahead; Android, gateway, Edge and tests. High-risk mixed scope.
- `phase13-search-anchor-ttft-20261012`: 3 commits ahead; search anchor and TTFT tests.
- `fix/ambiguous-timeout-failover-101026`: 2 commits ahead; gateway timeout/failover and tests.
- `fix/android-configured-readiness-20261011`: 1 commit ahead; Android readiness/lifecycle code.
- `fix/first-response-latency`: 2 commits ahead; Android API/generation service.

The following exact comparisons were also inspected and returned ahead commits in their stated areas: `android-failover`, `audit/connectivity-recovery`, `connectivity-hardening`, `deep33-v041-stability`, `feat/free-inference-fallbacks`, `feat/universal-decision-router`, `feat/deep33-live-web-navigation-20261124`, `fix/realtime-news-relevance-evidence-281126`, `fix/render-ai-synthesis-release-261126`, and `fix/render-synthesis-pool-stability-261126`. These remain unique-change candidates; several are substantially behind current main and must be selectively ported, not merged directly.

A compare response with many commits behind does not mean a branch is obsolete. The decisive indicator for integration is `ahead_by=0`; a positive ahead count means the branch still carries commits not reachable from `main`, even when those commits may be stale or incompatible.

No branches were deleted in either evidence pass. The complete 248-ref review remains in progress; the branch cleanup list must not be treated as final until all remaining refs and their external references are checked.


## Final branch classification record — 2026-11-29

- The complete 248-ref compare pass and cleanup manifest are recorded in [BRANCH_CLASSIFICATION_2026-11-29.md](BRANCH_CLASSIFICATION_2026-11-29.md).
- The maintenance branch now contains six documentation commits ahead of main and zero commits behind. Its diff against main consists only of `docs/ENGINEERING_BASELINE_2026-11-29.md` and `docs/BRANCH_CLASSIFICATION_2026-11-29.md`.
- Current main remains `aa8b18636c4eb9a94bb96dacdb12ba04c5e26b31`; open PR count remains 41.
- No feature branch was deleted, no PR was merged or closed in this classification pass, and no production service configuration was changed.
