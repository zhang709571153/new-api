#!/usr/bin/env python3
"""Switch a host-network DC9 edge between blue and green backends.

The controller only changes the edge upstream file and drain state. It does not
change the database, stop a backend, or update the production authority.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path


def http_json(base_url: str, path: str, method: str = "GET", token: str = "") -> tuple[int, dict]:
    request = urllib.request.Request(base_url.rstrip("/") + path, method=method)
    if token:
        request.add_header("X-Drain-Token", token)
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            payload = response.read().decode("utf-8")
            return response.status, json.loads(payload)
    except urllib.error.HTTPError as exc:
        payload = exc.read().decode("utf-8")
        try:
            body = json.loads(payload)
        except json.JSONDecodeError:
            body = {"body": payload}
        return exc.code, body


def reload_edge(compose_file: Path, project: str) -> None:
    subprocess.run(
        ["docker", "compose", "-p", project, "-f", str(compose_file), "exec", "-T", "edge", "nginx", "-s", "reload"],
        check=True,
    )


def read_current(runtime_file: Path, upstreams: dict[str, str]) -> str:
    content = runtime_file.read_text(encoding="utf-8")
    matches = [color for color, upstream in upstreams.items() if f"server {upstream};" in content]
    if len(matches) != 1:
        raise RuntimeError(f"cannot determine current color from {runtime_file}")
    return matches[0]


def write_upstream(runtime_file: Path, upstream: str) -> str:
    previous = runtime_file.read_text(encoding="utf-8") if runtime_file.exists() else ""
    runtime_file.parent.mkdir(parents=True, exist_ok=True)
    content = "upstream api_backend {\n    server %s;\n    keepalive 32;\n}\n" % upstream
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=runtime_file.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    os.replace(temporary, runtime_file)
    return previous


def restore(runtime_file: Path, previous: str, compose_file: Path, project: str) -> None:
    if previous:
        runtime_file.write_text(previous, encoding="utf-8")
        reload_edge(compose_file, project)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("blue", "green"))
    parser.add_argument("--runtime-file", type=Path, required=True)
    parser.add_argument("--compose-file", type=Path, required=True)
    parser.add_argument("--project", required=True)
    parser.add_argument("--blue-url", required=True)
    parser.add_argument("--green-url", required=True)
    parser.add_argument("--blue-upstream", required=True)
    parser.add_argument("--green-upstream", required=True)
    parser.add_argument("--drain-old", action="store_true")
    parser.add_argument("--keep-old", action="store_true", help="document intent and leave the drained color running")
    parser.add_argument("--timeout", type=int, default=120)
    parser.add_argument("--token", default=os.environ.get("DRAIN_CONTROL_TOKEN", ""))
    args = parser.parse_args()

    if args.drain_old and not args.token:
        raise RuntimeError("--drain-old requires --token or DRAIN_CONTROL_TOKEN")

    urls = {"blue": args.blue_url, "green": args.green_url}
    upstreams = {"blue": args.blue_upstream, "green": args.green_upstream}
    current = read_current(args.runtime_file, upstreams)
    if current == args.target:
        print(f"already serving {args.target}")
        return 0

    status, ready = http_json(urls[args.target], "/_internal/ready")
    if status != 200 or ready.get("ready") is not True or ready.get("draining") is True:
        raise RuntimeError(f"{args.target} is not ready: HTTP {status} {ready}")

    previous = write_upstream(args.runtime_file, upstreams[args.target])
    try:
        reload_edge(args.compose_file, args.project)
    except Exception:
        restore(args.runtime_file, previous, args.compose_file, args.project)
        raise

    print(f"edge switched to {args.target}")
    if not args.drain_old:
        return 0

    try:
        status, drained = http_json(urls[current], "/_internal/drain", method="POST", token=args.token)
        if not (200 <= status < 300) or drained.get("draining") is not True:
            raise RuntimeError(f"{current} drain failed: HTTP {status} {drained}")
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            status, state = http_json(urls[current], "/_internal/status")
            if status == 200 and int(state.get("active_requests", 0)) == 0 and state.get("draining") is True:
                print(f"{current} drained")
                if args.keep_old:
                    print(f"left {current} running for rollback")
                return 0
            time.sleep(1)
        raise RuntimeError(f"{current} did not become idle within {args.timeout}s")
    except Exception:
        restore(args.runtime_file, previous, args.compose_file, args.project)
        http_json(urls[current], "/_internal/drain", method="DELETE", token=args.token)
        raise


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"DC9 blue/green switch failed: {exc}", file=os.sys.stderr)
        raise SystemExit(1)
