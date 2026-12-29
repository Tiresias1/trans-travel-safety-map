#!/usr/bin/env python3
"""Offline CASCADE-9 tests: fail-closed semantic chronology audit + safe
corpus sweep. Stubs only; no network/credentials/data writes. Missouri-
shaped fixtures are TEST/CONTROL only (no production special-casing).
Run: OPENROUTER_KEY=dummy python3 -m pytest test_cascade9_audit_sweep.py -q
"""
from __future__ import annotations
import json, os, sys, unittest
from decimal import Decimal
from pathlib import Path
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[3] / "tools"))
import dossier_quality_cascade as C
import consolidate_record as CR
import chronology_sweep as S
import provider_models as PM


def _usable_verdict(url):
    return {"url": url, "keep": True, "on_topic": True,
            "context_only": False, "rewritten_summary": "Synthetic usable text",
            "text_truncated": False, "note": "", "model": "mock",
            "spend": None}


_TEST_VERDICT_URLS = ["https://example.org/a","https://example.org/other","https://example.org/desired"]
_ORIGINAL_AUDIT_VERDICT_MAP = None


def setUpModule():
    global _ORIGINAL_AUDIT_VERDICT_MAP
    _ORIGINAL_AUDIT_VERDICT_MAP = C._audit_verdict_map
    C._audit_verdict_map = lambda: {
        url: _usable_verdict(url) for url in _TEST_VERDICT_URLS}


def tearDownModule():
    C._audit_verdict_map = _ORIGINAL_AUDIT_VERDICT_MAP

def _src(summary, url="https://example.org/a", published=None, title="Report"):
    d = {"url": url, "title": title, "summary": summary}
    if published is not None: d["published"] = published
    return d

def _rec(*sources, name="Testland Province", iso3="TST", rid="rid9"):
    return {"name": name, "iso3": iso3, "rec_id": rid, "sources": list(sources)}

def _out(summary="", **kw):
    base = {
        "summary": summary or "<p>Transgender policy is otherwise unremarkable.</p>",
        "tangentialFactors": "<p>Regional context without dated claims.</p>",
        "localsOnly": "<p>Local practice without dated claims.</p>",
        "outOfScopeNotes": "<p>No conflicting dates noted.</p>",
        "blindSummary": "<p>A regional rule applies to visitors.</p>",
        "blindTangential": "<p>Regional context for visitors.</p>",
        "blindLocalsOnly": "<p>Local practice for visitors.</p>",
        "blindOutOfScope": "<p>No conflicting dates noted.</p>",
    }; base.update(kw); return base

def _stub(content, cost="0.001"):
    return {"raw_response": json.dumps({"choices": [{"message": {"content": content}}]}),
            "usage": {"cost_usd": cost, "input_tokens": 1, "output_tokens": 1}}

def _entry(): return {"verdict": "genuine", "parsed": {"confidence": 0.9}}

class _Patch:
    def __init__(self, **kw): self.kw = kw; self._orig = {}
    def __enter__(self):
        for k, v in self.kw.items(): self._orig[k] = getattr(C, k); setattr(C, k, v)
        return self
    def __exit__(self, *exc):
        for k, v in self._orig.items(): setattr(C, k, v)
        return False

class _Provider:
    def __init__(self, replies): self.replies = list(replies); self.calls = []; self.kinds = []
    def _fake(self, kind):
        def fn(_m, _s, user):
            self.calls.append(user); self.kinds.append(kind)
            r = self.replies[min(len(self.calls)-1, len(self.replies)-1)]
            if isinstance(r, Exception): raise r
            return r
        return fn
    def __enter__(self):
        self._og = C.PM.call_v4_cascade; self._oa = C.PM.call_chronology_audit
        C.PM.call_v4_cascade = self._fake("gen"); C.PM.call_chronology_audit = self._fake("audit")
        return self
    def __exit__(self, *exc):
        C.PM.call_v4_cascade = self._og; C.PM.call_chronology_audit = self._oa; return False

_QUOTE = ("A judge denied a preliminary injunction on 29 August 2023, so "
          "the statute took effect on schedule.")
_MO_REC = _rec(
    _src("Transgender care: PBS NewsHour report (29 August 2023, St Louis): the Act took effect 28 August 2023."),
    _src("Transgender care: trial ruling on 25 November 2024 upheld the law; counsel said they would appeal."),
    _src("Transgender care: state supreme court affirmed on 13 January 2026."),
    name="Control Province", iso3="CTL", rid="MOCTL9")
_MO_OUT = _out("<p>Transgender care policy: the Act took effect on 28 August 2023. "
               + _QUOTE + " After the 13 January 2026 affirmance, counsel said they would appeal.</p>")
