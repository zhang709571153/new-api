# RealYu DC9 formal New API cutover report — 2026-12-19

## Decision

**有条件可承压。** The formal API-key bridge is live on [api.realyu.fun](https://api.realyu.fun). Existing downstream keys were retained and the post-systemd smoke passed for ordinary, team owner and team member paths.

The result is conditional because the legacy browser/dashboard paths `/api/v1/auth/me` and `/api/v1/subscriptions/active` returned 404 on the New API bridge. The requested downstream API-key path is healthy.

## Cutover state

- Public [New API bridge](https://api.realyu.fun) returned HTTP 200.
- Active slot `ry-newapi-1219-4254a795`.
- `realyu-app-ry-newapi-1219.service` is enabled and active.
- Public nginx proxies to gate `19524`, which proxies to the API on `19520`.
- Old slot `ry-vratio-1218-4a9e3fdd1` remains intact. The old unit is disabled and the previous direct nginx container is retained as a rollback copy.

## DC9 snapshot and migration

- Read-only snapshot SHA-256 `c153c033fbd399ab0410e72fc7da1c407f1623f3092c677ee8978c5377080591`.
- Snapshot counts include 500 users, 667 API keys, 114 upstream accounts, 7 teams, 61 team members and 129 payment orders.
- Target database `realyu_newapi_bridge_20261219` was authoritative-replaced and reconciliation passed.
- 105 channels, 944 abilities and the `realyu-video` plugin version 1.4.0 were loaded.
- Historical usage import was left out after the full history process exceeded its memory limit. This follows the accepted scope that historical data is not a cutover blocker.

## Formal target smoke

| Path | Result | Evidence |
|---|---:|---|
| Ordinary key `/v1/models` | 200 | 73 models |
| Team owner `/v1/models` | 200 | 73 models |
| Team member `/v1/models` | 200 | 5 models |
| Ordinary DeepSeek chat stream | 200 | `text/event-stream`, 7 SSE lines, `[DONE]` |
| Owner Codex Responses stream | 200 | `text/event-stream`, 9 SSE lines, `response.completed` |
| Member native Nano Banana | 200 | `usageMetadata`, one valid image |
| Owner HappyWan | 200 | two minimal tasks reached `SUCCESS` in the target task table |

Nano Banana used the native Gemini endpoint with `generationConfig.responseModalities`. The earlier missing-modality probe was rejected before charge and is recorded as a zero-quota failure.

## Billing and routing

Recent target logs contain 48 rows, 33 distinct request IDs and 660475 quota units. Zero-quota rows are present for rejected probes, so failed validation did not create a charge. Representative successful rows map the ordinary key to DeepSeek, the owner key to Codex and HappyWan, and the member key to Nano Banana. Existing New API billing and idempotency behavior was retained without a second billing implementation.

The [MX upstream](https://mxzzz.lol) is configured as `sub2api-acc-23` with priority 995. Higher-priority healthy routes 999, 998 and 997 win normal traffic. A controlled direct probe forced those routes aside and returned HTTP 200 through the MX tag, then all four routes were restored active.

Team-member scope was checked in the earlier formal task smoke. Reading another user’s task returned `task_not_exist`, while the member’s own task and content were available.

## Remaining caveats

1. Legacy browser/dashboard compatibility needs a separate decision because the two legacy paths returned 404.
2. The final HappyWan task completed in the background after the short poll. Artifact download and cross-scope protection were covered by the prior task-scope smoke.
3. Load evidence is bounded at three concurrent requests. It does not establish saturation behavior above that limit.
4. The application body reports `v0.0.0` because the source `VERSION` file is empty. The deployed slot, manifest and binary hash identify the build.

No API key, token, cookie, email, order number, raw task ID or supplier credential is included in this report.
