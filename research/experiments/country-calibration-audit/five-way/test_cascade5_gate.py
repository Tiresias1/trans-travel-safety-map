#!/usr/bin/env python3
"""Offline CASCADE-5 regression tests (diagnosis §7): true leaks still
reject (no _NAME_STOP weakening), NATIONAL_DISPLACED negation scoping,
META factual-supersession scoping, HISTORICAL unchanged, VIS_ANON-only
routing, leak-repair hardening (fenced/wrong-key/missing-empty retry +
post-rewrite re-gate), JSON parse repair strictness, and runtime scope
derivation (exactly 14, CASCADE-4 writes excluded). Stubs only: no
network, no credentials, no model/API calls.
Run: PYTHONDONTWRITEBYTECODE=1 python3 -m unittest -v test_cascade5_gate
"""
from __future__ import annotations
import json, sys, unittest
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import harness as H  # noqa: E402
import consolidate_record as CR  # noqa: E402
import dossier_quality_cascade as C  # noqa: E402
import leak_repair_reblind as LR  # noqa: E402


def _problems(text, field="summary"):
    out = {field: text}
    probs = []
    CR.validate_output(out, probs)
    return probs


def _stub_reply(content, cost="0.001"):
    return {"raw_response": json.dumps({"choices": [{"message": {"content": content}}]}),
            "usage": {"cost_usd": cost, "input_tokens": 1, "output_tokens": 1}}


class TestTrueLeaksStillReject(unittest.TestCase):
    def test_exact_focal_delta_kirinyaga_figtree_john(self):
        self.assertTrue(H.find_identity_leaks(
            "life in Kirinyaga is documented", "Kirinyaga", "Kenya", "KEN", []))
        self.assertTrue(H.find_identity_leaks(
            "the delta region differs", "Delta Amacuro", "Venezuela", "VEN", []))
        self.assertTrue(H.find_identity_leaks(
            "a large river delta", "Delta Amacuro", "Venezuela", "VEN", []))
        self.assertTrue(H.find_identity_leaks(
            "Figtree parish affairs", "Saint John Figtree",
            "Saint Kitts and Nevis", "KNA", []))
        self.assertTrue(H.find_identity_leaks(
            "John parish affairs", "Saint John Figtree",
            "Saint Kitts and Nevis", "KNA", []))

    def test_iso3_parent_sibling_demonym(self):
        self.assertTrue(H.find_identity_leaks(
            "see KEN annex", "Kirinyaga", "Kenya", "KEN", []))
        self.assertTrue(H.find_identity_leaks(
            "the Kenya framework applies", "Kirinyaga", "Kenya", "KEN", []))
        self.assertTrue(H.find_identity_leaks(
            "compared with Hebei practice", "Beijing Municipality", "China",
            "CHN", ["Hebei Province"]))
        self.assertTrue(H.find_identity_leaks(
            "Kenyan practice here", "Kirinyaga", "Kenya", "KEN", []))

    def test_not_in_name_stop(self):
        for tok in ("delta", "kirinyaga", "figtree", "john"):
            self.assertNotIn(tok, H._NAME_STOP)

    def test_blind_gate_rejects_through_cascade(self):
        rec = {"name": "Kirinyaga", "iso3": "KEN", "summary": "<p>x</p>"}
        probs = C.blind_gate({"blindSummary": "<p>Kirinyaga is strict</p>"},
                             "admin1", rec, {"KEN": {"name": "Kenya"}}, {})
        self.assertTrue(probs)


