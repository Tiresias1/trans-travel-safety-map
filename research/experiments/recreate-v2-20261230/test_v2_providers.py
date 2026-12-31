#!/usr/bin/env python3
"""Offline tests for v2_providers.py (TASK B, recreate-v2-20261230).

Deterministic, $0, no network: the openrouter urllib helper is exercised
only through fakes (urllib.request.urlopen is monkeypatched); no real
HTTP request is ever made and no key material is read. Run with:

    python3 test_v2_providers.py        # or: python3 -m pytest test_v2_providers.py
"""
from __future__ import annotations

import json
import sys
import unittest
import urllib.request
from decimal import Decimal
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import v2_providers as VP  # noqa: E402


class FakeResponse:
    """Context-manager fake for urllib.request.urlopen."""

    def __init__(self, payload: dict):
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self):
        return self._raw

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _good_payload(cost=0.000123):
    return {
        "choices": [{
            "finish_reason": "stop",
            "message": {"role": "assistant", "content": "fake reply"},
        }],
        "usage": {
            "cost": cost,
            "prompt_tokens": 120,
            "completion_tokens": 40,
            "completion_tokens_details": {"reasoning_tokens": 12},
        },
    }


class TestRegistry(unittest.TestCase):
    """Registry contains exactly the verified lanes + the excluded lane."""

    def test_exact_lane_set(self):
        ids = {lane.lane_id for lane in VP.LANES}
        self.assertEqual(ids, {
            "mistral-vibe-flash-low",
            "mistral-vibe-flash-high",
            "mistral-vibe-nano-high",
            "deepseek-v4.1-flash-1214-high",
            "meta-muse-ember-1.1-high",
            "mistral-endpoint-flash-high",
        })
        self.assertEqual(len(VP.LANES), 6)

    def test_verified_and_excluded_partition(self):
        verified = {lane.lane_id for lane in VP.verified_lanes()}
        excluded = {lane.lane_id for lane in VP.excluded_lanes()}
        self.assertEqual(verified, {
            "mistral-vibe-flash-low",
            "mistral-vibe-flash-high",
            "mistral-vibe-nano-high",
            "deepseek-v4.1-flash-1214-high",
            "meta-muse-ember-1.1-high",
        })
        self.assertEqual(excluded, {"mistral-endpoint-flash-high"})
        self.assertEqual(len(verified) + len(excluded), len(VP.LANES))

    def test_model_ids_pinned_as_dispatched(self):
        # Exact id strings as dispatched in the verified probes (P01-P06).
        self.assertEqual(VP.get_lane("mistral-vibe-flash-low").model,
                         "mistral-vibe/mistral-5-flash")
        self.assertEqual(VP.get_lane("mistral-vibe-flash-high").model,
                         "mistral-vibe/mistral-5-flash")
        self.assertEqual(VP.get_lane("mistral-vibe-nano-high").model,
                         "mistral-vibe/mistral-5-nano")
        self.assertEqual(VP.get_lane("deepseek-v4.1-flash-1214-high").model,
                         "deepseek/deepseek-v4.1-flash-1214")
        self.assertEqual(VP.get_lane("meta-muse-ember-1.1-high").model,
                         "meta/muse-ember-1.1")
        self.assertEqual(VP.get_lane("mistral-endpoint-flash-high").model,
                         "mistral/mistral-5-flash")

    def test_v2_pins_not_legacy_pins(self):
        # Known repo discrepancy: legacy provider_models.py pins
        # deepseek-v4.1-flash-1017 and meta/muse-ember (no -1.1); V2 pins
        # -1214 and muse-ember-1.1. Guard against silent regression.
        models = {lane.model for lane in VP.LANES}
        self.assertNotIn("deepseek/deepseek-v4.1-flash-1017", models)
        self.assertNotIn("meta/muse-ember", models)
        self.assertNotIn("deepseek/deepseek-v4.1-flash", models)

    def test_routes(self):
        for lane_id in ("mistral-vibe-flash-low", "mistral-vibe-flash-high",
                        "mistral-vibe-nano-high"):
            self.assertEqual(VP.get_lane(lane_id).provider_route,
                             "pi-subagent")
        for lane_id in ("deepseek-v4.1-flash-1214-high",
                        "meta-muse-ember-1.1-high"):
            self.assertEqual(VP.get_lane(lane_id).provider_route, "openrouter")

    def test_excluded_lane_marked_with_reason(self):
        lane = VP.get_lane("mistral-endpoint-flash-high")
        self.assertEqual(lane.status, "excluded")
        self.assertIn("EXCLUDED", lane.notes)
        self.assertIn("P06", lane.notes)
        self.assertIn("garbled", lane.notes)

    def test_unknown_lane_fails_closed(self):
        with self.assertRaises(VP.ProviderConfigError):
            VP.get_lane("no-such-lane")

    def test_thinking_suffixes(self):
        self.assertEqual(VP.get_lane("mistral-vibe-flash-low").thinking_allowed,
                         ("low",))
        self.assertEqual(VP.get_lane("mistral-vibe-flash-high").thinking_allowed,
                         ("high",))
        self.assertEqual(VP.get_lane("deepseek-v4.1-flash-1214-high")
                         .thinking_allowed, ("high",))


