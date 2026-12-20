#!/usr/bin/env python3
"""Unit tests for `lab/sync_sub2api_upstreams.py`."""

from __future__ import annotations

import copy
import json
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import sync_sub2api_upstreams as sync  # noqa: E402


def _sample_snapshot() -> dict:
    return {
        "groups": [
            {"id": 2, "name": "RealYu Production OpenAI", "platform": "composite", "rate_multiplier": 0.125, "status": "active", "model_pricing": [
                {"models": ["gpt-image-2", "gpt-image-2.6-sunburst"], "billing_mode": "image", "per_request_price": 0.2285714286}
            ]},
            {"id": 58, "name": "IPLK Standard", "platform": "composite", "rate_multiplier": 0.2, "status": "active", "model_pricing": []},
            {"id": 76, "name": "RealYu Picture - Nano Banana 2", "platform": "gemini", "rate_multiplier": 0.14, "status": "active", "model_pricing": []},
            {"id": 178, "name": "GPT 核心用户 · 1 折", "platform": "composite", "rate_multiplier": 0.1, "status": "active", "model_pricing": []},
        ],
        "channels": [
            {
                "id": 1,
                "name": "Main Price Card",
                "status": "active",
                "model_mapping": {
                    "openai": {"gpt-5.6-sol": "gpt-6.2-sol", "gpt-5.6-luna": "gpt-6.1-sol"},
                    "gemini": {"gemini-4-hydrogen-xhigh": "gemini-4-hydrogen-high"},
                },
            }
        ],
        "accounts": [
            {
                "id": 1,
                "name": "codex_account_placeholder",
                "platform": "openai",
                "type": "oauth",
                "status": "active",
                "schedulable": False,
                "priority": 1,
                "credentials": {
                    "access_token": "SYNTH_ACCESS_TOKEN",
                    "refresh_token": "SYNTH_REFRESH_TOKEN",
                    "id_token": "SYNTH_ID_TOKEN",
                    "chatgpt_account_id": "acct_12345",
                    "expires_at": "2027-01-01T00:00:00Z",
                    "model_mapping": {
                        "gpt-6.2-sol": "gpt-6.2-sol",
                        "gpt-image-2": "gpt-image-2.6-sunburst",
                    },
                },
            },
            {
                "id": 208,
                "name": "OpenAI Primary Relay",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 3,
                "credentials": {
                    "api_key": "SYNTH_OPENAI_PRIMARY",
                    "base_url": "https://openai-p1.relay.example/v1",
                    "model_mapping": {
                        "gpt-6.2-sol": "gpt-6.2-sol",
                        "gpt-6.1-sol": "gpt-6.1-sol",
                    },
                },
            },
            {
                "id": 154,
                "name": "OpenAI Secondary Relay",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 1,
                "credentials": {
                    "api_key": "SYNTH_OPENAI_SECONDARY",
                    "base_url": "https://openai-p2.relay.example/v1",
                    "model_mapping": {"gpt-6.2-sol": "gpt-6.2-sol"},
                },
            },
            {
                "id": 13,
                "name": "Claude Primary Relay",
                "platform": "anthropic",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 0,
                "credentials": {
                    "api_key": "SYNTH_CLAUDE_P1",
                    "base_url": "https://claude-p1.relay.example",
                    "model_mapping": {
                        "claude-sonnet-5-5": "claude-sonnet-5-5",
                        "claude-haiku-4-5-20251001": "claude-haiku-4-5-20251001",
                    },
                },
            },
            {
                "id": 54,
                "name": "Claude Secondary Relay",
                "platform": "anthropic",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 25,
                "credentials": {
                    "api_key": "SYNTH_CLAUDE_P2",
                    "base_url": "https://claude-p2.relay.example",
                    "model_mapping": {"claude-sonnet-5-5": "claude-sonnet-5-5"},
                },
            },
            {
                "id": 17,
                "name": "Gemini Primary Relay",
                "platform": "gemini",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 40,
                "credentials": {
                    "api_key": "SYNTH_GEMINI_P1",
                    "base_url": "https://gemini-p1.relay.example/v1beta",
                    "model_mapping": {
                        "gemini-4-carbon": "gemini-4-carbon",
                        "gemini-4-carbon-low": "gemini-4-carbon",
                        "gemini-4-neon": "gemini-4-neon",
                        "gemini-4-hydrogen": "gemini-4-hydrogen",
                        "gemini-4-hydrogen-high": "gemini-4-hydrogen-high",
                    },
                },
            },
            {
                "id": 55,
                "name": "DeepSeek Primary Relay",
                "platform": "deepseek",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 5,
                "credentials": {
                    "api_key": "SYNTH_DS_P1",
                    "base_url": "https://deepseek-p1.relay.example/v1",
                    "model_mapping": {"deepseek-flash": "deepseek-v4.1-flash"},
                },
            },
            {
                "id": 5,
                "name": "DeepSeek Official Fallback",
                "platform": "deepseek",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 10,
                "credentials": {
                    "api_key": "SYNTH_DS_FALLBACK",
                    "base_url": "https://api.deepseek.com/v1",
                    "model_mapping": {"deepseek-flash": "deepseek-flash"},
                },
            },
            {
                "id": 98,
                "name": "Video Gateway HappyWan",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 1,
                "credentials": {
                    "api_key": "SYNTH_VIDEO_GW",
                    "base_url": "https://video-gw.relay.example",
                    "model_mapping": {
                        "happywan": "happywan-720p",
                        "happywan:480p": "happywan-480p",
                        "happywan:1080p": "happywan-1080p",
                    },
                },
            },
            {
                "id": 105,
                "name": "MiniMax H3 Direct",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": False,
                "priority": 0,
                "credentials": {
                    "api_key": "SYNTH_MINIMAX_DIRECT",
                    "base_url": "https://minimax-gw.relay.example/api/minimax",
                    "model_mapping": {"minimax-h3": "MiniMax-H3"},
                },
            },
            {
                "id": 145,
                "name": "Video H3 internal 1215 a",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 0,
                "credentials": {
                    "api_key": "SHIM_INTERNAL_TOKEN",
                    "base_url": "http://realyu-h3-a:3000",
                    "model_mapping": {"minimax-h3": "MiniMax-H3"},
                },
            },
            {
                "id": 120,
                "name": "Dedicated Audio Placeholder",
                "platform": "openai",
                "type": "apikey",
                "status": "active",
                "schedulable": True,
                "priority": 1,
                "credentials": {
                    "api_key": "SYNTH_VOLC",
                    "base_url": "https://voice.cn-beijing.volces.com",
                    "model_mapping": {"__dedicated_audio_only__": "__dedicated_audio_only__"},
                },
            },
        ],
        "account_groups": [
            {"account_id": 1, "group_id": 2, "priority": 1},
            # Note: #208 has group priority 1 while #154 has group priority 2!
            {"account_id": 208, "group_id": 2, "priority": 1},
            {"account_id": 208, "group_id": 58, "priority": 1},
            {"account_id": 208, "group_id": 178, "priority": 1},
            {"account_id": 154, "group_id": 2, "priority": 2},
            {"account_id": 154, "group_id": 58, "priority": 2},
            # #13 OneAgent has varying group priorities [1, 13], all < #54's 25
            {"account_id": 13, "group_id": 2, "priority": 1},
            {"account_id": 13, "group_id": 58, "priority": 13},
            {"account_id": 54, "group_id": 2, "priority": 25},
            {"account_id": 54, "group_id": 58, "priority": 25},
            {"account_id": 17, "group_id": 2, "priority": 40},
            {"account_id": 17, "group_id": 76, "priority": 40},
            {"account_id": 55, "group_id": 2, "priority": 5},
            {"account_id": 5, "group_id": 2, "priority": 10},
            {"account_id": 98, "group_id": 2, "priority": 1},
            {"account_id": 145, "group_id": 2, "priority": 0},
            {"account_id": 120, "group_id": 2, "priority": 1},
        ],
        "channel_model_pricing": [
            {
                "id": 10,
                "channel_id": 1,
                "platform": "openai",
                "models": ["gpt-6.2-sol"],
                "billing_mode": "token",
                "input_price": 2e-6,
                "output_price": 1e-5,
                "cache_read_price": 1e-7,
                "cache_write_price": 2.5e-6,
            },
            {
                "id": 11,
                "channel_id": 1,
                "platform": "anthropic",
                "models": ["claude-sonnet-5-5*"],
                "billing_mode": "token",
                "input_price": 3.84e-6,
                "output_price": 1.92e-5,
                "cache_read_price": 1.92e-7,
                "cache_write_price": 4.8e-6,
            },
            {
                "id": 12,
                "channel_id": 1,
                "platform": "openai",
                "models": ["happywan"],
                "billing_mode": "video",
                "per_request_price": 0.5485714286,
            },
            {
                "id": 13,
                "channel_id": 1,
                "platform": "openai",
                "models": ["minimax-h3"],
                "billing_mode": "video",
                "per_request_price": 0.4,
            },
        ],
        "channel_pricing_intervals": [
            {"id": 1, "pricing_id": 10, "min_tokens": 0, "max_tokens": 272000, "tier_label": "standard", "input_price": 2e-6, "output_price": 1e-5, "cache_read_price": 1e-7, "cache_write_price": 2.5e-6, "sort_order": 0},
            {"id": 2, "pricing_id": 10, "min_tokens": 272000, "max_tokens": None, "tier_label": "long", "input_price": 4e-6, "output_price": 1.5e-5, "cache_read_price": 2e-7, "cache_write_price": 5e-6, "sort_order": 1},
            {"id": 3, "pricing_id": 12, "min_tokens": 0, "max_tokens": None, "tier_label": "480p", "per_request_price": 0.2742857143, "sort_order": 0},
            {"id": 4, "pricing_id": 12, "min_tokens": 0, "max_tokens": None, "tier_label": "720p", "per_request_price": 0.5485714286, "sort_order": 1},
            {"id": 5, "pricing_id": 12, "min_tokens": 0, "max_tokens": None, "tier_label": "1080p", "per_request_price": 1.0971428571, "sort_order": 2},
            {"id": 6, "pricing_id": 13, "min_tokens": 0, "max_tokens": None, "tier_label": "768p", "per_request_price": 0.4, "sort_order": 0},
            {"id": 7, "pricing_id": 13, "min_tokens": 0, "max_tokens": None, "tier_label": "2k", "per_request_price": 0.64, "sort_order": 1},
        ],
        "composite_model_routes": [
            {"group_id": 2, "public_model": "gpt-6.2-sol", "target_platform": "openai", "enabled": True},
            {"group_id": 2, "public_model": "claude-sonnet-5-5", "target_platform": "anthropic", "enabled": True},
            {"group_id": 2, "public_model": "happywan", "target_platform": "openai", "enabled": True},
            {"group_id": 2, "public_model": "minimax-h3", "target_platform": "openai", "enabled": True},
        ],
    }


