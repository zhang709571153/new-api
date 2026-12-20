# NewAPI blue/green deployment

This directory keeps the frontend artifact and backend artifact independent. The edge Nginx serves the frontend and proxies API, relay, streaming, WebSocket, task, and media routes to the selected backend. PostgreSQL, Redis, secrets, and `/data` are shared by both backend instances.

The blue and green traffic nodes run with `NODE_TYPE=slave`. A separate `new-api-scheduler` service runs with `NODE_TYPE=master` and owns migrations and background scheduling during the overlap. It has no published port and never receives user traffic.

## First staging run

1. Copy `.env.example` to `.env` and replace every `change-me` value with staging-only values.
2. Start both backends and the edge.

```bash
docker compose --env-file .env -f deploy/bluegreen/docker-compose.yml up -d --build
```

3. Run the non-mutating smoke suite.

```bash
python deploy/bluegreen/smoke_test.py
```

Frontend-only releases rebuild and replace the frontend service without touching either backend.

```bash
docker compose --env-file .env -f deploy/bluegreen/docker-compose.yml build frontend
docker compose --env-file .env -f deploy/bluegreen/docker-compose.yml up -d --no-deps frontend
python deploy/bluegreen/smoke_test.py
```

4. Promote the warmed green backend. The script checks readiness before changing the edge upstream, reloads Nginx, marks blue draining, waits for active requests to reach zero, and stops blue.

```bash
python deploy/bluegreen/switch_backend.py green --drain-old --token "$DRAIN_CONTROL_TOKEN"
```

Keep the old backend with `--keep-old` during the first few staging releases. That preserves a fast rollback path. Rollback is the same command with the other color.

## Release gates

The release is blocked until every gate passes in a staging environment with a real test key.

| Gate | Required evidence |
|---|---|
| Frontend independence | Change a visible frontend label, rebuild only the frontend image, reload edge, and show both backend process start times unchanged |
| Backend readiness | Both colors return `/_internal/live` and `/_internal/ready` with HTTP 200 and matching database and Redis configuration |
| Cutover | Edge API checks return HTTP 200 before and after promotion, and the selected color is recorded in the edge and backend logs |
| Drain | New requests to the drained color return HTTP 503 with `Retry-After`, while an already-running request or SSE stream completes |
| Streaming | A real streaming chat is opened before promotion and reaches its terminal event without truncation or duplicate billing |
| WebSocket | A real WebSocket or realtime request stays connected through edge reload and closes cleanly during final old-color stop |
| Billing | The same request ID is settled once, failed requests do not charge, and pre-consume is released on timeout |
| Tasks and media | A task submitted before cutover can be fetched after cutover, and the media URL remains readable from shared storage |
| Background jobs | `new-api-scheduler` is the only master and performs migrations, polling, and cleanup while both colors are running |
| Rollback | Promoting the previous color restores API and frontend traffic without database rollback |
| Failure handling | A target that fails readiness never becomes active, and an Nginx reload failure restores the previous upstream file |

## Control endpoints

The application exposes these loopback-oriented endpoints for the edge controller.

- `GET /_internal/live` checks process liveness.
- `GET /_internal/ready` checks process readiness and the database dependency.
- `GET /_internal/status` returns node, version, drain state, and active request count.
- `POST /_internal/drain` starts rejecting new application requests. It requires `X-Drain-Token`.
- `DELETE /_internal/drain` clears drain state. It requires `X-Drain-Token`.

The edge configuration deliberately returns 404 for `/_internal/*`, so these endpoints are reachable only through the local backend ports or an internal control network.

## Rollback rule

Do not run destructive schema migrations during a blue/green overlap. Use additive changes first, deploy code that understands both shapes, then remove old fields in a later release. Keep the old color alive until the streaming, billing, task, and frontend gates have passed.

## DC9 validated procedure

The host-specific release sequence is documented in [DC9-RUNBOOK.md](./DC9-RUNBOOK.md). It covers active-slot discovery, isolated staging data, frontend-only restart verification, atomic edge reload, drain, rollback, and the production promotion gates.

The generic `switch_backend.py` targets the service-network compose topology in this directory. DC9 runs the edge on host networking with backend host ports, so its cutover and rollback must use the host-port procedure in the runbook. The active production manifest must remain unchanged during staging validation. The reusable `dc9_switch_backend.py` controller follows that host-port procedure and leaves the drained color running when `--keep-old` is set.

The 2026-12-20 DC9 staging run used blue `19610`, green `19611`, frontend `19612`, and edge `19613`. Both colors and the scheduler stayed up after the final rollback. The production slot on `19510` and `19513` was not modified.


The real-gate follow-up passed paid text inference, SSE through edge reload, task and media continuity across rollback, and unique billing settlement. The WebSocket handshake survived edge reload, but no available real staging channel provided a compatible Responses WebSocket. Production promotion remains blocked until that upstream capability is available and re-tested.
