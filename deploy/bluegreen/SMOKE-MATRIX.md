# Blue/green smoke matrix

The automated `smoke_test.py` covers process liveness, dependency readiness, edge frontend delivery, edge API delivery, control-token authorization, drain rejection, and drain recovery. The following cases remain mandatory because they require a real authenticated request or a long-lived connection.

## Test data

- One staging user and one staging API key with a small positive balance.
- One text model with a deterministic short response.
- One streaming request with a unique client request ID.
- One task or media request when task routing is enabled.
- Access to backend logs and the database usage log.
- A check that only `new-api-scheduler` has `NODE_TYPE=master` and blue and green run with `NODE_TYPE=slave`.

## Procedure

1. Start blue and green against the same staging PostgreSQL, Redis, secrets, and data storage.
2. Run `python deploy/bluegreen/smoke_test.py`.
3. Start a non-streaming request through the edge and record request ID, usage log ID, and balance delta.
4. Start a streaming request and leave it active.
5. Promote the other color with `switch_backend.py` while the stream is active.
6. Verify the stream reaches its terminal event, then repeat a new request through the edge.
7. Verify exactly one usage log and one balance mutation per request.
8. Exercise a task submission before promotion and task fetch after promotion.
9. Repeat the promotion in the opposite direction to verify rollback.
10. Stop the old color only after active request count is zero.

## Failure cases

- Kill the target before readiness and verify the edge remains on the old color.
- Make the target readiness check fail and verify promotion aborts without changing `current-upstream.conf`.
- Force an Nginx reload error and verify the previous upstream is restored.
- Send a request without the drain token and verify it receives HTTP 401.
- Drain a color and verify new application requests receive HTTP 503 while `/_internal/live` remains HTTP 200.
- Interrupt a long stream during the final timeout and record the bounded client error. A forced timeout is a failed release for the no-interruption requirement.

## DC9 baseline evidence from 2026-12-20

The isolated DC9 slot passed these infrastructure checks.

| Case | Result |
|---|---|
| Compose graph validation | PASS |
| Blue and green liveness and readiness | PASS |
| Edge API and frontend delivery | PASS |
| Drain rejection and recovery | PASS |
| Blue to green cutover | PASS |
| Green to blue rollback | PASS |
| Frontend-only restart with unchanged backend IDs and start times | PASS |
| Paid text inference | PASS |
| Real SSE through edge reload | PASS |
| WebSocket edge handshake and reload | PASS |
| Real upstream Responses WebSocket | BLOCKED_UPSTREAM_UNSUPPORTED |
| Task and media continuity across rollback | PASS |
| Billing unique settlement | PASS |

DC9 runs the edge with host networking and backend host ports. Use [DC9-RUNBOOK.md](./DC9-RUNBOOK.md) for its atomic upstream replacement and reload sequence. The generic `switch_backend.py` assumes service-network addressing and is not a drop-in controller for the DC9 compose file.