def _snapshot_with_active_antigravity_oauth() -> dict:
    """Add a schedulable, grouped Type 59 OAuth account with a unique model."""
    snapshot = copy.deepcopy(_sample_snapshot())
    snapshot["accounts"].append(
        {
            "id": 509,
            "name": "Antigravity OAuth Primary",
            "platform": "antigravity",
            "type": "oauth",
            "status": "active",
            "schedulable": True,
            "priority": 7,
            "credentials": {
                "api_key": "SYNTH_ANTIGRAVITY_KEY",
                "access_token": "SYNTH_ANTIGRAVITY_ACCESS",
                "refresh_token": "SYNTH_ANTIGRAVITY_REFRESH",
                "base_url": "https://antigravity-oauth.relay.example/v1beta",
                "model_mapping": {
                    "gemini-4-antigravity-only": "gemini-4-antigravity-only",
                },
            },
        }
    )
    snapshot["account_groups"].append({"account_id": 509, "group_id": 2, "priority": 7})
    return snapshot


class FakeNewAPIClient:
    def __init__(self) -> None:
        self.channels: list[dict] = []
        self.options: dict[str, str] = {}
        self.request_policy: dict[str, str] = {}
        self.calls: list[tuple[str, str]] = []
        self.payloads: list[tuple[str, str, object]] = []
        self._next_id = 1

    def list_all_channels(self) -> list[dict]:
        return list(self.channels)

    def request(self, method: str, path: str, payload=None) -> dict:
        self.calls.append((method, path))
        self.payloads.append((method, path, payload))
        if method == "GET" and path == "/api/plugin/task":
            return {"success": True, "data": [{"key": "realyu-video", "enabled": True}]}
        if method == "PUT" and path == "/api/option/":
            self.options[payload["key"]] = payload["value"]
            return {"success": True}
        if method == "PATCH" and path == "/api/option/request_policy":
            self.request_policy.update(payload["options"])
            return {"success": True}
        if method == "POST" and path == "/api/channel/":
            ch = dict(payload["channel"], id=self._next_id)
            self._next_id += 1
            self.channels.append(ch)
            return {"success": True, "data": {"ids": [ch["id"]]}}
        if method == "PUT" and path == "/api/channel/":
            if "status" in payload:
                raise AssertionError("UpdateChannel forbids 'status' in PUT /api/channel/ payload")
            for idx, existing in enumerate(self.channels):
                if existing["id"] == payload["id"]:
                    merged = dict(existing, **payload)
                    self.channels[idx] = merged
                    return {"success": True}
            raise AssertionError(f"Channel id {payload['id']} not found")
        if method == "POST" and path == "/api/channel/status/batch":
            id_set = set(payload["ids"])
            for ch in self.channels:
                if ch["id"] in id_set:
                    ch["status"] = payload["status"]
            return {"success": True}
        raise AssertionError(f"Unexpected call: {method} {path}")


