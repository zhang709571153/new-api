#!/usr/bin/env python3
"""Fail-closed readback check for the confirmed public subscription price card.

The snapshot may be emitted with a diagnostic preamble by the read-only export
tool, so the loader accepts the same leading text format as the upstream sync
script.  This command never rewrites plans.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import sys

import migrate_sub2api_db as etl


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Verify the six confirmed CNY subscription price points before cutover."
    )
    parser.add_argument(
        "--input-json",
        type=pathlib.Path,
        required=True,
        help="Sub2API snapshot JSON, optionally preceded by a diagnostic preamble",
    )
    args = parser.parse_args(argv)

    raw = args.input_json.read_text(encoding="utf-8")
    try:
        start = raw.index("{")
        snapshot = json.loads(raw[start:])
    except (ValueError, json.JSONDecodeError) as exc:
        raise SystemExit(f"Cannot parse snapshot JSON: {exc}") from exc

    result = etl.reconcile_subscription_price_catalog(snapshot)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["passed"] else 2


if __name__ == "__main__":
    sys.exit(main())