class TestNationalDisplaced(unittest.TestCase):
    def test_negated_disclaimers_pass(self):
        self.assertEqual(_problems(
            "<p>Nothing described below narrows, replaces or displaces "
            "the national layer.</p>"), [])
        self.assertEqual(_problems(
            "<p>These provisions contain no ordinance that displaces the "
            "national framework.</p>"), [])
        self.assertEqual(_problems(
            "<p>No local rule overrides the federal framework here.</p>"), [])
        self.assertEqual(_problems(
            "<p>The local layer does not supersede the national regime.</p>"), [])

    def test_mid_paragraph_negated_disclaimers_pass(self):
        # CASCADE-7 repair (general): a negated disclaimer sentence that
        # is NOT paragraph-initial follows the previous sentence's '.'
        # with a space, so the clause-initial No/Nothing is not at string
        # position 0. _negation_governs must strip that leading space.
        self.assertEqual(_problems(
            "<p>Some fact is recorded. Nothing in the inventory qualifies, "
            "narrows or displaces the national layer here, and the national "
            "assessment applies in full.</p>"), [])
        self.assertEqual(_problems(
            "<p>That silence is a statement about the sources. No local "
            "instrument narrows or displaces the national framework, so "
            "expectations are set by the national framework.</p>"), [])
        # ...while an assertive displacement later in the same paragraph
        # still rejects (the fix does not weaken detection).
        self.assertTrue(_problems(
            "<p>Some fact is recorded. No local instrument narrows or "
            "displaces the national framework, but local law displaces "
            "the national layer.</p>"))

    def test_assertive_still_fails(self):
        self.assertTrue(_problems(
            "<p>Local statutes displace the national framework.</p>"))
        self.assertTrue(_problems(
            "<p>The national framework does not govern here.</p>"))
        self.assertTrue(_problems(
            "<p>Own laws are not the national framework.</p>"))

    def test_bare_and_second_assertive_clause_rejects(self):
        # Final safety review P0-1: a no-comma bare-and second assertive
        # clause must NOT evade rejection via the first clause's negation.
        self.assertTrue(_problems(
            "<p>Nothing in this dossier displaces the national layer and "
            "local statutes displace the national framework.</p>"))
        self.assertTrue(_problems(
            "<p>No provision displaces the national layer and own laws "
            "override the federal regime.</p>"))

    def test_mixed_sentence_assertive_clause_still_rejects(self):
        # Review fix: an earlier negated clause must not hide a later
        # assertive displacement in the same sentence.
        self.assertTrue(_problems(
            "<p>Nothing here is sourced locally, but local law displaces "
            "the national framework.</p>"))
        self.assertTrue(_problems(
            "<p>No evidence was found, yet own statutes displace the "
            "national layer.</p>"))
        self.assertTrue(_problems(
            "<p>Nothing in this part displaces the national layer; local "
            "law displaces the national framework.</p>"))


class TestMetaNarrative(unittest.TestCase):
    def test_factual_supersession_passes(self):
        self.assertEqual(_problems(
            "<p>The 2012 profile is superseded by the 2018 ruling.</p>"), [])
        self.assertEqual(_problems(
            "<p>Appeal status was superseded by the 2026 decision.</p>"), [])
        self.assertEqual(_problems(
            "<p>The earlier statute was superseded by the 2024 act.</p>"), [])

    def test_stamp_and_jargon_still_fail(self):
        self.assertTrue(_problems("<p>SUPERSEDED</p>"))
        self.assertTrue(_problems("<p>The previous profile said otherwise.</p>"))
        self.assertTrue(_problems("<p>At fetch time no source was available.</p>"))
        self.assertTrue(_problems("<p>This summary was superseded.</p>"))
        self.assertTrue(_problems("<p>See the superseded record.</p>"))


class TestHistoricalUnchanged(unittest.TestCase):
    def test_historical_rejection_unchanged(self):
        self.assertTrue(_problems("<p>Historical violence shaped this.</p>"))
        self.assertTrue(_problems("<p>Discrimination is a thing of the past.</p>"))
        self.assertTrue(_problems("<p>Such abuse no longer occurs.</p>"))
        self.assertTrue(_problems(
            "<p>A social environment of historical discrimination.</p>"))


class TestVisAnonRouting(unittest.TestCase):
    def test_only_vis_anon_routes(self):
        self.assertTrue(C._is_vis_anon_only(
            ["stage1_validate_output:summary: blind vocabulary in visible text (rejected)"]))
        self.assertFalse(C._is_vis_anon_only(
            ["stage1_validate_output:summary: blind vocabulary in visible text (rejected)",
             "stage1_validate_output:outOfScopeNotes: edit-narrative/pipeline jargon (rejected)"]))
        self.assertFalse(C._is_vis_anon_only([]))

    def test_vis_anon_repair_cost_accounted_via_provider(self):
        # Review fix: vis_anon_repair must cost-account every provider
        # call through add_cost (injected PM.call_v4_cascade wrapper).
        orig = C.PM.call_v4_cascade
        seen = []

        def fake(_model, system, user):
            seen.append(user)
            return _stub_reply(json.dumps(
                {"summary": "<p>Kenya applies in full here.</p>"}),
                cost="0.007")
        C.PM.call_v4_cascade = fake
        try:
            accrued = []
            out = {"summary": "<p>the parent state applies in full here.</p>"}
            fixed, info = C.vis_anon_repair(
                out, "admin1", {"name": "Xland", "iso3": "KEN"},
                {"KEN": {"name": "Kenya"}}, accrued.append)
        finally:
            C.PM.call_v4_cascade = orig
        self.assertIsNotNone(fixed)
        self.assertEqual(fixed["summary"], "<p>Kenya applies in full here.</p>")
        self.assertEqual(accrued, [Decimal("0.007")])
        self.assertEqual(info["usage"]["cost_usd"], "0.007")
        self.assertEqual(len(seen), 1)  # one bounded call

    def test_vis_anon_repair_unparseable_content_still_costed_once(self):
        # Final safety review P1-2: provider returns PAID usage then
        # unparseable content; usage must be sunk BEFORE parsing so
        # add_cost fires exactly once on the failure path.
        orig = C.PM.call_v4_cascade

        def fake(_model, system, user):
            return _stub_reply("this is not json at all", cost="0.011")
        C.PM.call_v4_cascade = fake
        try:
            accrued = []
            fixed, info = C.vis_anon_repair(
                {"summary": "<p>the parent state applies here.</p>"},
                "admin1", {"name": "Xland", "iso3": "KEN"},
                {"KEN": {"name": "Kenya"}}, accrued.append)
        finally:
            C.PM.call_v4_cascade = orig
        self.assertIsNone(fixed)
        self.assertEqual(info["status"], "transport_failure")
        self.assertEqual(accrued, [Decimal("0.011")])  # exactly once
        self.assertEqual(info["usage"]["cost_usd"], "0.011")

    def test_mixed_never_routes_through_repair(self):
        # vis_anon_repair is only invoked by main() behind this gate; assert
        # the gate predicate is the sole routing decision and mixed fails it.
        mixed = C.pre_gate_problems(
            {"summary": "<p>the parent state applies</p>",
             "tangentialFactors": "<p>at fetch time</p>",
             "localsOnly": "<p>x</p>", "outOfScopeNotes": "<p>y</p>"},
            {"name": "X", "iso3": "XXX", "summary": "<p>short</p>"})
        self.assertTrue(mixed)
        self.assertFalse(C._is_vis_anon_only(mixed))