_AUDIT_MO = json.dumps({"violations": [{"field": "summary", "quote": _QUOTE,
    "source_index": 0, "source_quote": "the Act took effect 28 August 2023",
    "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})

def _forced_env():
    return dict(FORCED_SUFFIX="cascade9", AUDIT_REQUIRED=True,
                FORCED_MAX_USD=Decimal("10"), CASCADE3=False, CASCADE4=False,
                CASCADE5=False, CASCADE6=False, CASCADE7=False, CASCADE8=False,
                CASCADE9=True,
                derive_blind_source_summaries=lambda r, acc: (["A regional source summary without names."], {"status": "ok"}),
                check_blind_problems=lambda out, kind, rid: [])

def _run_admin1(replies, out_json=None):
    writes = []
    rec = dict(_MO_REC)
    parent = {"name": "Control Country", "iso3": "CTL",
              "summary": "<p>National framework.</p>",
              "sources": [_src("National law took effect 28 August 2023.")]}
    countries = {"CTL": parent}; admin1 = {"MOCTL9": dict(rec)}
    env = _forced_env()
    env["apply_write"] = lambda kind, rid, out: writes.append((kind, rid, out))
    if out_json is None: out_json = json.dumps(_MO_OUT)
    with _Provider([_stub(out_json)] if replies is None else replies) as pv, _Patch(**env):
        e, total = C.process_record(rec, "admin1", "MOCTL9", _entry(), countries, admin1, Decimal("0"))
    return e, total, writes, pv

class TestFailedRetryNoWrite(unittest.TestCase):
    def test_a_retry_transport_failure_no_write(self):
        e, total, writes, pv = _run_admin1([_stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO), RuntimeError("boom")])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit"); self.assertTrue(e["problems"])
        self.assertTrue(any("retry_failed" in str(p) for p in e["problems"]), e["problems"])
        self.assertEqual(e["chronology_retry"]["trigger"], "chronology_audit")
        self.assertEqual(len(pv.calls), 3)
    def test_b_retry_no_json_no_write(self):
        e, total, writes, pv = _run_admin1([_stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO), _stub("not json {broken")])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertTrue(any("retry_failed" in str(p) for p in e["problems"]), e["problems"])
    def test_c_retry_unknown_charge_no_write(self):
        unk = {"raw_response": "{}", "usage": {"input_tokens": 1}}
        e, total, writes, pv = _run_admin1([_stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO), unk])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertTrue(any("unknown_charge" in str(p) for p in e["problems"]), e["problems"])
    def test_d_same_violation_retry_reaudited_no_write(self):
        e, total, writes, pv = _run_admin1([_stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO), _stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO)])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertEqual(e["chronology_audit_reaudit"]["n_blocking"], 1)
        self.assertEqual(len(pv.calls), 4); self.assertEqual(pv.kinds, ["gen", "audit", "gen", "audit"])
    def test_d2_clean_retry_reaudited_writes(self):
        clean = _out("<p>Transgender policy is otherwise unremarkable.</p>")
        e, total, writes, pv = _run_admin1([_stub(json.dumps(_MO_OUT)), _stub(_AUDIT_MO), _stub(json.dumps(clean)), _stub('{"violations": []}')])
        self.assertEqual(e["status"], "written"); self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "gen", "audit"])

class TestMalformedAuditFailClosed(unittest.TestCase):
    def test_e_malformed_audit_required_lane_no_write(self):
        clean = _out("<p>Transgender policy is otherwise unremarkable.</p>")
        e, total, writes, pv = _run_admin1([_stub(json.dumps(clean)), _stub('truncated {"violations": ['), _stub("still truncated {")])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertEqual(e["stage"], "chronology_audit")
        self.assertTrue(any("malformed_reply" in str(p) for p in e["problems"]), e["problems"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "malformed_reply")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]), Decimal("0.002"))
    def test_f_transport_audit_required_lane_no_write(self):
        clean = _out("<p>Transgender policy is otherwise unremarkable.</p>")
        e, total, writes, pv = _run_admin1([_stub(json.dumps(clean)), RuntimeError("down")])
        self.assertEqual(writes, []); self.assertEqual(e["status"], "rejected")
        self.assertTrue(any("transport_failure" in str(p) for p in e["problems"]), e["problems"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "transport_failure")
    def test_g_malformed_then_ok_audit_recovers_and_writes(self):
        clean = _out("<p>Transgender policy is otherwise unremarkable.</p>")
        e, total, writes, pv = _run_admin1([_stub(json.dumps(clean)), _stub("truncated {"), _stub('{"violations": []}')])
        self.assertEqual(e["status"], "written"); self.assertEqual(len(writes), 1)
        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]), Decimal("0.002"))
    def test_h_audit_uses_bounded_adapter_not_generation_lane(self):
        used = []
        orig = C.PM.call_chronology_audit; origg = C.PM.call_v4_cascade
        C.PM.call_chronology_audit = lambda m, s, u: (used.append("audit"), _stub('{"violations": []}'))[1]
        C.PM.call_v4_cascade = lambda m, s, u: (used.append("gen"), _stub('{"violations": []}'))[1]
        try:
            costs, info = [], {}
            vs = C.chronology_audit_violations(_MO_OUT, _MO_REC, costs.append, info)
        finally:
            C.PM.call_chronology_audit = orig; C.PM.call_v4_cascade = origg
        self.assertEqual(used, ["audit"]); self.assertEqual(vs, [])
        # CASCADE-9 refinement: the audit ceiling sits ABOVE the 8,000-token
        # truncation observed in the early adjudication and well BELOW the
        # 24,000 generation lane (bounded adapter settings).
        self.assertGreater(PM.AUDIT_MAX_TOKENS, 8000)
        self.assertLess(PM.AUDIT_MAX_TOKENS, PM.CASCADE_MAX_TOKENS)

