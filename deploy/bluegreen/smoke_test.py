#!/usr/bin/env python3
"""Strict staging smoke test for independent frontend and blue/green backends."""

from __future__ import annotations

import argparse
import json
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def request(url: str, method: str = "GET", headers: dict[str, str] | None = None, body: bytes | None = None) -> tuple[int, dict[str, str], bytes]:
    req = Request(url, method=method, headers=headers or {}, data=body)
    try:
        with urlopen(req, timeout=15) as response:
            return response.status, dict(response.headers), response.read()
    except HTTPError as exc:
        return exc.code, dict(exc.headers), exc.read()
    except URLError as exc:
        raise RuntimeError(f"request failed for {url}: {exc.reason}") from exc


def json_request(url: str, method: str = "GET", headers: dict[str, str] | None = None) -> tuple[int, dict[str, str], dict]:
    status, response_headers, body = request(url, method, headers)
    try:
        payload = json.loads(body.decode("utf-8"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{url} did not return JSON") from exc
    return status, response_headers, payload


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise RuntimeError(message)


def check_instance(name: str, base: str, expected_node_type: str) -> None:
    status, _, payload = json_request(f"{base}/_internal/live")
    expect(status == 200 and payload.get("live") is True, f"{name} live check failed")
    status, _, payload = json_request(f"{base}/_internal/ready")
    expect(status == 200 and payload.get("ready") is True, f"{name} ready check failed: {payload}")
    status, _, payload = json_request(f"{base}/_internal/status")
    expect(status == 200, f"{name} status check failed")
    for key in ("version", "node", "node_type", "active_requests", "draining"):
        expect(key in payload, f"{name} status omitted {key}")
    expect(payload.get("node_type") == expected_node_type, f"{name} node type is {payload.get('node_type')!r}, want {expected_node_type!r}")


def exercise_drain(base: str, token: str) -> None:
    status, _, _ = json_request(f"{base}/_internal/drain", "POST", {"X-Drain-Token": token})
    expect(status == 202, f"drain request returned {status}")
    status, _, _ = json_request(f"{base}/_internal/ready")
    expect(status == 503, "draining instance still reported ready")
    status, _, _ = request(f"{base}/api/status")
    expect(status == 503, "draining instance accepted a new application request")
    status, _, _ = json_request(f"{base}/_internal/drain", "DELETE", {"X-Drain-Token": token})
    expect(status == 200, f"drain clear returned {status}")
    status, _, _ = json_request(f"{base}/_internal/ready")
    expect(status == 200, "instance did not recover after drain clear")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edge", default="http://127.0.0.1:3000")
    parser.add_argument("--blue", default="http://127.0.0.1:3301")
    parser.add_argument("--green", default="http://127.0.0.1:3302")
    parser.add_argument("--exercise-drain", choices=("blue", "green"))
    parser.add_argument("--token")
    parser.add_argument("--expected-node-type", default="slave")
    args = parser.parse_args()

    for name, base in (("blue", args.blue.rstrip("/")), ("green", args.green.rstrip("/"))):
        check_instance(name, base, args.expected_node_type)

    status, _, body = request(f"{args.edge.rstrip('/')}/_edge/live")
    expect(status == 200 and b"edge ok" in body, "edge live check failed")
    status, _, body = request(f"{args.edge.rstrip('/')}/")
    frontend_body = body.lower()
    expect(status == 200 and (b"<html" in frontend_body or b"<!doctype html" in frontend_body), "independent frontend was not served by edge")
    status, _, payload = json_request(f"{args.edge.rstrip('/')}/api/status")
    expect(status == 200 and payload.get("success") is True, "edge API status check failed")

    if args.exercise_drain:
        expect(bool(args.token), "--exercise-drain requires --token")
        exercise_drain(args.blue if args.exercise_drain == "blue" else args.green, args.token)

    print("blue/green smoke passed")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError) as exc:
        print(f"blue/green smoke failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