def _code_string_constants(path: Path) -> list:
    """String constants in *code* (docstrings excluded) via AST."""
    import ast
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docstrings = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef,
                             ast.AsyncFunctionDef, ast.ClassDef)):
            first = node.body[0] if node.body else None
            if (isinstance(first, ast.Expr)
                    and isinstance(first.value, ast.Constant)
                    and isinstance(first.value.value, str)):
                docstrings.add(id(first.value))
    return [node.value for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and id(node) not in docstrings]


class TestNoKeyFile(unittest.TestCase):
    """The V2 module must never read a key file in CODE (legacy tools read
    /tmp/.openrouter_key; V2 reads OPENROUTER_KEY env only). Prose in
    docstrings/comments may *mention* the legacy path; code must not."""

    def test_no_key_file_path_in_code(self):
        constants = _code_string_constants(
            Path(VP.__file__).resolve())
        joined = chr(10).join(constants)
        self.assertNotIn("/tmp/", joined)
        self.assertNotIn(".openrouter_key", joined)
        self.assertNotIn("KEY_FILE", joined)

    def test_no_file_reads_in_key_path(self):
        # openrouter_key must not touch the filesystem at all.
        with mock.patch.object(Path, "read_text",
                               side_effect=AssertionError("file read")):
            self.assertEqual(
                VP.openrouter_key({"OPENROUTER_KEY": "env-key"}), "env-key")


class TestKeyHandling(unittest.TestCase):
    def test_missing_env_key_fails_closed(self):
        with self.assertRaises(VP.CredentialError) as ctx:
            VP.openrouter_key({})
        self.assertIn("OPENROUTER_KEY", str(ctx.exception))

    def test_empty_env_key_fails_closed(self):
        with self.assertRaises(VP.CredentialError):
            VP.openrouter_key({"OPENROUTER_KEY": ""})
        with self.assertRaises(VP.CredentialError):
            VP.openrouter_key({"OPENROUTER_KEY": "   "})

    def test_env_key_returned(self):
        self.assertEqual(
            VP.openrouter_key({"OPENROUTER_KEY": "  secret  "}), "secret")

    def test_has_credential(self):
        self.assertFalse(VP.has_openrouter_credential({}))
        self.assertTrue(VP.has_openrouter_credential(
            {"OPENROUTER_KEY": "k"}))

    def test_call_openrouter_missing_key_never_reaches_network(self):
        spec = VP.CallSpec(model="meta/muse-ember-1.1", effort="high",
                           max_tokens=100, system="s", user="u")
        with mock.patch.object(
                urllib.request, "urlopen",
                side_effect=AssertionError("network attempted")):
            with self.assertRaises(VP.CredentialError):
                VP.call_openrouter(spec, environ={})