class TestParentContextAudit(unittest.TestCase):
    def test_i_parent_supported_date_not_blocked(self):
        child = _rec(_src("Transgender provincial rules follow the national framework."),
                     name="Child Province", iso3="CTL", rid="child9")
        parent = {"summary": "Transgender national law took effect on 3 March 2020.",
                  "sources": [_src("Transgender national law text: effective 3 March 2020.")]}
        out = _out("<p>Transgender provincial rules took effect on 3 March 2020.</p>")
        pctx = CR.chronology_parent_context(parent)
        lines, texts, provenance = C._chronology_inventory(child, parent)
        self.assertTrue(any("parent context" in ln for ln in lines), lines)
        self.assertTrue(any("3 March 2020" in tx for tx in texts), texts)
        self.assertEqual(texts[-1], pctx)
        self.assertEqual(CR.chronology_grounding_problems(out, child, pctx), [])
        audit_reply = json.dumps({"violations": [{
            "field": "summary",
            "quote": "Transgender provincial rules took effect on 3 March 2020.",
            "source_index": len(texts) - 1, "source_quote": "effective 3 March 2020",
            "kind": "date_contradicts_source", "outcome": "finding",
            "dossier_evidence_complete": True, "source_evidence_complete": True}]})
        costs, info = [], {}
        with _Provider([_stub(audit_reply)]) as pv:
            vs = C.chronology_audit_violations(
                out, child, costs.append, info, pctx, parent_rec=parent)
        self.assertIn("3 March 2020", pv.calls[0]); self.assertIn("parent context", pv.calls[0])
        self.assertEqual(len(vs), 1); self.assertTrue(vs[0]["source_quote_verified"])
        self.assertTrue(vs[0]["source_provenance_eligible"])
        self.assertTrue(vs[0]["source_provenance_verified"])
        self.assertTrue(vs[0]["blocking"])
        # regression: without parent_ctx the same quote cannot verify/block
        _bare_lines, bare_texts, bare_provenance = C._chronology_inventory(child, "")
        invalid = []
        unblocked = C._accept_chronology_audit(
            [{"field": "summary",
              "quote": "Transgender provincial rules took effect on 3 March 2020.",
              "source_index": 0, "source_quote": "effective 3 March 2020",
              "kind": "date_contradicts_source", "outcome": "finding",
              "dossier_evidence_complete": True, "source_evidence_complete": True}],
            bare_texts, " ".join(out[k] for k in C.VISIBLE_FIELDS),
            invalid_evidence=invalid, provenance=bare_provenance)
        self.assertEqual(invalid, [])
        self.assertFalse(unblocked[0]["source_quote_verified"])
        self.assertFalse(unblocked[0]["blocking"])


