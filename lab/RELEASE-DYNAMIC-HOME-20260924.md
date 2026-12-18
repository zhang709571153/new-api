# Realyu dynamic homepage release

Published 2026-09-24 to <https://api.realyu.fun/>.

## Artifact

- Version: `realyu-provider-v3.2-20260924`.
- Binary: `C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3\.lab\new-api-provider-release-r5.exe`.
- SHA256: `098e895f2a9fa20cfe714bd58a061016ec444420e9cb96252326883577f27ff3`.
- Source branch: `codex/realyu-release-migration`.
- Previous artifact retained: `new-api-provider-release-r4.exe` (`realyu-provider-v3.1-20260924`).

## Change

The public homepage follows the application theme: animated sky-blue gradients in light mode and a near-black/navy palette in dark mode. Decorative light follows the mouse without blocking interactions or triggering React renders. Reduced motion and touch input are handled explicitly. Header spacing matches the content; the full logo is smaller, theme selection is available, and the account name appears beside the avatar. Redundant Home, version, GitHub/update controls were removed from the relevant navigation surfaces. Public marketing content contains no private balance/key preview.

Logo/favicon assets, registration policy, persistent key behavior, team accounting, setup downloads, and image integration are unchanged. No new dependency was added.

## Verification

| Check | Result |
| --- | --- |
| Five affected frontend suites | 64/64 passed |
| TypeScript, changed-file lint/format, diff check | Passed |
| Frontend and Go production builds | Passed |
| Public smoke | 20/20 passed; zero paid model calls |
| Desktop light/dark and mobile | Inspected; theme menu, readable text, aligned header, no horizontal overflow |
| Published Windows client | SHA256 matches unchanged 1.1.0 bundle |
| Image bridge | Existing PID 34436 retained, listener 18301 available |
| Watchdog after cutover | Ready/enabled |

Visual QA: `design-qa.md`. Public checks: `lab/results/dynamic-home-public-smoke.json`. Private build log and guarded deployment script are under `.lab` and excluded from Git.

## Deployment and rollback

Cutover verified the old process identity and idle backend connections, created a SQLite backup with `quick_check`, saved the prior configuration, copied and hashed the candidate, briefly disabled the watchdog, and restarted only the API process. Local health returned the expected version and the watchdog was re-enabled. Image bridge, auth synchronization, and tunnel were preserved.

Rollback uses the same guarded procedure to point private `binary_name` at the retained r4 binary. Keep the current database; this UI release has no migration. Never publish private credentials or backup contents.

## Scope limits

This is a UI regression/deployment check, not a new full model/billing acceptance run. No image call was charged. The prior release report retains successful image-generation/edit functional evidence and its separate failed cost-cap assertion; that historical failure has not been relabeled as a pass.
