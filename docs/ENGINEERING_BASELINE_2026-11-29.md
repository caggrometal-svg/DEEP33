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
- 42 open pull requests were returned by GitHub search.
- Several old branches and pull requests refer to earlier Vercel, Railway, Edge, and Hostless deployment designs. They are not automatically safe to merge into the current Render deployment model.
- PR #193 and PR #194 point to the same head commit (`8b5b11b94e12276bd2e7e6e8cdf784974d704a46`) and change the same two files. Treat them as duplicate review candidates until their complete patch and history are reconciled.
- PR #204 is not mergeable and its branch is 18 commits ahead / 62 behind `main`; it changes backend inference, Android routing, Render configuration, Edge functions, CI, and tests.
- PR #202 is not mergeable and its branch is 83 commits ahead / 99 behind `main`; it overlaps backend synthesis, search and test contracts. Do not merge it wholesale.
- PR #200 is marked mergeable by GitHub but its branch is 4 commits ahead / 101 behind `main`; it adds a scheduled Render diagnostics workflow. Its old base means it still requires a fresh review against current `main`.
- PRs #195, #196, #192, #194, #193, #187, #181 and several older PRs are reported non-mergeable. They require patch-level salvage or closure, not blind merges.
- The repository's GitHub metadata confirms `main` is the default branch and the connected identity has admin/push permissions. Branch protection settings were not exposed by the available GitHub connector and are therefore not certified here.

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