class TestPiSubagentRoute(unittest.TestCase):
    """mistral-vibe lanes raise the route error; no silent fallback."""

    def _spec(self):
        return VP.CallSpec(model="mistral-vibe/mistral-5-flash",
                           effort="high", max_tokens=100,
                           system="s", user="u")

    def test_pi_subagent_lane_raises_not_implemented_route(self):
        for lane_id in ("mistral-vibe-flash-low",
                        "mistral-vibe-flash-high",
                        "mistral-vibe-nano-high"):
            with self.subTest(lane=lane_id):
                with mock.patch.object(
                        urllib.request, "urlopen",
                        side_effect=AssertionError("network attempted")):
                    with self.assertRaises(VP.NotImplementedRoute) as ctx:
                        VP.call_lane(self._spec(), lane_id, environ={})
                self.assertIn("MCP bridge", str(ctx.exception))

    def test_excluded_lane_cannot_be_dispatched(self):
        with self.assertRaises(VP.ProviderConfigError):
            VP.call_lane(self._spec(), "mistral-endpoint-flash-high",
                         environ={"OPENROUTER_KEY": "k"})

    def test_spec_for_lane_rejects_excluded_lane(self):
        with self.assertRaises(VP.ProviderConfigError):
            VP.spec_for_lane("mistral-endpoint-flash-high", "high", 100,
                            "s", "u")

    def test_spec_for_lane_rejects_unverified_effort(self):
        # :max is listed in AGENTS.md but not probe-verified for flash.
        with self.assertRaises(VP.ProviderConfigError):
            VP.spec_for_lane("mistral-vibe-flash-high", "max", 100,
                            "s", "u")

    def test_spec_for_lane_builds_pinned_spec(self):
        spec = VP.spec_for_lane("meta-muse-ember-1.1-high", "high", 8000,
                                "sys", "usr")
        self.assertEqual(spec.model, "meta/muse-ember-1.1")
        self.assertEqual(spec.effort, "high")
        self.assertEqual(spec.max_tokens, 8000)

    def test_spec_for_lane_rejects_bad_max_tokens(self):
        with self.assertRaises(VP.ProviderConfigError):
            VP.spec_for_lane("meta-muse-ember-1.1-high", "high", 0,
                            "s", "u")


class TestEffortSuffixParsing(unittest.TestCase):
    def test_known_suffixes(self):
        cases = {
            "mistral-vibe/mistral-5-flash:low":
                ("mistral-vibe/mistral-5-flash", "low"),
            "mistral-vibe/mistral-5-flash:high":
                ("mistral-vibe/mistral-5-flash", "high"),
            "mistral-vibe/mistral-5-nano:high":
                ("mistral-vibe/mistral-5-nano", "high"),
            "deepseek-compactor/deepseek/deepseek-v4.1-flash-1214:high":
                ("deepseek-compactor/deepseek/deepseek-v4.1-flash-1214",
                 "high"),
            # raw openrouter.ai id (Addendum G pin for the openrouter route)
            "deepseek/deepseek-v4.1-flash-1214:high":
                ("deepseek/deepseek-v4.1-flash-1214", "high"),
            "meta/muse-ember-1.1:high": ("meta/muse-ember-1.1", "high"),
            "mistral/mistral-5-flash:high":
                ("mistral/mistral-5-flash", "high"),
        }
        for dispatched, expected in cases.items():
            with self.subTest(dispatched=dispatched):
                self.assertEqual(VP.parse_dispatched_model(dispatched),
                                 expected)

    def test_no_suffix(self):
        self.assertEqual(
            VP.parse_dispatched_model("meta/muse-ember-1.1"),
            ("meta/muse-ember-1.1", None))

    def test_unknown_suffix_not_treated_as_effort(self):
        # ":floor"/":batch" are route modifiers, not thinking efforts.
        model, effort = VP.parse_dispatched_model("x/y:floor")
        self.assertEqual((model, effort), ("x/y:floor", None))

    def test_empty_fails_closed(self):
        with self.assertRaises(VP.ProviderConfigError):
            VP.parse_dispatched_model("")
        with self.assertRaises(VP.ProviderConfigError):
            VP.parse_dispatched_model("   ")


