#!/usr/bin/env python3
"""Promote a warmed backend and gracefully retire the previous one.

The script changes only the edge upstream file. It never mutates the database,
and it aborts before cutover when the target instance is not ready.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parent
RUNTIME_FILE = ROOT / "runtime" / "current-upstream.conf"


def compose(compose_file: Path, *args: str, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess[str]:
    command = ["docker", "compose", "-f", str(compose_file), *args]
    return subprocess.run(command, check=check, text=True, capture_output=capture)


def exec_wget(compose_file: Path, service: str, path: str, token: str | None = None) -> dict:
    args = ["exec", "-T", service, "wget", "-q", "-O", "-"]
    if token is not None:
        args.extend(["--post-data=", "--header", f"X-Drain-Token: {token}"])
    args.append(f"http://127.0.0.1:3000{path}")
    result = compose(compose_file, *args, capture=True)
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"{service} returned invalid control JSON") from exc


def current_service() -> str:
    content = RUNTIME_FILE.read_text(encoding="utf-8")
    match = re.search(r"server\s+new-api-(blue|green):3000", content)
    if not match:
        raise RuntimeError(f"cannot determine current backend from {RUNTIME_FILE}")
    return f"new-api-{match.group(1)}"


def write_upstream(target: str) -> str:
    previous = RUNTIME_FILE.read_text(encoding="utf-8") if RUNTIME_FILE.exists() else ""
    RUNTIME_FILE.parent.mkdir(parents=True, exist_ok=True)
    content = "upstream api_backend {\n    server new-api-%s:3000;\n    keepalive 32;\n}\n" % target
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=RUNTIME_FILE.parent, delete=False) as handle:
        handle.write(content)
        temporary = Path(handle.name)
    temporary.replace(RUNTIME_FILE)
    return previous


def reload_edge(compose_file: Path) -> None:
    compose(compose_file, "exec", "-T", "edge", "nginx", "-s", "reload")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("target", choices=("blue", "green"))
    parser.add_argument("--compose-file", type=Path, default=ROOT / "docker-compose.yml")
    parser.add_argument("--drain-old", action="store_true", help="drain and stop the previous backend after cutover")
    parser.add_argument("--keep-old", action="store_true", help="keep the old backend after draining")
    parser.add_argument("--timeout", type=int, default=120, help="seconds to wait for active requests")
    parser.add_argument("--token", default=os.environ.get("DRAIN_CONTROL_TOKEN", ""))
    args = parser.parse_args()

    target_service = f"new-api-{args.target}"
    old_service = current_service()
    if target_service == old_service:
        print(f"already serving {args.target}")
        return 0
    if args.drain_old and not args.token:
        raise RuntimeError("--drain-old requires --token or DRAIN_CONTROL_TOKEN")

    ready = exec_wget(args.compose_file, target_service, "/_internal/ready")
    if ready.get("ready") is not True or ready.get("draining") is True:
        raise RuntimeError(f"{target_service} is not ready")

    previous = write_upstream(args.target)
    try:
        reload_edge(args.compose_file)
    except Exception:
        if previous:
            RUNTIME_FILE.write_text(previous, encoding="utf-8")
            try:
                reload_edge(args.compose_file)
            except Exception:
                pass
        raise

    print(f"edge switched to {args.target}")
    if not args.drain_old:
        return 0
    try:
        exec_wget(args.compose_file, old_service, "/_internal/drain", args.token)
        deadline = time.monotonic() + args.timeout
        while time.monotonic() < deadline:
            status = exec_wget(args.compose_file, old_service, "/_internal/status")
            if int(status.get("active_requests", 0)) == 0:
                break
            time.sleep(1)
        else:
            raise RuntimeError(f"{old_service} did not become idle within {args.timeout}s")
    except Exception:
        if previous:
            RUNTIME_FILE.write_text(previous, encoding="utf-8")
            try:
                reload_edge(args.compose_file)
                print("restored previous edge upstream after drain failure", file=sys.stderr)
            except Exception:
                print("failed to restore previous edge upstream", file=sys.stderr)
        raise

    if not args.keep_old:
        compose(args.compose_file, "stop", "--timeout", str(args.timeout), old_service)
        print(f"stopped {old_service}")
    else:
        print(f"left {old_service} drained for rollback")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        print(f"blue/green switch failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
