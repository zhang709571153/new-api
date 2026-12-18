# Realyu showcase and one-click setup release

Published 2026-09-24 at <https://api.realyu.fun/>.

- Version: `realyu-provider-v3.3-20260924`.
- Runtime: `C:\srv\realyu-newapi-releases\20260924-provider-2bc6a0e3`.
- Binary: `.lab/new-api-provider-release-r6.exe`.
- SHA256: `38a992af83d3fb3b84b94bbad8d9eaa0defdbb1488fcfb8d29e72cd179490718`.
- Previous r5 binary retained for guarded rollback; no database migration.

## Behavior

The homepage theme button directly toggles light/dark. Public GPT model cards use the existing pricing API and shared price conversion; the token estimator is entirely local. Missing, dynamic, invalid, or unsupported price data is never silently presented as a valid estimate. Actual standard text prices at acceptance were $2/$6/$12 per million input or output tokens for Luna/Sol/Astra. These are Realyu configured rates, not a claim about OpenAI's published prices. Image/tool fees are separate.

The richer sky/navy homepage adds animated orbital lines, selected model cards, token controls, cost visualization, and short explanations of model/member accounting. Public content still has no account balance or key preview.

The workspace now exposes platform tabs and Copy command directly under One-click setup. Clicking Copy reveals the latest authorized key, validates its restricted syntax, and writes the command to the clipboard. The preview remains masked. The key is not kept in component/query/mutation state, and an account change during reveal cancels copying. Errors do not report success. Users without a key create it explicitly first.

Windows invokes PowerShell by its system path, fails on download/child setup errors, and cleans its unique temporary file. The embedded key reaches the unchanged installer via stdin. Unix downloads the script before piping the key into the child shell, avoiding stdin being consumed by script delivery. Keys are never placed in a URL or persistent environment setting.

## Verification

| Check | Result |
| --- | --- |
| Five affected frontend suites | 51/51 passed |
| TypeScript, changed-file lint/format, diff checks | Passed |
| Frontend and Go production builds | Passed |
| Real Windows copied command, no Python on PATH | 13/13 functional checks and both cleanup checks passed |
| POSIX shell command transport | 3/3 passed with mocked downloads/temp utilities |
| Public smoke after deployment | 20/20 passed |
| Browser | Inline setup, real key in clipboard with masked preview; local model selection/sliders; light/dark and mobile layouts |
| Image bridge / auth sync / tunnel | Retained across cutover |

Evidence: `lab/results/windows-client-d9a950df.json`, `lab/results/unix-command-transport.json`, `lab/results/showcase-setup-public-smoke.json`, `design-qa.md`.

The first Windows command probe (`windows-client-49c5b2e0.json`) exposed an unqualified PowerShell executable lookup under a minimal PATH; the builder now uses the absolute system path and checks child failure. That failed report remains unchanged. Native macOS/Linux installation was not run on a separate OS; the POSIX check validates shell transport and failure handling only. No model-generation fee was incurred by this release validation.

## Changing keys after setup

Real Codex login in an isolated CODEX_HOME verified that replacing the API key does not change the provider configuration, model catalog, or packaged image tool. The shared image helper reads the replacement credential from auth.json without reinstalling. The replacement was synthetic and was never submitted upstream; the original valid disposable key was restored afterward. Both suite-owned accounts were disabled in cleanup. The user's real desktop credentials/config were not modified.

On an already configured computer, users can sign in with another Realyu key and restart/open a new session. A key alone does not encode the endpoint; a new/reset computer still needs first-time setup. Official references: [authentication and local credential caching](https://learn.chatgpt.com/docs/auth), [custom provider configuration](https://learn.chatgpt.com/docs/config-file/config-reference).

## Account pool inspection

Read-only inspection confirmed the user's requested current desktop account already matches enabled channel 2. One older channel remains disabled; no duplicate channel was created or old account silently enabled. The existing model/channel layer supports priorities, weights and retries. Codex's native channel supports importing OAuth credential JSON, manual refresh, and refresh-on-unauthorized for model discovery/usage checks.

The current local watcher synchronizes access credentials for only the selected desktop account, guarded by account ID, and does not copy the desktop refresh token. Multiple channels are supported, but durable independent account renewal requires separate credentials/refresh ownership. This inspection does not claim that two accounts were simultaneously enabled or load-tested.

## Deployment

Created a checked SQLite backup and saved private runtime configuration, verified idle requests and process identity, stopped only the API process, switched to r6, checked the version and public endpoints, and re-enabled the watchdog. Image bridge PID 34436, auth-sync PID 16328, and tunnel PID 26200 were retained. Rollback may point private binary_name back to r5 through the same guarded procedure while retaining the current database.