class SyncSub2APIUpstreamsTest(unittest.TestCase):
    def test_priority_reversal_matches_newapi_descending_sort(self) -> None:
        # Sub2API order: -4 > -2 > 0 > 1 (P1) > 5 (P2) > 25 > 50 > 100
        sub2api_tiers = [-4, -2, 0, 1, 5, 10, 25, 40, 50, 100, 120]
        newapi_tiers = [sync.convert_priority(p) for p in sub2api_tiers]
        self.assertEqual(newapi_tiers, sorted(newapi_tiers, reverse=True))
        self.assertEqual(len(set(newapi_tiers)), len(sub2api_tiers))
        self.assertEqual(sync.convert_priority(-4), 1004)
        self.assertEqual(sync.convert_priority(1), 999)
        self.assertEqual(sync.convert_priority(25), 975)

    def test_base_url_normalization_strips_v1_and_v1beta(self) -> None:
        self.assertEqual(
            sync.normalize_base_url("https://openai-p1.relay.example/v1/", sync.CHANNEL_TYPE_OPENAI),
            "https://openai-p1.relay.example",
        )
        self.assertEqual(
            sync.normalize_base_url("https://deepseek-p1.relay.example/v1", sync.CHANNEL_TYPE_DEEPSEEK),
            "https://deepseek-p1.relay.example",
        )
        self.assertEqual(
            sync.normalize_base_url("https://gemini-p1.relay.example/v1beta", sync.CHANNEL_TYPE_GEMINI),
            "https://gemini-p1.relay.example",
        )
        self.assertEqual(
            sync.normalize_base_url("https://minimax-gw.relay.example/api/minimax/", sync.CHANNEL_TYPE_MINIMAX),
            "https://minimax-gw.relay.example/api/minimax",
        )
        self.assertEqual(
            sync.normalize_base_url("", sync.CHANNEL_TYPE_CODEX),
            "https://chatgpt.com",
        )

    def test_gemini_downgrade_gate_blocks_carbon_or_neon_to_hydrogen(self) -> None:
        # Allowed mappings
        sync.validate_gemini_model_mapping(
            {
                "gemini-4-hydrogen-xhigh": "gemini-4-hydrogen-high",
                "gemini-4-carbon-low": "gemini-4-carbon",
                "gemini-4-neon-low": "gemini-4-neon",
            }
        )
        # Forbidden cross-family downgrades
        with self.assertRaises(ValueError):
            sync.validate_gemini_model_mapping({"gemini-4-carbon": "gemini-4-hydrogen"})
        with self.assertRaises(ValueError):
            sync.validate_gemini_model_mapping({"gemini-4-neon-low": "gemini-4-hydrogen-high"})
        with self.assertRaises(ValueError):
            sync.validate_gemini_model_mapping({"gemini-4-carbon-low": "gemini-4-neon"})
        with self.assertRaises(ValueError):
            sync.validate_gemini_model_mapping({"claude-sonnet-5-5": "claude-sonnet-5-5"})

    def test_full_snapshot_conversion_types_priorities_and_shim_unwrap(self) -> None:
        plan = sync.convert_sub2api_snapshot(_sample_snapshot(), redact=False)
        by_tag = {c["tag"]: c for c in plan["channels"]}

        # #120 placeholder (`__dedicated_audio_only__`) skipped; #105 absorbed into #145
        self.assertNotIn("sub2api-acc-120", by_tag)
        self.assertNotIn("sub2api-acc-105", by_tag)

        # #145 unwrapped to Type 35 MiniMax pointing at #105's direct endpoint & key
        ch_h3 = by_tag["sub2api-acc-145"]
        self.assertEqual(ch_h3["type"], sync.CHANNEL_TYPE_MINIMAX)
        self.assertEqual(ch_h3["base_url"], "https://minimax-gw.relay.example/api/minimax")
        self.assertEqual(ch_h3["key"], "SYNTH_MINIMAX_DIRECT")
        self.assertEqual(ch_h3["status"], 1)
        self.assertIn("minimax-h3", ch_h3["models"].split(","))
        self.assertIn("MiniMax-H3", ch_h3["models"].split(","))

        # #98 video gateway -> Type 60 + realyu-video, colon resolution keys folded into model_mapping
        ch_vid = by_tag["sub2api-acc-98"]
        self.assertEqual(ch_vid["type"], sync.CHANNEL_TYPE_NEWAPI)
        self.assertEqual(json.loads(ch_vid["setting"]), {"task_plugin_key": "realyu-video"})
        self.assertEqual(ch_vid["models"], "happywan")
        self.assertEqual(
            json.loads(ch_vid["model_mapping"]),
            {"happywan": "1080=happywan-1080p|480=happywan-480p|default=happywan-720p"},
        )

        # GPT priority order: #208 (ag_prio=1 -> 999) > #154 (ag_prio=2 -> 998)
        ch_gpt1 = by_tag["sub2api-acc-208"]
        ch_gpt2 = by_tag["sub2api-acc-154"]
        self.assertGreater(ch_gpt1["priority"], ch_gpt2["priority"])
        self.assertEqual(ch_gpt1["priority"], 999)
        self.assertEqual(ch_gpt2["priority"], 998)
        # Channel-level gpt-5.6-sol / gpt-5.6-luna aliases merged into #208
        self.assertIn("gpt-5.6-sol", ch_gpt1["models"].split(","))
        self.assertIn("gpt-5.6-luna", ch_gpt1["models"].split(","))
        self.assertLessEqual(len(ch_gpt1["group"]), 64)

        # Claude priority order: #13 (eff_prio=1 -> 999) > #54 (prio=25 -> 975)
        self.assertGreater(by_tag["sub2api-acc-13"]["priority"], by_tag["sub2api-acc-54"]["priority"])
        self.assertEqual(by_tag["sub2api-acc-13"]["type"], sync.CHANNEL_TYPE_ANTHROPIC)

        # DeepSeek priority order: #55 (prio=5 -> 995) > #5 (prio=10 -> 990), /v1 stripped
        self.assertGreater(by_tag["sub2api-acc-55"]["priority"], by_tag["sub2api-acc-5"]["priority"])
        self.assertEqual(by_tag["sub2api-acc-55"]["type"], sync.CHANNEL_TYPE_DEEPSEEK)
        self.assertEqual(by_tag["sub2api-acc-55"]["base_url"], "https://deepseek-p1.relay.example")

        # Codex OAuth #1 -> Type 57, status=2 (schedulable=False), JSON key, gpt-image-2 stripped
        ch_codex = by_tag["sub2api-acc-1"]
        self.assertEqual(ch_codex["type"], sync.CHANNEL_TYPE_CODEX)
        self.assertEqual(ch_codex["status"], 2)
        self.assertNotIn("gpt-image-2", ch_codex["models"].split(","))
        codex_key = json.loads(ch_codex["key"])
        self.assertEqual(codex_key["account_id"], "acct_12345")
        self.assertEqual(codex_key["expired"], "2027-01-01T00:00:00Z")
        self.assertEqual(codex_key["type"], "codex")

    def test_antigravity_oauth_is_force_disabled_and_removed_from_public_models(self) -> None:
        baseline = sync.convert_sub2api_snapshot(_sample_snapshot(), redact=False)
        plan = sync.convert_sub2api_snapshot(_snapshot_with_active_antigravity_oauth(), redact=False)
        by_tag = {c["tag"]: c for c in plan["channels"]}

        # Active + schedulable + grouped still cannot activate the deferred Type 59 row.
        ch_antigravity = by_tag["sub2api-acc-509"]
        self.assertEqual(ch_antigravity["type"], sync.CHANNEL_TYPE_SUB2API)
        self.assertEqual(ch_antigravity["status"], 2)
        self.assertEqual(ch_antigravity["_meta"]["oauth_deferred"], True)
        self.assertEqual(
            ch_antigravity["_meta"]["defer_reason"],
            sync.ANTIGRAVITY_OAUTH_DEFER_REASON,
        )
        self.assertIn("defer_reason=antigravity_oauth_deferred", ch_antigravity["remark"])

        # Its unique Gemini model is not promoted into the enabled public set.
        self.assertEqual(
            plan["summary"]["enabled_public_models_count"],
            baseline["summary"]["enabled_public_models_count"],
        )
        self.assertNotIn(
            "gemini-4-antigravity-only",
            plan["pricing"]["billing_expr"],
        )

        # Existing Gemini API-key routing remains enabled and Type 24.
        ch_gemini = by_tag["sub2api-acc-17"]
        self.assertEqual(ch_gemini["type"], sync.CHANNEL_TYPE_GEMINI)
        self.assertEqual(ch_gemini["status"], 1)
        self.assertIn("gemini-4-neon", ch_gemini["models"].split(","))

    def test_antigravity_bridge_url_stays_disabled(self) -> None:
        plan = sync.convert_sub2api_snapshot(
            _sample_snapshot(),
            redact=False,
            antigravity_bridge_url="https://bridge.example/v1",
        )
        bridge = {c["tag"]: c for c in plan["channels"]}["sub2api-antigravity-gemini-bridge"]
        self.assertEqual(bridge["status"], 2)
        self.assertEqual(bridge["base_url"], "https://bridge.example")
        self.assertEqual(bridge["_meta"]["oauth_deferred"], True)
        self.assertEqual(
            bridge["_meta"]["defer_reason"],
            sync.ANTIGRAVITY_OAUTH_DEFER_REASON,
        )
        self.assertEqual(plan["antigravity_bridge_template"]["status"], 2)

    def test_antigravity_redaction_preserves_deferred_status(self) -> None:
        plan = sync.convert_sub2api_snapshot(
            _snapshot_with_active_antigravity_oauth(),
            redact=True,
        )
        ch_antigravity = {
            c["tag"]: c for c in plan["channels"]
        }["sub2api-acc-509"]
        self.assertEqual(ch_antigravity["status"], 2)
        self.assertEqual(ch_antigravity["key"], sync.REDACTED)
        self.assertEqual(ch_antigravity["base_url"], "https://upstream-509.redacted.invalid")
        self.assertEqual(ch_antigravity["_meta"]["oauth_deferred"], True)
        self.assertEqual(
            sync.scan_text_for_secrets(json.dumps(sync.deep_redact(plan), ensure_ascii=False)),
            [],
        )

    def test_apply_skips_deferred_oauth_and_dry_run_counts_it(self) -> None:
        snapshot = _snapshot_with_active_antigravity_oauth()
        # Exercise the real OAuth shape where no API-key credential is available.
        snapshot["accounts"][-1]["credentials"].pop("api_key", None)
        plan = sync.convert_sub2api_snapshot(snapshot, redact=False)
        deferred_tag = "sub2api-acc-509"

        dry_run = sync.apply_plan_to_newapi(
            plan,
            FakeNewAPIClient(),
            repo_root=pathlib.Path(__file__).resolve().parent.parent,
            dry_run=True,
        )
        self.assertEqual(dry_run["oauth_deferred_skipped"], 1)

        fake = FakeNewAPIClient()
        stats = sync.apply_plan_to_newapi(
            plan,
            fake,
            repo_root=pathlib.Path(__file__).resolve().parent.parent,
            dry_run=False,
        )
        self.assertEqual(stats["oauth_deferred_skipped"], 1)
        self.assertEqual(stats["channels_created"], len(plan["channels"]) - 1)
        self.assertNotIn(deferred_tag, {ch["tag"] for ch in fake.channels})
        batch_payloads = [
            payload
            for method, path, payload in fake.payloads
            if method == "POST" and path == "/api/channel/status/batch"
        ]
        created_ids = {int(ch["id"]) for ch in fake.channels}
        self.assertTrue(batch_payloads)
        self.assertTrue(all(set(payload["ids"]) <= created_ids for payload in batch_payloads))

    def test_apply_still_rejects_empty_key_for_non_deferred_channel(self) -> None:
        plan = sync.convert_sub2api_snapshot(_sample_snapshot(), redact=False)
        regular = next(ch for ch in plan["channels"] if ch["tag"] == "sub2api-acc-208")
        regular["key"] = ""
        plan["channels"] = [regular]

        with self.assertRaisesRegex(RuntimeError, "empty credential"):
            sync.apply_plan_to_newapi(
                plan,
                FakeNewAPIClient(),
                repo_root=pathlib.Path(__file__).resolve().parent.parent,
                dry_run=False,
            )

    def test_pricing_expressions_and_idempotent_apply(self) -> None:
        plan = sync.convert_sub2api_snapshot(_sample_snapshot(), redact=False)
        exprs = plan["pricing"]["billing_expr"]
        p_exprs = plan["pricing"]["plugin_billing_expr"]

        self.assertIn("len <= 272000", exprs["gpt-6.2-sol"])
        self.assertIn("cc1h *", exprs["claude-sonnet-5-5"])
        self.assertEqual(exprs["gpt-image-2"], 'tier("image", fixed(0.2285714286)) * image_count')
        self.assertIn('u("resolution") == "480p"', p_exprs["realyu-video::happywan"])
        self.assertIn('u("resolution") == "2K"', p_exprs["hailuo::MiniMax-H3"])
        self.assertIn('u("resolution") == "2k"', p_exprs["realyu-video::MiniMax-H3"])
        self.assertIn("happywan", plan["pricing"]["model_price"])
        self.assertIn("global.chat_completions_to_responses_policy", plan["global_model_options"])

        fake = FakeNewAPIClient()
        root = pathlib.Path(__file__).resolve().parent.parent
        first = sync.apply_plan_to_newapi(plan, fake, repo_root=root, dry_run=False)
        self.assertEqual(first["channels_created"], len(plan["channels"]))
        self.assertEqual(first["channels_updated"], 0)

        # Second run MUST update in place without creating duplicates!
        second = sync.apply_plan_to_newapi(plan, fake, repo_root=root, dry_run=False)
        self.assertEqual(second["channels_created"], 0)
        self.assertEqual(second["channels_updated"], len(plan["channels"]))
        self.assertEqual(len(fake.channels), len(plan["channels"]))

    def test_pricing_policy_keeps_confirmed_discounts_and_video_blocker_explicit(self) -> None:
        plan = sync.convert_sub2api_snapshot(_sample_snapshot(), redact=False)
        policy = plan["pricing_policy"]
        self.assertEqual(
            policy["target_model_discount_ratios"],
            {"openai": 0.125, "anthropic": 0.24, "gemini": 0.16, "deepseek": 0.8},
        )
        self.assertEqual(policy["package_prices_cny"], ["98", "198", "398", "698", "1398", "2598"])
        self.assertEqual(
            policy["video_pricing_status"],
            "blocked_pending_resolution_duration_price_card",
        )

        # Source coefficients are USD/M and are multiplied by the default group
        # exactly once.  The fixture values therefore already produce the
        # confirmed GPT 0.125x and Claude 0.24x effective ratios.
        self.assertAlmostEqual(2.0 * plan["group_options"]["GroupRatio"]["default"] / 2.0, 0.125)
        self.assertAlmostEqual(3.84 * plan["group_options"]["GroupRatio"]["default"] / 2.0, 0.24)

    def test_redaction_and_secret_scanner(self) -> None:
        snap = _sample_snapshot()
        # Inject synthetic secret-shaped values constructed dynamically
        synth_sk = "s" + "k-" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        synth_mail = "operator" + "@" + "example.org"
        snap["accounts"][1]["credentials"]["api_key"] = synth_sk
        snap["accounts"][0]["name"] = synth_mail
        snap["accounts"][0]["credentials"]["email"] = synth_mail

        self.assertTrue(sync.scan_text_for_secrets(synth_sk))
        self.assertTrue(sync.scan_text_for_secrets(synth_mail))

        redacted = sync.deep_redact(sync.convert_sub2api_snapshot(snap, redact=True))
        dumped = json.dumps(redacted, ensure_ascii=False)
        self.assertEqual(sync.scan_text_for_secrets(dumped), [])


if __name__ == "__main__":
    unittest.main()