def _with_stub(replies, fn):
    calls = []

    def fake(_model, _system, user):
        calls.append(user)
        return replies[min(len(calls) - 1, len(replies) - 1)]

    orig = LR.PM.call_v4
    LR.PM.call_v4 = fake
    try:
        return fn(), calls
    finally:
        LR.PM.call_v4 = orig


class TestLeakRepairHardening(unittest.TestCase):
    VALUE = "<p>Kirinyaga is a state/province with strict rules.</p>"

    def test_fenced_json_accepted(self):
        reply = _stub_reply(
            '```json\n{"blindSummary": "<p>This state/province has strict rules.</p>"}\n```')
        r, calls = _with_stub([reply], lambda: LR.rewrite_field(
            "blindSummary", self.VALUE, ["Kirinyaga"]))
        self.assertEqual(r["status"], "ok")
        self.assertEqual(len(calls), 1)

    def test_wrong_key_single_value_accepted(self):
        reply = _stub_reply(
            '{"rewritten": "<p>This state/province has strict rules.</p>"}')
        r, _ = _with_stub([reply], lambda: LR.rewrite_field(
            "blindSummary", self.VALUE, ["Kirinyaga"]))
        self.assertEqual(r["status"], "ok")
        self.assertIn("strict rules", r["rewritten"]["blindSummary"])

    def test_missing_empty_one_bounded_retry(self):
        empty = _stub_reply('{"blindSummary": ""}')
        good = _stub_reply(
            '{"blindSummary": "<p>This state/province has strict rules.</p>"}')
        r, calls = _with_stub([empty, good], lambda: LR.rewrite_field(
            "blindSummary", self.VALUE, ["Kirinyaga"]))
        self.assertEqual(r["status"], "ok")
        self.assertEqual(len(calls), 2)
        self.assertIn("exactly", calls[1])  # skeleton reminder on retry
        self.assertIn("blindSummary", calls[1])
        self.assertEqual(r["usage"]["cost_usd"], "0.002")  # both cost-accounted

    def test_persistent_empty_rejects_after_one_retry(self):
        empty = _stub_reply('{"blindSummary": ""}')
        r, calls = _with_stub([empty, empty], lambda: LR.rewrite_field(
            "blindSummary", self.VALUE, ["Kirinyaga"]))
        self.assertEqual(r["status"], "rejected")
        self.assertEqual(len(calls), 2)

    def test_post_rewrite_delta_still_rejects(self):
        def check(text):
            return H.find_identity_leaks(text, "Delta Amacuro", "Venezuela",
                                         "VEN", [])
        leaky = _stub_reply(
            '{"blindSummary": "<p>It lies south of a large river delta.</p>"}')
        clean = _stub_reply(
            '{"blindSummary": "<p>It lies south of a large waterway.</p>"}')
        value = "<p>Delta Amacuro lies south of a large river delta.</p>"
        r, calls = _with_stub([leaky, clean], lambda: LR.rewrite_field(
            "blindSummary", value, ["Delta", "Delta Amacuro"],
            identity_check=check))
        self.assertEqual(r["status"], "ok")
        self.assertEqual(len(calls), 2)
        # feedback retry must name the actual matched surface form
        self.assertIn("delta", calls[1])
        # and a rewrite that never cleans still rejects
        r2, _ = _with_stub([leaky, leaky], lambda: LR.rewrite_field(
            "blindSummary", value, ["Delta"], identity_check=check))
        self.assertEqual(r2["status"], "rejected")


