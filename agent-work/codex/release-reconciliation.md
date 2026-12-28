# Release reconciliation

## Repository state inspected

- Repository: `D:\codered`, Git remote `origin` at AGNES-OPERATORLAB.
- Shared development worktree: branch `feature/nucleus-sampling-expansion`, HEAD `4821878a84d25c7c95e26a65973b0592154e4bbf`.
- Development worktree has modified `src/api/client.ts`, `src/hooks/useLab.ts`, `src/live-panels.tsx`, and untracked `src/nucleus.ts`, `src/components/NucleusBatchPanel.tsx`, `nucleus.test.ts`, `integration/`, `agent-communication/`, and agent work products. Those files were not edited during this mission.
- Production base: fetched `origin/main` at `c3eb82b8433ddf392bb66739baab76d3a9d72f58`.
- Release branch `release/g01-production-sync` is in isolated worktree `%TEMP%\agnes-g01-release`, HEAD `9b262124b1c6818bb4da3bfcc15db38b858cced9`, clean working tree.
- HEAD parent: `73aac9eadb9729dace01ab19935ce3d291f9537d`.

## Ancestry

`26dedd8bc4ed93cb2846c36656b2c765dea1cbee` is an ancestor of `73aac9eadb9729dace01ab19935ce3d291f9537d`. `73aac9e` is an ancestor of current release HEAD `e37dbe3`. They are successive commits in one local release history, not divergent implementations.

The original G-01 code commit `1027dd6d32c296afafe67c2e28f2ef07abe9bf97` precedes `26dedd8`. The current release contains G-01 integration, the G-04 sandbox work in `73aac9e`, and reports in `e37dbe3`.

The release branch and feature branch diverge from main. Neither is an ancestor of the other. The release branch starts at main and includes a scoped three-way application of feature backend, website and Render blueprint changes. It does not merge the whole feature branch.

## Authoritative release manifest

- Branch: `release/g01-production-sync`
- Exact HEAD: `9b262124b1c6818bb4da3bfcc15db38b858cced9`
- Parent: `e37dbe3f14b3d4a507cee60a1903434cac1525ae`
- Release base: `c3eb82b8433ddf392bb66739baab76d3a9d72f58`
- Relevant code changes: `1027dd6` (scoped G-01), `73aac9e` (G-04 fail-closed runtime verification). Documentation commits are `26dedd8`, `e37dbe3` and `9b26212`.
- Scope: website review feedback, Nucleus backend functionality, candidate execution sandbox and Render blueprint.
- Preserved: production `vercel.json`, main project/workspace functionality and API compatibility surface.
- Excluded: W-01 frontend code in the shared feature workspace, VS Code extension files, any speculative cloud sandbox adapter.
- Database: release adds no migration revision.
- Working tree: clean at inspection.
- Production: remains on HOLD; no merge, push, branch update or deployment.

## Current limitation

The Render blueprint sets `SANDBOX_OS_ISOLATION=required` for a combined API and execution service. The exact target host has not passed the runtime probe. With unavailable namespaces the combined service refuses startup. API-only role supports non-execution endpoints when configured with an asynchronous verified worker, but the production blueprint has not been changed to that topology. The release is not approved for promotion.
