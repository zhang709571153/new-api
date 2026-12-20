# DC9 blue/green release runbook

This runbook is the DC9 procedure for the NewAPI split deployment. It keeps frontend delivery independent from backend traffic and keeps one backend color available for rollback.

## Runtime topology

The production authority remains the `active-program.json` and `authority.json` pair under `/opt/realyu-dc9-production`. A release must discover the active slot first and must leave that manifest unchanged until the production cutover has passed every gate.

The validated staging slot from 2026-12-20 is:

| Component | Binding | Role |
|---|---:|---|
| backend blue | `127.0.0.1:19610` | `NODE_TYPE=slave` |
| backend green | `127.0.0.1:19611` | `NODE_TYPE=slave` |
| frontend | `127.0.0.1:19612` | static files only |
| edge | `127.0.0.1:19613` | frontend and selected backend proxy |
| scheduler | no host port | `NODE_TYPE=master` |

Both backend colors use the same image and binary. The scheduler is the only master. The staged run used the isolated PostgreSQL database `realyu_newapi_bluegreen_1219` and Redis database `15`. Production PostgreSQL and Redis were not written.

The active production slot at the time of validation was `ry-history-weekly-1219-b8833054` on ports `19510` and `19513`. It was left untouched.

## Build and stage

1. Discover the active slot and read its environment without printing credentials.
2. Build a Linux amd64 binary with a unique version string. The application also accepts the `VERSION` environment variable.

```bash
GOOS=linux GOARCH=amd64 CGO_ENABLED=0 \
  go build \
  -ldflags "-X github.com/QuantumNous/new-api/common.Version=$RELEASE_VERSION" \
  -o new-api-linux-amd64 .
```

3. Build `web/dist` and copy it as an independent frontend artifact. A frontend-only release must not rebuild or restart either backend color.
4. Create the candidate slot and copy the binary, frontend artifact, compose file, edge configuration, and runtime upstream file.
5. Restore a staging database from a consistent backup when schema or data compatibility needs validation. Grant the application role ownership of restored tables and sequences. Use a separate Redis database for the staging slot.
6. Validate the compose graph before starting anything.

```bash
docker compose -f "$SLOT/compose.yaml" config --quiet
docker compose -p "$PROJECT" -f "$SLOT/compose.yaml" up -d
```

## Pre-cutover smoke

Run the non-mutating suite from DC9. It checks frontend reachability, edge API reachability, liveness, readiness, node identity, and both backend colors.

```bash
python3 "$SLOT/smoke_test.py" \
  --edge http://127.0.0.1:19613 \
  --blue http://127.0.0.1:19610 \
  --green http://127.0.0.1:19611
```

Exercise drain control separately. The token stays on the host and is never printed.

```bash
TOKEN="$(cat "$SLOT/drain-token")"
python3 "$SLOT/smoke_test.py" \
  --edge http://127.0.0.1:19613 \
  --blue http://127.0.0.1:19610 \
  --green http://127.0.0.1:19611 \
  --exercise-drain green \
  --token "$TOKEN"
```

## Cutover

Use an atomic replacement for `runtime/current-upstream.conf`. Reload the edge after the file move. Verify the target before draining the old color. Keep the old color running during the first releases.

```bash
TOKEN="$(cat "$SLOT/drain-token")"
printf '%s\n' \
  'upstream api_backend {' \
  '    server 127.0.0.1:19611;' \
  '    keepalive 32;' \
  '}' > "$SLOT/runtime/current-upstream.conf.new"
mv "$SLOT/runtime/current-upstream.conf.new" "$SLOT/runtime/current-upstream.conf"
docker compose -p "$PROJECT" -f "$SLOT/compose.yaml" exec -T edge nginx -s reload
curl -fsS -X POST -H "X-Drain-Token: $TOKEN" http://127.0.0.1:19610/_internal/drain
```

Poll `/_internal/status` until `active_requests` reaches zero. The drained color must report HTTP 503 from `/_internal/ready`, while the new color and edge API remain HTTP 200.

The generic `switch_backend.py` is intended for the service-network compose file. DC9 uses a host-network edge and the explicit host-port sequence above. Do not run the generic script against the DC9 compose file without adapting its service and control URLs.
For repeatable DC9 operations, copy `dc9_switch_backend.py` into the candidate slot and run it from the host. It checks target readiness, writes the upstream file atomically, reloads Nginx, drains the previous color, and waits for zero active requests.

```bash
TOKEN="$(cat "$SLOT/drain-token")"
python3 "$SLOT/dc9_switch_backend.py" green \
  --runtime-file "$SLOT/runtime/current-upstream.conf" \
  --compose-file "$SLOT/compose.yaml" \
  --project "$PROJECT" \
  --blue-url http://127.0.0.1:19610 \
  --green-url http://127.0.0.1:19611 \
  --blue-upstream 127.0.0.1:19610 \
  --green-upstream 127.0.0.1:19611 \
  --drain-old \
  --keep-old \
  --token "$TOKEN"
```

Rollback uses the same command with `blue` after clearing the previous blue drain. Keep `--keep-old` until every release gate passes.

## Rollback

Rollback uses the same atomic upstream replacement in the reverse direction. Clear the drain on the previous color before switching traffic back, reload the edge, drain the current color, and verify both readiness responses.

```bash
curl -fsS -X DELETE -H "X-Drain-Token: $TOKEN" http://127.0.0.1:19610/_internal/drain
printf '%s\n' \
  'upstream api_backend {' \
  '    server 127.0.0.1:19610;' \
  '    keepalive 32;' \
  '}' > "$SLOT/runtime/current-upstream.conf.new"
mv "$SLOT/runtime/current-upstream.conf.new" "$SLOT/runtime/current-upstream.conf"
docker compose -p "$PROJECT" -f "$SLOT/compose.yaml" exec -T edge nginx -s reload
curl -fsS -X POST -H "X-Drain-Token: $TOKEN" http://127.0.0.1:19611/_internal/drain
```

Keep the old color available until streaming, billing, task, media, and frontend gates have passed. Never roll back the database for a code-only rollback.

## Release gates

A production promotion requires all of these records.

- `docker compose config --quiet` succeeds.
- Scheduler is the only `NODE_TYPE=master` process.
- Both colors pass liveness and readiness against the intended database and Redis.
- Frontend-only restart leaves both backend container IDs and start times unchanged.
- Edge API returns HTTP 200 before and after cutover.
- Drain returns HTTP 503 for new requests and reaches zero active requests within the timeout.
- A real streaming request reaches its terminal event without truncation or duplicate settlement.
- A real WebSocket or realtime request survives edge reload and closes cleanly during final retirement.
- A task created before cutover can be fetched after cutover and its media remains readable.
- Billing settles the same request once and releases pre-consume on timeout or failure.
- Rollback restores the previous color without a database rollback.
- The active manifest is updated only after all evidence is saved and the previous slot remains available.

The DC9 staging run passed compose validation, both-color readiness, edge API, frontend delivery, drain, cutover, rollback, frontend-only restart, a real paid text inference, a real SSE stream through edge reload, a real video task and media fetch across rollback, and unique billing settlement checks. The edge WebSocket handshake survived reload, but the available real upstream channels did not provide a compatible Responses WebSocket and therefore this gate remains blocking. Production promotion must wait for a compatible real WebSocket upstream and a fresh end-to-end WebSocket run.