class TestValidateResult(unittest.TestCase):
    def _result(self, **kw):
        base = dict(raw_content="fake reply", input_tokens=120,
                     output_tokens=40, cost_usd=Decimal("0.000123"),
                     status="ok")
        base.update(kw)
        return VP.CallResult(**base)

    def test_accepts_well_formed_fake(self):
        VP.validate_result(self._result())  # must not raise

    def test_rejects_missing_cost_unknown_charge(self):
        with self.assertRaises(VP.ResultValidationError) as ctx:
            VP.validate_result(self._result(cost_usd=None))
        self.assertIn("unknown charge", str(ctx.exception))

    def test_rejects_negative_cost(self):
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(cost_usd=Decimal("-0.01")))

    def test_rejects_cost_above_domain_bound(self):
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(cost_usd=Decimal("2.50")))
        # explicit larger bound is honoured when genuinely applicable
        VP.validate_result(self._result(cost_usd=Decimal("2.50")),
                           max_cost_usd=Decimal("5.00"))

    def test_rejects_non_finite_and_non_decimal_cost(self):
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(cost_usd=Decimal("NaN")))
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(cost_usd=Decimal("Infinity")))
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(cost_usd=0.5))  # float

    def test_rejects_bad_tokens_and_status(self):
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(input_tokens=-1))
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(output_tokens=1.5))
        with self.assertRaises(VP.ResultValidationError):
            VP.validate_result(self._result(status=""))

    def test_zero_cost_accepted(self):
        VP.validate_result(self._result(cost_usd=Decimal("0")))


class TestOpenRouterHelperOffline(unittest.TestCase):
    """urllib helper exercised only through fakes; no network."""

    def _spec(self):
        return VP.CallSpec(model="meta/muse-ember-1.1", effort="high",
                           max_tokens=8000, system="sys", user="usr")

    def test_request_shape_and_response_parsing(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["headers"] = dict(req.header_items())
            captured["body"] = json.loads(req.data.decode("utf-8"))
            captured["timeout"] = timeout
            return FakeResponse(_good_payload())

        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            result = VP.call_openrouter(
                self._spec(), environ={"OPENROUTER_KEY": "fake-key"})

        self.assertEqual(captured["url"], VP.OPENROUTER_URL)
        self.assertEqual(captured["headers"].get("Authorization"),
                         "Bearer fake-key")
        body = captured["body"]
        self.assertEqual(body["model"], "meta/muse-ember-1.1")
        self.assertEqual(body["max_tokens"], 8000)
        self.assertEqual(body["reasoning"], {"effort": "high"})
        self.assertEqual(body["messages"], [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "usr"}])
        self.assertEqual(result.raw_content, "fake reply")
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.cost_usd, Decimal("0.000123"))
        self.assertEqual(result.input_tokens, 120)
        self.assertEqual(result.output_tokens, 40)
        self.assertEqual(result.reasoning_tokens, 12)
        VP.validate_result(result)  # well-formed fake passes validation

    def test_missing_cost_in_response_yields_unknown_charge(self):
        payload = _good_payload()
        del payload["usage"]["cost"]
        with mock.patch.object(
                urllib.request, "urlopen",
                return_value=FakeResponse(payload)):
            result = VP.call_openrouter(
                self._spec(), environ={"OPENROUTER_KEY": "fake-key"})
        self.assertIsNone(result.cost_usd)
        with self.assertRaises(VP.ResultValidationError) as ctx:
            VP.validate_result(result)
        self.assertIn("unknown charge", str(ctx.exception))

    def test_truncated_finish_reason_marked(self):
        payload = _good_payload()
        payload["choices"][0]["finish_reason"] = "length"
        with mock.patch.object(
                urllib.request, "urlopen",
                return_value=FakeResponse(payload)):
            result = VP.call_openrouter(
                self._spec(), environ={"OPENROUTER_KEY": "fake-key"})
        self.assertEqual(result.status, "truncated")

    def test_no_effort_omits_reasoning_block(self):
        captured = {}

        def fake_urlopen(req, timeout=None):
            captured["body"] = json.loads(req.data.decode("utf-8"))
            return FakeResponse(_good_payload())

        spec = VP.CallSpec(model="meta/muse-ember-1.1", effort=None,
                           max_tokens=100, system="s", user="u")
        with mock.patch.object(urllib.request, "urlopen", fake_urlopen):
            VP.call_openrouter(spec, environ={"OPENROUTER_KEY": "k"})
        self.assertNotIn("reasoning", captured["body"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