FULL = {k: f"<p>{k} text</p>" for k in C.FIELDS}


class TestJsonParseRepair(unittest.TestCase):
    def test_closed_object_with_control_chars_parses(self):
        content = json.dumps(FULL).replace("summary text", "line1\nline2")
        # raw control char inside a string (strict JSON forbids it)
        self.assertIsNotNone(C.parse_generation_json(content))
        trailing = json.dumps(FULL)[:-1] + ",}"
        self.assertIsNotNone(C.parse_generation_json(trailing))

    def test_truncation_tool_echo_missing_key_fail(self):
        good = json.dumps(FULL)
        self.assertIsNone(C.parse_generation_json(good[:len(good) // 2]))
        self.assertIsNone(C.parse_generation_json(
            '<tool_call><function=web_search><parameter=query>x'
            '</parameter></function></tool_call>'))
        seven = dict(FULL)
        del seven["blindOutOfScope"]
        self.assertIsNone(C.parse_generation_json(json.dumps(seven)))
        self.assertIsNone(C.parse_generation_json(""))


class TestCascade5Scope(unittest.TestCase):
    def test_scope_selects_exactly_14_excludes_cascade4_writes(self):
        scope = C.cascade5_scope(
            adm1_c3=[C.CASCADE5_ADM1_CASCADE3],
            adm1_c4=[C.CASCADE5_ADM1_CASCADE4],
            country_c3=[C.CASCADE5_COUNTRY_CASCADE3])
        self.assertEqual(len(scope), 14)
        names = {e.get("name") for e in scope.values()}
        self.assertEqual(names, {
            "Kirinyaga", "Saint John Figtree", "Delta Amacuro",
            "San Fernando", "BEJA", "Inhambane", "Eastern Highlands Province",
            "Missouri", "Solothurn", "Sipaliwini", "Nuristan",
            "France", "Honduras", "Trinidad and Tobago"})
        # every CASCADE-4 written rec_id is excluded (latest-wins)
        c4_written = set()
        for line in C.CASCADE5_ADM1_CASCADE4.read_text(
                encoding="utf-8").splitlines():
            if line.strip():
                e = json.loads(line)
                if e.get("status") == "written":
                    c4_written.add(e["rec_id"])
        self.assertEqual(len(c4_written), 28)
        self.assertFalse(c4_written & set(scope))
        # no length-collapse record is in scope BY that class: Nuristan's
        # latest (CASCADE-4) status is gap_no_json, so it enters via the
        # gap class, not its CASCADE-3 collapse entry.
        for ent in scope.values():
            self.assertNotEqual(ent.get("_cascade5_class"),
                                "stage2_length_collapse")
            if ent.get("status") == "rejected":
                self.assertNotIn("length_collapse",
                                 str(ent.get("problems")))


class TestNoJsonRetryErrorPersistence(unittest.TestCase):
    def test_retry_exception_recorded_distinctly_not_swallowed(self):
        # Review fix: a failing no-JSON retry must persist its error and a
        # distinct status, never silently degrade to plain gap_no_json.
        # Exercises the real no_json_retry_call helper with a stubbed
        # provider that raises (no network/API).
        orig = C.PM.call_v4_cascade

        def boom(_m, _s, _u):
            raise RuntimeError("provider boom")
        C.PM.call_v4_cascade = boom
        try:
            e = {"kind": "admin1", "rec_id": "r1"}
            out, content, total = C.no_json_retry_call(
                "user text", e, Decimal("0"))
        finally:
            C.PM.call_v4_cascade = orig
        self.assertIsNone(out)
        self.assertIn("RuntimeError", e["no_json_retry_error"])
        self.assertIn("provider boom", e["no_json_retry_error"])
        self.assertEqual(e["no_json_retry_status"],
                         "gap_transport_retry_failed")
        self.assertEqual(total, Decimal("0"))


class TestPersistVisible(unittest.TestCase):
    def test_visible_fields_persisted_additively(self):
        e = {}
        C.persist_rejected(e, dict(FULL), "pre_gate", ["p"])
        self.assertEqual(e["rejected_visible_fields"]["summary"],
                         FULL["summary"])
        self.assertEqual(e["rejected_blind_fields"]["blindSummary"],
                         FULL["blindSummary"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