class TestFragmentaryEvidenceProcessRecord(unittest.TestCase):
    def _run_country(self, audit_replies, rec=None, out=None):
        rec = rec or _rec(
            _src("Transgender care: the rule applied in 2023."),
            name="Synthetic Country", iso3="SYN", rid="SYN9")
        out = out or _out("<p>Transgender care: the rule applied in 2024.</p>")
        writes = []
        env = _forced_env()
        env["apply_write"] = lambda kind, rid, value: writes.append((kind, rid, value))
        replies = [_stub(json.dumps(out))] + [
            _stub(reply) if isinstance(reply, str) else reply
            for reply in audit_replies]
        with _Provider(replies) as pv, _Patch(**env):
            e, total = C.process_record(
                rec, "country", "SYN9", _entry(), {"SYN9": dict(rec)}, {},
                Decimal("0"))
        return e, total, writes, pv

    def _audit_reply(self, source_quote):
        return json.dumps({"violations": [{
            "field": "summary",
            "quote": "Transgender care: the rule applied in 2024.",
            "source_index": 0, "source_quote": source_quote,
            "kind": "date_contradicts_source", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": True}]})

    def _audit_entry(self, **overrides):
        entry = {
            "field": "summary",
            "quote": "Transgender care: the rule applied in 2024.",
            "source_index": 0,
            "source_quote": "the rule applied in 2023",
            "kind": "date_contradicts_source",
            "outcome": "finding",
            "dossier_evidence_complete": True,
            "source_evidence_complete": True,
        }
        entry.update(overrides)
        return entry

    def _reply(self, entry):
        return json.dumps({"violations": [entry]})

    def test_short_exact_excerpt_bounded_failure_no_write(self):
        # Authoritative review reproduction: "2023" is an exact source
        # substring, but is not sufficient factual evidence. Two inadequate
        # attempts must be non-ok and CASCADE9/AUDIT_REQUIRED must not write.
        reply = self._audit_reply("2023")
        e, total, writes, pv = self._run_country([reply, reply])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(writes, [])
        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "malformed_reply")
        self.assertEqual(e["chronology_audit"]["status"],
                         "malformed_reply:evidence_invalid")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]), Decimal("0.002"))
        self.assertTrue(any("audit_nonclean:malformed_reply" in str(p)
                            for p in e["problems"]), e["problems"])

    def test_short_exact_excerpt_then_clean_recovers_and_writes(self):
        e, total, writes, pv = self._run_country(
            [self._audit_reply("2023"), '{"violations": []}'])
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertTrue(e["chronology_audit"]["retried"])
        self.assertNotIn("evidence_invalid", e["chronology_audit"])

    def test_normalized_empty_then_valid_bounded_recovery(self):
        bad = self._reply(self._audit_entry(source_quote="<b></b>"))
        good = self._reply(self._audit_entry(
            source_quote="the rule applied in 2023"))
        e, _total, writes, pv = self._run_country(
            [bad, good, json.dumps(_out()), '{"violations": []}'])
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "audit", "gen", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(e["chronology_audit_reaudit"]["audit_status"], "ok")
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                         Decimal("0.003"))
        stored = e["chronology_audit_violations"]
        self.assertTrue(stored[0]["source_quote_verified"])
        self.assertTrue(stored[0]["blocking"])

    def test_short_excerpt_then_full_context_routes_blocking_retry(self):
        e, total, writes, pv = self._run_country([
            self._audit_reply("2023"),
            self._audit_reply("the rule applied in 2023"),
            RuntimeError("offline retry stop")])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(writes, [])
        self.assertEqual(pv.kinds, ["gen", "audit", "audit", "gen"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        self.assertEqual(e["chronology_retry"]["trigger"], "chronology_audit")
        stored = e["chronology_audit_violations"]
        self.assertEqual(len(stored), 1)
        self.assertTrue(stored[0]["source_quote_verified"])
        self.assertTrue(stored[0]["blocking"])

    def test_complete_clause_predicates_route_blocking_retry_not_malformed(self):
        clauses = (
            "the court held on 3 March 2020",
            "the court found on 3 March 2020",
            "the ban came into force on 3 March 2020",
            "the court struck down the law in 2023",
            "the law bans care in 2023",
            "the policy protects visitors in 2023",
        )
        for clause in clauses:
            with self.subTest(clause=clause):
                rec = _rec(_src(
                    "Transgender care: " + clause
                    + "; policy records reviewed in 2024."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>Transgender care: the rule applied in 2024.</p>")
                reply = self._reply(self._audit_entry(source_quote=clause))
                e, _total, writes, pv = self._run_country(
                    [reply, json.dumps(_out()), '{"violations": []}'],
                    rec=rec, out=out)
                self.assertEqual(e["status"], "written")
                self.assertEqual(len(writes), 1)
                self.assertEqual(pv.kinds, ["gen", "audit", "gen", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 1)
                self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
                self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
                self.assertEqual(
                    e["chronology_audit_reaudit"]["audit_status"], "ok")
                stored = e["chronology_audit_violations"]
                self.assertEqual(len(stored), 1)
                self.assertTrue(stored[0]["source_quote_verified"])
                self.assertTrue(stored[0]["quote_verified"])
                self.assertTrue(stored[0]["blocking"])
                self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                                 Decimal("0.002"))

    def test_nominal_and_participle_fragments_bounded_no_write(self):
        fragments = (
            "the ruling 3 March 2020", "the meeting 2023",
            "Smith ruling 2023", "alice reporting 2023",
            "the building 2023", "the written 2023",
            "the city planning 2023",
        )
        for fragment in fragments:
            with self.subTest(fragment=fragment, call_site="source"):
                rec = _rec(_src(
                    "Transgender care: " + fragment
                    + "; the rule applied in 2023; policy records reviewed in 2024."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>Transgender care: the rule applied in 2024.</p>")
                reply = self._reply(self._audit_entry(
                    source_quote=fragment, source_evidence_complete=False))
                e, _total, writes, pv = self._run_country(
                    [reply, reply], rec=rec, out=out)
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(e["chronology_audit"]["audit_status"],
                                 "malformed_reply")
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    ["source_evidence_incomplete"])
                self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                                 Decimal("0.002"))

        # Exercise the independent dossier-quote call site as well. All dates
        # are present in the retained source so the deterministic gate does
        # not preempt the semantic audit probe.
        for fragment in ("the meeting 2023", "alice reporting 2023"):
            with self.subTest(fragment=fragment, call_site="dossier"):
                rec = _rec(_src(
                    "Transgender care: " + fragment
                    + "; the rule applied in 2023; policy records reviewed in 2024."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>" + fragment
                           + ". Transgender care: the rule applied in 2024.</p>")
                entry = self._audit_entry(
                    quote=fragment, source_quote="the rule applied in 2023",
                    dossier_evidence_complete=False)
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country(
                    [reply, reply], rec=rec, out=out)
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    ["dossier_evidence_incomplete"])
                self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                                 Decimal("0.002"))

    def test_new_fragment_bounded_recovery_paths(self):
        fragment = "the meeting 2023"
        rec = _rec(_src(
            "Transgender care: " + fragment
            + "; the court held on 3 March 2020; policy records reviewed in 2024."),
            name="Synthetic Country", iso3="SYN", rid="SYN9")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        bad = self._reply(self._audit_entry(
            source_quote=fragment, source_evidence_complete=False))
        e, _total, writes, pv = self._run_country(
            [bad, '{"violations": []}'], rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                         Decimal("0.002"))

        good = self._reply(self._audit_entry(
            source_quote="the court held on 3 March 2020"))
        e, _total, writes, pv = self._run_country(
            [bad, good, json.dumps(_out()), '{"violations": []}'],
            rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "audit", "gen", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        self.assertEqual(e["chronology_audit_reaudit"]["audit_status"], "ok")
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                         Decimal("0.003"))

    def test_full_date_only_source_excerpt_bounded_failure_no_write(self):
        # A full date exceeds the old eight-character threshold and is
        # verbatim, so this specifically covers the non-short fragment case.
        reply = json.dumps({"violations": [{
            "field": "summary", "quote": _QUOTE, "source_index": 0,
            "source_quote": "28 August 2023", "kind": "ordering_inverted", "outcome": "finding", "dossier_evidence_complete": True, "source_evidence_complete": False}]})
        e, total, writes, pv = _run_admin1([
            _stub(json.dumps(_MO_OUT)), _stub(reply), _stub(reply)])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(writes, [])
        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "malformed_reply")
        self.assertEqual(e["chronology_audit"]["status"],
                         "malformed_reply:evidence_invalid")
        self.assertEqual(e["chronology_audit"]["attempts"], 2)

    def test_source_required_schema_failures_bounded_no_write(self):
        cases = (
            ("missing", False, None, "source_quote_schema"),
            ("empty", True, "", "source_quote_fragment"),
            ("whitespace", True, " \t", "source_quote_fragment"),
            ("null", True, None, "source_quote_schema"),
            ("numeric", True, 2023, "source_quote_schema"),
            ("tag-only", True, "<b></b>", "source_quote_fragment"),
            ("entity-only", True, "&nbsp;", "source_quote_fragment"),
            ("normalized-empty", True, "<i> \t </i>", "source_quote_fragment"),
            ("short", True, "2023", "source_quote_fragment"),
        )
        for kind in ("date_contradicts_source", "ordering_inverted",
                     "attribution_drift"):
            for marker, present, value, reason in cases:
                with self.subTest(kind=kind, marker=marker):
                    entry = self._audit_entry(kind=kind)
                    if present:
                        entry["source_quote"] = value
                    else:
                        entry.pop("source_quote", None)
                    reply = self._reply(entry)
                    e, _total, writes, pv = self._run_country([reply, reply])
                    self.assertEqual(e["status"], "rejected")
                    self.assertEqual(e["stage"], "chronology_audit")
                    self.assertEqual(writes, [])
                    self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                    self.assertEqual(e["chronology_audit"]["audit_status"],
                                     "malformed_reply")
                    self.assertEqual(e["chronology_audit"]["attempts"], 2)
                    self.assertEqual(
                        Decimal(e["chronology_audit_cost_usd"]),
                        Decimal("0.002"))
                    self.assertEqual(
                        e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                        [reason])

    def test_unsupported_date_residual_is_only_explicit_empty_string(self):
        entry = self._audit_entry(kind="unsupported_date", source_quote="",
                                   source_evidence_complete=False)
        e, _total, writes, pv = self._run_country([self._reply(entry)])
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit"])
        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
        self.assertEqual(e["chronology_audit"]["attempts"], 1)
        stored = e["chronology_audit_violations"]
        self.assertEqual(len(stored), 1)
        self.assertTrue(stored[0]["quote_verified"])
        self.assertFalse(stored[0]["source_quote_verified"])
        self.assertFalse(stored[0]["blocking"])

        cases = (
            ("missing", False, None, "source_quote_schema"),
            ("whitespace", True, " \t", "source_quote_fragment"),
            ("null", True, None, "source_quote_schema"),
            ("numeric", True, 2023, "source_quote_schema"),
            ("tag-only", True, "<b></b>", "source_quote_fragment"),
            ("entity-only", True, "&nbsp;", "source_quote_fragment"),
            ("normalized-empty", True, "<i> \t </i>", "source_quote_fragment"),
        )
        for marker, present, value, reason in cases:
            with self.subTest(marker=marker):
                entry = self._audit_entry(kind="unsupported_date")
                if present:
                    entry["source_quote"] = value
                else:
                    entry.pop("source_quote", None)
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country([reply, reply])
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    Decimal(e["chronology_audit_cost_usd"]),
                    Decimal("0.002"))
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    [reason])

    def test_nonverbatim_dossier_quote_does_not_bypass_short_source(self):
        entry = self._audit_entry(
            quote="Transgender care: the rule applied in 2025.",
            source_quote="2023")
        reply = self._reply(entry)
        e, _total, writes, pv = self._run_country([reply, reply])
        self.assertEqual(e["status"], "rejected")
        self.assertEqual(writes, [])
        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(
            e["chronology_audit"]["evidence_invalid"][0]["reasons"],
            ["source_quote_fragment"])

    def test_source_index_attribution_is_strict_at_process_level(self):
        desired = "Transgender care: the rule applied in 2023."
        other = "Transgender care: a different policy was reported."
        rec = _rec(_src(other, url="https://example.org/other"),
                   _src(desired, url="https://example.org/desired"),
                   name="Synthetic Country", iso3="SYN", rid="SYN9")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        quote = "the rule applied in 2023"

        # A valid index verifies only that inventory entry and retains the
        # existing blocking -> grounding -> clean re-audit recovery path.
        valid = self._audit_entry(source_index=1, source_quote=quote)
        e, _total, writes, pv = self._run_country(
            [self._reply(valid), json.dumps(_out()), '{"violations": []}'],
            rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "gen", "audit"])
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        stored = e["chronology_audit_violations"]
        self.assertTrue(stored[0]["source_quote_verified"])
        self.assertTrue(stored[0]["blocking"])

        # The same quote in another source must not be promoted by an
        # any-source fallback when the declared in-range index is wrong.
        wrong = self._audit_entry(source_index=0, source_quote=quote)
        e, _total, writes, pv = self._run_country(
            [self._reply(wrong)], rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
        self.assertEqual(e["chronology_audit"]["n_blocking"], 0)
        stored = e["chronology_audit_violations"]
        self.assertFalse(stored[0]["source_quote_verified"])
        self.assertFalse(stored[0]["blocking"])

        # Mistyped, missing, null, and out-of-range attribution cannot become
        # verified blocking evidence; repeated replies take the bounded lane.
        cases = [("missing", None, "source_index_schema"),
                 ("null", None, "source_index_schema"),
                 ("bool", True, "source_index_schema"),
                 ("float", 0.9, "source_index_schema"),
                 ("string", "1", "source_index_schema"),
                 ("object", {}, "source_index_schema"),
                 ("array", [], "source_index_schema"),
                 ("negative", -1, "source_index_range"),
                 ("out-of-range", 99, "source_index_range")]
        for marker, value, reason in cases:
            with self.subTest(marker=marker):
                entry = self._audit_entry(source_quote=quote)
                if marker == "missing":
                    entry.pop("source_index", None)
                else:
                    entry["source_index"] = value
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country(
                    [reply, reply], rec=rec, out=out)
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    [reason])

        # The documented unsupported-date null/literal-empty residual remains
        # visible and nonblocking, rather than being rejected as mistyped.
        residual = self._audit_entry(
            kind="unsupported_date", source_index=None, source_quote="",
            source_evidence_complete=False)
        e, _total, writes, pv = self._run_country(
            [self._reply(residual)], rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        stored = e["chronology_audit_violations"]
        self.assertTrue(stored[0]["quote_verified"])
        self.assertFalse(stored[0]["source_quote_verified"])
        self.assertFalse(stored[0]["blocking"])

    def test_irregular_clause_wrong_index_remains_unverified(self):
        clause = "the court held on 3 March 2020"
        rec = _rec(
            _src("Transgender care: a different policy was reported; policy records reviewed in 2024.", url="https://example.org/other"),
            _src("Transgender care: " + clause
                 + "; policy records reviewed in 2024.",
                 url="https://example.org/desired"),
            name="Synthetic Country", iso3="SYN", rid="SYN9")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        entry = self._audit_entry(source_index=0, source_quote=clause)
        e, _total, writes, pv = self._run_country(
            [self._reply(entry)], rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 1)
        stored = e["chronology_audit_violations"]
        self.assertFalse(stored[0]["source_quote_verified"])
        self.assertFalse(stored[0]["blocking"])

    def test_review_fragment_classes_fail_grounding_reaudit(self):
        fragments = (
            "2023", "29 August 2023", "2023-present",
            "2023 to present", "August 2023-present",
            "Example de Ville", "Example van Ville",
            "tuesday 29 August 2023", "via 2023", "2023 onwards",
            "2023 onward", "2023 is", "2023 was",
            "2023 through today", "2023 to date", "2023 until now",
            "2023 up to now", "2023 and later", "2023-present day",
            "alice de ville", "alice smith", "alice 2023",
            "some sentence", "the alice de ville", "they", "it is",
            "de van", "is was", "they they they", "de van der den",
            "is was were been", "alice jones", "the report",
            "the ruling 3 March 2020", "the meeting 2023",
            "Smith ruling 2023", "alice reporting 2023",
            "the building 2023", "the written 2023",
            "the city planning 2023", "the committee meeting 2023",
        )
        source = ("Transgender care: the rule applied in 2023; "
                  + "; ".join(fragments) + ".")
        rec = _rec(_src(source), name="Synthetic Country", iso3="SYN",
                   rid="SYN9")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        initial = self._audit_entry(source_quote="the rule applied in 2023")
        for fragment in fragments:
            with self.subTest(fragment=fragment):
                bad = self._audit_entry(
                    source_quote=fragment,
                    source_evidence_complete=(len(C._audit_norm(fragment)) < 8))
                e, _total, writes, pv = self._run_country(
                    [self._reply(initial), json.dumps(out),
                     self._reply(bad), self._reply(bad)], rec=rec, out=out)
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds,
                                 ["gen", "audit", "gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
                self.assertEqual(
                    e["chronology_audit_reaudit"]["audit_status"],
                    "malformed_reply")
                self.assertEqual(e["chronology_audit_reaudit"]["attempts"], 2)
                self.assertEqual(
                    Decimal(e["chronology_audit_cost_usd"]),
                    Decimal("0.003"))

    def test_advisory_relabeling_fails_and_equal_dates_stay_visible(self):
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            with self.subTest(kind=kind, case="disjoint-relabeling"):
                entry = self._audit_entry(kind=kind, source_quote="2023")
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country([reply, reply])
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    ["advisory_date_mismatch"])
            with self.subTest(kind=kind, case="equal-date-visibility"):
                rec = _rec(
                    _src("Transgender care: the rule applied in 2023."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>Transgender care: the rule applied in 2023.</p>")
                entry = self._audit_entry(
                    kind=kind,
                    quote="Transgender care: the rule applied in 2023.",
                    source_quote="the rule applied in 2023")
                e, _total, writes, pv = self._run_country(
                    [self._reply(entry)], rec=rec, out=out)
                self.assertEqual(e["status"], "written")
                self.assertEqual(len(writes), 1)
                self.assertEqual(pv.kinds, ["gen", "audit"])
                self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
                stored = e["chronology_audit_violations"]
                self.assertEqual(len(stored), 1)
                self.assertTrue(stored[0]["advisory"])
                self.assertFalse(stored[0]["blocking"])

    def test_advisory_precision_ranges_and_future_years_process(self):
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            cases = (
                ("mixed-overlap",
                 "Transgender care: the rule applied in 2024; reported on 3 March 2025.",
                 "Transgender care: the rule applied in 2024; reported on 3 March 2025.",
                 True),
                ("range-overlap",
                 "Transgender care: the rule applied 2023-2025.",
                 "2023-2025",
                 True),
                ("future-disjoint",
                 "Transgender care: the rule applied in 2040; policy records were reviewed in 2024.",
                 "2040",
                 False),
            )
            for marker, source, source_quote, visible in cases:
                with self.subTest(kind=kind, marker=marker):
                    rec = _rec(_src(source), name="Synthetic Country",
                               iso3="SYN", rid="SYN9")
                    out = _out("<p>Transgender care: the rule applied in 2024.</p>")
                    entry = self._audit_entry(kind=kind, source_quote=source_quote)
                    reply = self._reply(entry)
                    replies = [reply] if visible else [reply, reply]
                    e, _total, writes, pv = self._run_country(
                        replies, rec=rec, out=out)
                    if visible:
                        self.assertEqual(e["status"], "written")
                        self.assertEqual(len(writes), 1)
                        self.assertEqual(pv.kinds, ["gen", "audit"])
                        self.assertEqual(e["chronology_audit"]["audit_status"], "ok")
                        stored = e["chronology_audit_violations"]
                        self.assertTrue(stored[0]["advisory"])
                        self.assertFalse(stored[0]["blocking"])
                    else:
                        self.assertEqual(e["status"], "rejected")
                        self.assertEqual(writes, [])
                        self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                        self.assertEqual(e["chronology_audit"]["attempts"], 2)
                        self.assertEqual(
                            e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                            ["advisory_date_mismatch"])

    def test_reversed_ranges_stay_advisory_and_ascending_disjoint_rejects(self):
        for kind in ("dateline_as_event_date", "dateline_only_unattributed"):
            with self.subTest(kind=kind, case="reversed-unknown"):
                rec = _rec(_src(
                    "Transgender care: the rule applied 2025-2023; "
                    "policy records reviewed in 2024."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>Transgender care: the rule applied in 2024.</p>")
                entry = self._audit_entry(kind=kind, source_quote="2025-2023")
                e, _total, writes, pv = self._run_country(
                    [self._reply(entry)], rec=rec, out=out)
                self.assertEqual(e["status"], "written")
                self.assertEqual(len(writes), 1)
                self.assertEqual(pv.kinds, ["gen", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 1)
                self.assertNotIn("evidence_invalid", e["chronology_audit"])
                stored = e["chronology_audit_violations"]
                self.assertEqual(len(stored), 1)
                self.assertTrue(stored[0]["advisory"])
                self.assertFalse(stored[0]["blocking"])
                self.assertEqual(e["chronology_audit"]["n_advisory"], 1)

            with self.subTest(kind=kind, case="ascending-disjoint"):
                rec = _rec(_src(
                    "Transgender care: the rule applied 2025-2027; "
                    "policy records reviewed in 2024."),
                    name="Synthetic Country", iso3="SYN", rid="SYN9")
                out = _out("<p>Transgender care: the rule applied in 2024.</p>")
                entry = self._audit_entry(kind=kind, source_quote="2025-2027")
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country(
                    [reply, reply], rec=rec, out=out)
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    ["advisory_date_mismatch"])

    def test_malformed_schema_and_unknown_kind_bounded_no_write(self):
        valid = self._audit_entry()
        cases = (
            ("entry", "not an object", "entry_schema"),
            ("field", dict(valid, field="unknown"), "field_schema"),
            ("quote", dict(valid, quote=""), "dossier_quote_fragment"),
            ("kind", dict(valid, kind=None), "kind_schema"),
            ("unknown", dict(valid, kind="new_kind"), "unknown_kind"),
        )
        for marker, entry, reason in cases:
            with self.subTest(marker=marker):
                reply = self._reply(entry)
                e, _total, writes, pv = self._run_country([reply, reply])
                self.assertEqual(e["status"], "rejected")
                self.assertEqual(writes, [])
                self.assertEqual(pv.kinds, ["gen", "audit", "audit"])
                self.assertEqual(e["chronology_audit"]["attempts"], 2)
                self.assertEqual(
                    Decimal(e["chronology_audit_cost_usd"]),
                    Decimal("0.002"))
                self.assertEqual(
                    e["chronology_audit"]["evidence_invalid"][0]["reasons"],
                    [reason])

    def test_sentence_initial_clause_valid_retry_and_reaudit_recovers(self):
        rec = _rec(_src("Transgender care: Effective 3 March 2020."),
                   name="Synthetic Country", iso3="SYN", rid="SYN9")
        out = _out("<p>Transgender care: the rule applied in 2024.</p>")
        bad = self._audit_entry(source_quote="2020")
        good = self._audit_entry(source_quote="Effective 3 March 2020")
        clean = _out()
        e, _total, writes, pv = self._run_country(
            [self._reply(bad), self._reply(good), json.dumps(clean),
             '{"violations": []}'], rec=rec, out=out)
        self.assertEqual(e["status"], "written")
        self.assertEqual(len(writes), 1)
        self.assertEqual(pv.kinds, ["gen", "audit", "audit", "gen", "audit"])
        self.assertEqual(e["chronology_audit"]["attempts"], 2)
        self.assertEqual(e["chronology_audit"]["n_blocking"], 1)
        self.assertEqual(e["chronology_audit_reaudit"]["audit_status"], "ok")
        stored = e["chronology_audit_violations"]
        self.assertEqual(len(stored), 1)
        self.assertTrue(stored[0]["source_quote_verified"])
        self.assertTrue(stored[0]["blocking"])
        self.assertEqual(Decimal(e["chronology_audit_cost_usd"]),
                         Decimal("0.003"))


class TestSweepModes(unittest.TestCase):
    def _stores(self):
        countries = {
            "AAA": {"name": "Alpha", "iso3": "AAA", "summary": "<p>Alpha summary.</p>", "sources": []},
            "BBB": {"name": "Beta", "iso3": "BBB", "summary": "<p>Beta summary.</p>", "sources": []},
            "EMPTY": {"name": "Emptyland", "iso3": "EMP", "summary": "", "sources": []}}
        admin1 = {
            "A1": {"name": "Alpha One", "iso3": "AAA", "dossier": True, "summary": "<p>Alpha one.</p>", "sources": []},
            "A2": {"name": "Distrito Federal", "iso3": "AAA", "dossier": True, "summary": "<p>DF A.</p>", "sources": []},
            "B1": {"name": "Distrito Federal", "iso3": "BBB", "dossier": True, "summary": "<p>DF B.</p>", "sources": []},
            "NODOS": {"name": "No Dossier", "iso3": "AAA", "dossier": False, "summary": "<p>x</p>", "sources": []}}
        return countries, admin1
    def test_j_all_population_predicate(self):
        countries, admin1 = self._stores()
        self.assertEqual([r for _, r, _ in S.dossier_population(countries, admin1)], ["AAA", "BBB", "A1", "A2", "B1"])
    def test_k_all_count_matches_real_data_831(self):
        # Population predicate only (fast): the full deterministic gate scan
        # over real data is pre-existing slow (>60s) and is NOT run here;
        # CI must stay bounded. Counts cross-checked against
        # run_deterministic's population formula (233 + 598 = 831).
        countries, admin1 = S._load_stores()
        pop = S.dossier_population(countries, admin1)
        self.assertEqual(len(pop), 831)
        self.assertEqual(sum(1 for k, _, _ in pop if k == "country"), 233)
        self.assertEqual(sum(1 for k, _, _ in pop if k == "admin1"), 598)
    def test_l_exact_and_qualified_ids(self):
        countries, admin1 = self._stores()
        got = S.resolve_ids(["country:AAA", "admin1:A2", "B1", "Alpha One"], countries, admin1)
        self.assertEqual([(k, r) for k, r, _ in got], [("country", "AAA"), ("admin1", "A2"), ("admin1", "B1"), ("admin1", "A1")])
    def test_m_unknown_and_ambiguous_ids_fail(self):
        countries, admin1 = self._stores()
        for bad in (["NOPE"], ["country:NOPE"], ["admin1:"], [], [""], ["Distrito Federal"]):
            with self.assertRaises(S.SweepError, msg=str(bad)):
                S.resolve_ids(bad, countries, admin1)
    def test_n_missouri_shaped_reachable_by_exact_id_without_flag(self):
        countries = {"CTL": {"name": "Control Country", "iso3": "CTL", "summary": "<p>National.</p>", "sources": []}}
        admin1 = {"MOCTL9": dict(_MO_REC)}
        self.assertEqual(CR.chronology_grounding_problems(_MO_OUT, _MO_REC, CR.chronology_parent_context(countries["CTL"])), [])
        self.assertEqual([(k, r) for k, r, _ in S.resolve_ids(["admin1:MOCTL9"], countries, admin1)], [("admin1", "MOCTL9")])
        self.assertEqual([(k, r) for k, r, _ in S.resolve_ids(["MOCTL9"], countries, admin1)], [("admin1", "MOCTL9")])
    def test_o_credential_fail_fast(self):
        import tempfile, os
        countries, admin1 = self._stores(); out = {"records": []}
        orig = S.PM.has_credential; S.PM.has_credential = lambda: False
        fd, path = tempfile.mkstemp(suffix=".json"); os.close(fd)
        try:
            with self.assertRaises(S.SweepError):
                S._audit_mode(out, countries, admin1, "all", None, Decimal("5"), path)
        finally:
            S.PM.has_credential = orig; Path(path).unlink(missing_ok=True)
    def test_p_cost_cap_aborts_nonzero_and_flushes(self):
        import tempfile, os
        countries, admin1 = self._stores(); out = {"records": []}
        origc = S.PM.has_credential; origa = C.PM.call_chronology_audit
        S.PM.has_credential = lambda: True
        C.PM.call_chronology_audit = lambda m, s, u: _stub('{"violations": []}', cost="0.60")
        fd, path = tempfile.mkstemp(suffix=".json"); os.close(fd)
        try:
            code, summary = S._audit_mode(out, countries, admin1, "all", None, Decimal("1.00"), path)
        finally:
            S.PM.has_credential = origc; C.PM.call_chronology_audit = origa
        self.assertEqual(code, 1); self.assertIn("aborted", out["audit"])
        saved = json.loads(Path(path).read_text(encoding="utf-8"))
        self.assertGreater(len(saved["audit"]["records"]), 0); Path(path).unlink(missing_ok=True)
    def test_q_malformed_audit_sweep_nonzero(self):
        import tempfile, os
        countries, admin1 = self._stores(); out = {"records": []}
        origc = S.PM.has_credential; origa = C.PM.call_chronology_audit
        S.PM.has_credential = lambda: True
        state = {"n": 0}
        def fake(m, s, u):
            state["n"] += 1; return _stub("broken {")
        C.PM.call_chronology_audit = fake
        fd, path = tempfile.mkstemp(suffix=".json"); os.close(fd)
        try:
            code, summary = S._audit_mode(out, countries, admin1, "ids", ["country:AAA"], Decimal("5"), path)
        finally:
            S.PM.has_credential = origc; C.PM.call_chronology_audit = origa
        self.assertEqual(code, 1); self.assertEqual(summary["counts"]["malformed_reply"], 1)
        Path(path).unlink(missing_ok=True)
    def test_r_no_dummy_key_preemption_in_sweep_source(self):
        src = (HERE / "chronology_sweep.py").read_text(encoding="utf-8")
        self.assertNotIn('setdefault("OPENROUTER_KEY"', src)
        self.assertNotIn('"OPENROUTER_KEY", "dummy"', src)

class TestCascade9LaneConstants(unittest.TestCase):
    def test_s_cascade9_lane_constants(self):
        self.assertEqual(C.CASCADE9_FORCED.name, "cascade9-forced-inclusion.json")
        self.assertNotIn("cascade9", C._RUN_DATES)
        old = os.environ.get("CASCADE9_RUN_DATE")
        os.environ["CASCADE9_RUN_DATE"] = "20270115"
        try:
            self.assertIn("cascade9-20270115", C._run_id("cascade9"))
        finally:
            if old is None:
                os.environ.pop("CASCADE9_RUN_DATE", None)
            else:
                os.environ["CASCADE9_RUN_DATE"] = old
        self.assertEqual(C._manifest_name("cascade9"), "dossier-quality-manifest-cascade9.json")
        if C.CASCADE9_FORCED.exists():
            doc = json.loads(C.CASCADE9_FORCED.read_text(encoding="utf-8"))
            entries = doc.get("entries") if isinstance(doc, dict) else doc
            self.assertEqual(entries, [])

if __name__ == "__main__":
    unittest.main()
