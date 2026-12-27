#!/usr/bin/env python3
"""Regression tests for the source-relevance failure class (Western Cape
forensic root cause): floor overrides must never retain dropped sources,
the relevance gate must quarantine zero-hit/no-KEEP-verdict sources from
writer inventories without auto-pruning vocabulary false positives that
carry a per-link KEEP verdict, the cascade pre-gate must flag them, and
the per-link review tooling must enforce its verdict schema.

Wired into the standard suite (see .github/workflows/validate.yml).
No network, no credentials, no model calls: consolidate_record is
imported with a dummy key and the LLM caller is stubbed.
Run: python3 tools/test_source_relevance.py
"""
import copy
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
os.environ.setdefault("OPENROUTER_KEY", "dummy-test-key")

import apply_links as AL  # noqa: E402
import audit_relevance_results as AR  # noqa: E402
import consolidate_record as CR  # noqa: E402
import review_flagged_links as RFL  # noqa: E402
import review_link as RL  # noqa: E402
import source_relevance as SR  # noqa: E402
import sweep_source_relevance as SWEEP  # noqa: E402

OFF_TOPIC = {"url": "https://example.org/khoi-heritage-case",
             "summary": "Court case note on intangible heritage and "
                        "consultation rights for an indigenous community."}
ON_TOPIC = {"url": "https://example.org/trans-stadium-incident",
            "summary": "A trans woman was threatened with removal from a "
                       "stadium bathroom; police declined to intervene."}
MOVILH = {"url": "https://www.movilh.cl/informe-anual",
          "summary": "Movilh XXIII annual report: the region held 5.89% of "
                     "the national case total, third-highest share."}


def _stats():
    return {"ap": 0, "skip": 0, "checked": 0, "dropped": 0,
            "added": 0, "floor": 0}


class TestFloorDropsLand(unittest.TestCase):
    def test_apply_links_floor_drop_lands_below_two(self):
        # The b016/Western Cape shape: 2 sources, one correct drop ->
        # kept=1 < 2. Old code kept both sources + flag; new code writes
        # the pruned list AND sets needsIntake.
        rec = {"sources": [dict(OFF_TOPIC), dict(ON_TOPIC)],
               "blindSourceSummaries": ["blind off", "blind on"],
               "needsIntake": False}
        u = {"who": "country:XXX",
             "verdicts": [{"url": OFF_TOPIC["url"], "keep": False},
                          {"url": ON_TOPIC["url"], "keep": True}]}
        stats = _stats()
        self.assertTrue(AL.merge_one(u, rec, stats))
        self.assertEqual([s["url"] for s in rec["sources"]],
                         [ON_TOPIC["url"]])
        self.assertTrue(rec["needsIntake"])
        self.assertEqual(rec["blindSourceSummaries"], ["blind on"])
        self.assertEqual(stats["dropped"], 1)

    def test_apply_links_all_dropped_lands_empty(self):
        rec = {"sources": [dict(OFF_TOPIC)]}
        u = {"who": "x", "verdicts": [{"url": OFF_TOPIC["url"],
                                       "keep": False}]}
        self.assertTrue(AL.merge_one(u, rec, _stats()))
        self.assertEqual(rec["sources"], [])
        self.assertTrue(rec["needsIntake"])

    def test_apply_links_normal_path_unchanged(self):
        third = {"url": "https://example.org/gay-pride-report",
                 "summary": "Pride march policing report."}
        rec = {"sources": [dict(OFF_TOPIC), dict(ON_TOPIC), dict(third)],
               "needsIntake": True}
        u = {"who": "x", "needs_intake": False,
             "verdicts": [{"url": OFF_TOPIC["url"], "keep": False}]}
        self.assertTrue(AL.merge_one(u, rec, _stats()))
        self.assertEqual(len(rec["sources"]), 2)
        self.assertFalse(rec["needsIntake"])

    def test_audit_prunable_never_subtracts_from_drop_set(self):
        sources = [dict(OFF_TOPIC), dict(ON_TOPIC)]
        verdicts = {OFF_TOPIC["url"]: {"keep": False, "on_topic": False,
                                       "supports": "no", "note": "mechanical"},
                    ON_TOPIC["url"]: {"keep": True, "on_topic": True,
                                      "supports": "yes"}}
        drop, floor_signal, needs = AR.prunable(sources, verdicts)
        self.assertEqual(drop, {OFF_TOPIC["url"]})
        self.assertEqual(floor_signal, [OFF_TOPIC["url"]])  # signal only
        self.assertTrue(needs)

    def test_audit_prunable_all_bad_drops_everything(self):
        sources = [dict(OFF_TOPIC),
                   {"url": "https://example.org/heritage-act",
                    "summary": "Traditional leadership act commentary."}]
        verdicts = {s["url"]: {"keep": False, "on_topic": False,
                               "supports": "no"} for s in sources}
        drop, floor_signal, needs = AR.prunable(sources, verdicts)
        self.assertEqual(drop, {s["url"] for s in sources})
        self.assertEqual(len(floor_signal), AR.FLOOR)
        self.assertTrue(needs)


class TestRelevanceGate(unittest.TestCase):
    def test_vocab_corrected_v3(self):
        self.assertTrue(SR.has_trans_vocab("SOGI-based hate crime data"))
        self.assertTrue(SR.has_trans_vocab("sodomy prosecutions continued"))
        self.assertTrue(SR.has_trans_vocab("their pronouns were respected"))
        self.assertTrue(SR.has_trans_vocab("gender marker change denied"))
        self.assertTrue(SR.has_trans_vocab("LSBTIQ organisations met"))
        self.assertFalse(SR.has_trans_vocab(OFF_TOPIC["summary"]))

    def test_flags_zero_hit_no_verdict(self):
        probs = SR.source_relevance_problems([OFF_TOPIC, ON_TOPIC],
                                             verdicts={})
        self.assertEqual(len(probs), 1)
        self.assertIn(OFF_TOPIC["url"], probs[0])
        self.assertIn("zero-hit no on-topic verdict", probs[0])

    def test_keep_verdict_rescues_vocab_false_positive(self):
        # Movilh-type: zero vocabulary hits, but an authoritative per-link
        # KEEP verdict exists -> must NOT flag/prune.
        verdicts = {MOVILH["url"]: {"keep": True, "on_topic": True}}
        self.assertEqual(SR.source_relevance_problems([MOVILH],
                                                      verdicts=verdicts), [])
        rec = {"sources": [dict(MOVILH), dict(ON_TOPIC)]}
        kept, dropped = CR.relevant_claims(rec, verdicts=verdicts)
        self.assertIn(MOVILH["url"], [s["url"] for s in kept])

    def test_on_topic_context_only_rescues_vocab_false_positive(self):
        # on_topic=true context_only (keep=false) is LGBT-relevant but
        # was judged against one record's jurisdiction: it rescues a
        # zero-hit source from the gate (and relevant_claims keeps it).
        v = {"keep": False, "on_topic": True, "context_only": True}
        self.assertEqual(SR.source_relevance_problems(
            [MOVILH], verdicts={MOVILH["url"]: v}), [])
        rec = {"sources": [dict(MOVILH), dict(ON_TOPIC)]}
        kept, dropped = CR.relevant_claims(
            rec, verdicts={MOVILH["url"]: v})
        self.assertIn(MOVILH["url"], [s["url"] for s in kept])
        self.assertFalse(any("source-relevance" in r for _, r in dropped))

    def test_off_topic_and_unverifiable_do_not_rescue(self):
        for v in ({"keep": False, "on_topic": False},
                  {"keep": False, "on_topic": False,
                   "context_only": True},
                  {"keep": True, "on_topic": False},
                  {"keep": True, "on_topic": True, "context_only": True}):
            probs = SR.source_relevance_problems(
                [MOVILH], verdicts={MOVILH["url"]: v})
            self.assertEqual(len(probs), 1, v)
        # CASCADE-7: unverifiable (keep=null AND on_topic=null) does not
        # rescue the source into the writer inventory, but is NOT a
        # source_relevance_problem either: it is quarantined from
        # writer/blind derivation by relevant_claims with an
        # 'unverifiable-quarantine' reason, and stays in visible
        # sources[] -- so carrier records can still pass the gate.
        v_unver = {"keep": None, "on_topic": None}
        self.assertEqual(SR.source_relevance_problems(
            [MOVILH], verdicts={MOVILH["url"]: v_unver}), [])
        self.assertEqual(SR.flagged_sources(
            [MOVILH], verdicts={MOVILH["url"]: v_unver}), [])
        self.assertTrue(SR.is_unverifiable_verdict(v_unver))
        self.assertEqual(
            SR.unverifiable_verdict_urls({MOVILH["url"]: v_unver}),
            {MOVILH["url"]})
        rec_unver = {"sources": [dict(MOVILH), dict(ON_TOPIC)]}
        kept_u, dropped_u = CR.relevant_claims(
            rec_unver, verdicts={MOVILH["url"]: v_unver})
        self.assertEqual([s["url"] for s in kept_u], [ON_TOPIC["url"]])
        self.assertTrue(any(
            "unverifiable-quarantine" in r for _, r in dropped_u))
        # visible sources[] retained (relevant_claims never mutates rec)
        self.assertEqual([s["url"] for s in rec_unver["sources"]],
                         [MOVILH["url"], ON_TOPIC["url"]])
        # unverifiable with vocabulary hits is quarantined too
        # (the verdict, not vocab, drives the quarantine)
        kept_hit, dropped_hit = CR.relevant_claims(
            {"sources": [dict(ON_TOPIC)]},
            verdicts={ON_TOPIC["url"]: v_unver})
        self.assertEqual(kept_hit, [])
        self.assertTrue(any(
            "unverifiable-quarantine" in r for _, r in dropped_hit))
        # partial-null verdicts are NOT unverifiable per CASCADE-7
        # definition (keep=null AND on_topic=null): one-null still flags
        for v_partial in ({"keep": None, "on_topic": True},
                          {"keep": True, "on_topic": None}):
            self.assertFalse(SR.is_unverifiable_verdict(v_partial), v_partial)
        # off-topic quarantine also lands in relevant_claims.
        rec = {"sources": [dict(MOVILH)]}
        kept, dropped = CR.relevant_claims(
            rec, verdicts={MOVILH["url"]: {"keep": False,
                                            "on_topic": False}})
        self.assertEqual(kept, [])
        self.assertTrue(any("source-relevance" in r for _, r in dropped))

    def test_relevant_claims_quarantines_off_topic(self):
        rec = {"sources": [dict(OFF_TOPIC), dict(ON_TOPIC)]}
        kept, dropped = CR.relevant_claims(rec, verdicts={})
        self.assertEqual([s["url"] for s in kept], [ON_TOPIC["url"]])
        self.assertTrue(any("source-relevance" in reason
                            for _, reason in dropped))
        # on_topic=true context_only twin of the off-topic shape is kept.
        ctx = {OFF_TOPIC["url"]: {"keep": False, "on_topic": True,
                                  "context_only": True}}
        kept2, dropped2 = CR.relevant_claims(rec, verdicts=ctx)
        self.assertEqual([s["url"] for s in kept2],
                         [OFF_TOPIC["url"], ON_TOPIC["url"]])
        self.assertEqual(dropped2, [])
        inventory = CR.build_user(rec).split("SOURCE CLAIM INVENTORY")[1]
        self.assertNotIn("heritage", inventory.lower())

    def test_dead_source_semantics_preserved(self):
        dead = {"url": "https://example.org/dead",
                "summary": "not retrievable at research time (HTTP 403)"}
        kept, dropped = CR.relevant_claims({"sources": [dead]}, verdicts={})
        self.assertEqual(kept, [])
        self.assertIn("dead-source", dropped[0][1])

    def test_load_link_review_verdicts_from_dir(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            (d / f"{RL.cache_key(MOVILH['url'])}.json").write_text(json.dumps(
                {"url": MOVILH["url"], "keep": True, "on_topic": True}))
            (d / "_summary.json").write_text(json.dumps(
                {"url": "https://example.org/not-a-verdict", "keep": True}))
            verdicts = SR.load_link_review_verdicts(d)
            self.assertIn(MOVILH["url"], verdicts)
            self.assertNotIn("https://example.org/not-a-verdict", verdicts)


class TestPerLinkReviewTooling(unittest.TestCase):
    def test_verdict_schema(self):
        good = RL.validate_verdict(
            {"keep": True, "on_topic": True, "context_only": False,
             "rewritten_summary": "Faithful summary.", "note": "evidence"},
            ON_TOPIC["url"], "model-x", 0.001)
        self.assertEqual(set(good), {"url", "keep", "on_topic",
                                     "context_only", "rewritten_summary",
                                     "note", "model", "spend",
                                     "text_truncated"})
        self.assertIs(good["text_truncated"], False)
        with self.assertRaises(ValueError):  # keep without summary
            RL.validate_verdict(
                {"keep": True, "on_topic": True, "context_only": False,
                 "rewritten_summary": None, "note": "x"},
                ON_TOPIC["url"], "m", None)
        with self.assertRaises(ValueError):  # context_only + keep
            RL.validate_verdict(
                {"keep": True, "on_topic": True, "context_only": True,
                 "rewritten_summary": "x", "note": "x"},
                ON_TOPIC["url"], "m", None)
        with self.assertRaises(ValueError):  # missing key
            RL.validate_verdict({"keep": False}, ON_TOPIC["url"], "m", None)

    def test_prompt_is_single_link_and_verifies(self):
        p = RL.build_prompt(ON_TOPIC["url"], "T", "S", "Place", "PLC",
                            "ctx", "page text", "cache:x.txt")
        self.assertIn(ON_TOPIC["url"], p)
        self.assertIn("verify the stored description", p)
        self.assertIn("ONE", RL.SYSTEM)

    def test_one_call_per_url_and_resumable(self):
        rows = [{"kind": "country", "id": "AAA", "name": "A",
                 "url": OFF_TOPIC["url"], "title": None,
                 "summary": OFF_TOPIC["summary"]},
                {"kind": "adm1_dossier", "id": "a1", "name": "B",
                 "url": OFF_TOPIC["url"], "title": None,
                 "summary": OFF_TOPIC["summary"]},
                {"kind": "country", "id": "BBB", "name": "C",
                 "url": ON_TOPIC["url"], "title": None,
                 "summary": ON_TOPIC["summary"]}]
        calls = []

        # Offline guarantee: any bounded fetch is a test failure, never a
        # real network call (a prior hang came from exactly this path).
        def _no_fetch(url):
            raise AssertionError(f"test must not fetch: {url}")

        orig_fetch = RL.bounded_fetch
        RL.bounded_fetch = _no_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig_fetch)

        def stub(system, user, model):
            urls = [OFF_TOPIC["url"], ON_TOPIC["url"]]
            calls.append(next(u for u in urls if u in user))
            return {"keep": False, "on_topic": False, "context_only": False,
                    "rewritten_summary": None, "note": "stub"}, 0.001

        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            # Seed usable caches: an uncached URL with fetch=False is now
            # (correctly) unverifiable and never reaches the stub caller.
            fd = d / "fetched"
            fd.mkdir()
            for u in (OFF_TOPIC["url"], ON_TOPIC["url"]):
                h = RL.cache_key(u)
                (fd / f"{h}.txt").write_text("usable page text " * 30)
                (fd / f"{h}.meta").write_text(json.dumps({"url": u}))
            s1 = RFL.run(rows, review_dir=d, caller=stub, fetch=False,
                         fetched_dir=fd)
            self.assertEqual(sorted(calls),
                             sorted([OFF_TOPIC["url"], ON_TOPIC["url"]]))
            self.assertEqual(s1["reviewed_now"], 2)
            self.assertEqual(s1["failed"], {})
            self.assertAlmostEqual(s1["spend_known_usd"], 0.002)
            self.assertTrue((d / f"{RL.cache_key(OFF_TOPIC['url'])}.json")
                            .exists())
            calls.clear()
            s2 = RFL.run(rows, review_dir=d, caller=stub, fetch=False,
                         fetched_dir=fd)
            self.assertEqual(calls, [])  # resumable: nothing re-reviewed
            self.assertEqual(s2["skipped_existing"], 2)

    def test_sweep_flags_only_dossier_zero_hit_with_summary(self):
        countries = {"AAA": {"name": "A", "sources": [dict(OFF_TOPIC),
                                                      dict(ON_TOPIC)]}}
        admin1 = {
            "d1": {"name": "Dossier", "dossier": True,
                   "sources": [dict(MOVILH)]},
            "n1": {"name": "NonDossier", "dossier": False,
                   "sources": [dict(OFF_TOPIC),
                               {"url": "https://example.org/bare"}]},
        }
        doc = SWEEP.sweep(countries, admin1)
        urls = {r["url"] for r in doc["instances"]}
        self.assertEqual(urls, {OFF_TOPIC["url"], MOVILH["url"]})
        self.assertEqual(doc["instance_count"], 2)  # non-dossier excluded


class TestCacheHardening(unittest.TestCase):
    """Poisoned/unusable caches must yield `unverifiable` (keep=null),
    never a false off-topic drop. Fully offline: bounded_fetch and
    pdftotext are mocked/tripwired, the model caller is stubbed."""

    BLOCK_PAGE = ("<html><head><title>Attention Required! | Cloudflare</title>"
                  "</head><body>Sorry, you have been blocked. You are unable "
                  "to access this site.</body></html>")
    GOOD_PAGE = ("<html><head><title>Report</title></head><body>Transgender "
                 + "travel advice and gender-marker rules " * 20
                 + "</body></html>")

    def _fetched_dir(self, td, url, content):
        d = Path(td)
        h = RL.cache_key(url)
        data = content if isinstance(content, bytes) \
            else content.encode()
        (d / f"{h}.txt").write_bytes(data)
        (d / f"{h}.meta").write_text(json.dumps({"url": url}))
        return d

    @staticmethod
    def _keep_stub(system, user, model):
        return {"keep": True, "on_topic": True, "context_only": False,
                "rewritten_summary": "Faithful summary.",
                "note": "stub evidence"}, 0.001

    @staticmethod
    def _boom_caller(system, user, model):
        raise AssertionError("model must not be called for unverifiable")

    def test_cache_quality_categories(self):
        self.assertEqual(RL.cache_quality(None)[0], "missing")
        self.assertEqual(RL.cache_quality(self.BLOCK_PAGE)[0], "block")
        self.assertEqual(RL.cache_quality(
            b"%PDF-1.7 " + b"\x00\x01" * 50)[0], "pdf")
        self.assertEqual(RL.cache_quality(b"\x00\xff" * 300)[0], "binary")
        self.assertEqual(RL.cache_quality("")[0], "empty")
        self.assertEqual(RL.cache_quality("<title>404 Not Found</title>"
                                          + "x" * 300)[0], "error")
        self.assertEqual(RL.cache_quality(self.GOOD_PAGE)[0], "usable")

    def test_block_cache_refetch_blocked_is_unverifiable(self):
        url = "https://example.org/russia-advisory"
        fetches = []

        def fake_fetch(u):
            fetches.append(u)
            return self.BLOCK_PAGE, "fetched:http403"

        orig, RL.bounded_fetch = RL.bounded_fetch, fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            d = self._fetched_dir(td, url, self.BLOCK_PAGE)
            v = RL.review_link(url, caller=self._boom_caller,
                               fetched_dir=d, fetch=True)
        self.assertEqual(fetches, [url])  # exactly one bounded re-fetch
        self.assertIsNone(v["keep"])
        self.assertIsNone(v["on_topic"])
        self.assertFalse(v["context_only"])
        self.assertIsNone(v["rewritten_summary"])
        self.assertIn("needs re-fetch", v["note"])
        self.assertTrue(RL.is_unverifiable_verdict(v))
        # schema-valid through the strict validator
        out = RL.validate_verdict(
            {"keep": None, "on_topic": None, "context_only": False,
             "rewritten_summary": None, "note": v["note"]}, url, "m", None)
        self.assertIsNone(out["keep"])
        with self.assertRaises(ValueError):  # half-null is invalid
            RL.validate_verdict(
                {"keep": None, "on_topic": False, "context_only": False,
                 "rewritten_summary": None, "note": "x"}, url, "m", None)

    def test_block_cache_no_fetch_is_unverifiable_without_model(self):
        url = "https://example.org/blocked"
        with tempfile.TemporaryDirectory() as td:
            d = self._fetched_dir(td, url, self.BLOCK_PAGE)
            v = RL.review_link(url, caller=self._boom_caller,
                               fetched_dir=d, fetch=False)
        self.assertTrue(RL.is_unverifiable_verdict(v))

    def test_usable_cache_classifies_normally(self):
        url = "https://example.org/good"

        def no_fetch(u):
            raise AssertionError("usable cache must not trigger re-fetch")

        orig, RL.bounded_fetch = RL.bounded_fetch, no_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            d = self._fetched_dir(td, url, self.GOOD_PAGE)
            v = RL.review_link(url, caller=self._keep_stub,
                               fetched_dir=d, fetch=True)
        self.assertTrue(v["keep"])
        self.assertTrue(str(v["page_source"]).startswith("cache:"))

    def test_binary_pdf_pdftotext_present_and_absent(self):
        url = "https://example.org/report.pdf"
        pdf_bytes = b"%PDF-1.7 " + b"stream\x00\xff" * 40
        with tempfile.TemporaryDirectory() as td:
            d = self._fetched_dir(td, url, pdf_bytes)
            orig_which, orig_extract = RL.shutil.which, RL.extract_pdf_text
            self.addCleanup(setattr, RL.shutil, "which", orig_which)
            self.addCleanup(setattr, RL, "extract_pdf_text", orig_extract)
            # pdftotext absent -> binary -> (fetch off) unverifiable,
            # never a keep/drop guess from binary bytes.
            RL.shutil.which = lambda _x: None
            v = RL.review_link(url, caller=self._boom_caller,
                               fetched_dir=d, fetch=False)
            self.assertTrue(RL.is_unverifiable_verdict(v))
            # pdftotext present with usable extraction -> normal classify.
            RL.shutil.which = lambda _x: "/usr/bin/pdftotext"
            RL.extract_pdf_text = lambda raw: "extracted trans report " * 20
            v2 = RL.review_link(url, caller=self._keep_stub,
                                fetched_dir=d, fetch=False)
            self.assertTrue(v2["keep"])
            self.assertIn("pdf-text", str(v2["page_source"]))

    def test_unverifiable_never_pruned_nor_rescued(self):
        u = MOVILH["url"]
        # apply_links: keep=None must be retained.
        rec = {"sources": [dict(MOVILH)]}
        unit = {"who": "x", "verdicts": [
            {"url": u, "keep": None, "on_topic": None,
             "context_only": False, "rewritten_summary": None,
             "note": "unverifiable"}]}
        self.assertTrue(AL.merge_one(unit, rec, _stats()))
        self.assertEqual([s["url"] for s in rec["sources"]], [u])
        # audit applier prunable(): null/null is not a drop.
        drop, _sig, _needs = AR.prunable(
            [dict(MOVILH)],
            {u: {"keep": None, "on_topic": None}})
        self.assertEqual(drop, set())
        # source_relevance (CASCADE-7): unverifiable does not rescue
        # into the writer inventory, but is not flagged as a relevance
        # problem either -- relevant_claims quarantines it from
        # writer/blind derivation while sources[] retains it.
        probs = SR.source_relevance_problems(
            [MOVILH], verdicts={u: {"keep": None, "on_topic": None}})
        self.assertEqual(probs, [])
        # KEEP rescue still works alongside the new verdict kind.
        self.assertEqual(SR.source_relevance_problems(
            [MOVILH],
            verdicts={u: {"keep": True, "on_topic": True}}), [])

    def test_driver_counts_unverifiable_separately(self):
        rows = [{"kind": "country", "id": "AAA", "name": "A",
                 "url": MOVILH["url"], "title": None,
                 "summary": MOVILH["summary"]}]

        def unverifiable_stub(system, user, model):
            return {"keep": None, "on_topic": None, "context_only": False,
                    "rewritten_summary": None, "note": "needs re-fetch"}, None

        def no_fetch(u):
            raise AssertionError(f"driver test must not fetch: {u}")

        orig, RL.bounded_fetch = RL.bounded_fetch, no_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            s = RFL.run(rows, review_dir=d, caller=unverifiable_stub,
                        fetch=False)
            self.assertEqual(s["unverifiable"], 1)
            self.assertEqual(s["drop"], 0)
            self.assertEqual(s["keep"], 0)
            self.assertEqual(s["failures"], 0)
            self.assertTrue((d / f"{RL.cache_key(MOVILH['url'])}.json")
                            .exists())  # unverifiable verdicts persist


class TestPdfAwareFetch(unittest.TestCase):
    """PDF-aware bounded fetch: larger cap/timeout for PDFs (by URL,
    content-type, or %PDF magic), HTML cap unchanged, extracted-text
    prompt cap enforced, full-fetch-no-text -> unverifiable. Fully
    offline: urllib + extract_pdf_text are mocked, caller stubbed."""

    class _FakeHeaders:
        def __init__(self, ctype="text/html"):
            self._ctype = ctype
        def get_content_type(self):
            return self._ctype
        def get(self, k, d=None):
            return self._ctype if k.lower() == "content-type" else d

    class _FakeResp:
        def __init__(self, body, ctype="text/html", status=200):
            self._body = body
            self.headers = TestPdfAwareFetch._FakeHeaders(ctype)
            self.status = status
            self.read_sizes = []
            self._pos = 0
        def read(self, n=-1):
            self.read_sizes.append(n)
            if n < 0:
                n = len(self._body) - self._pos
            chunk = self._body[self._pos:self._pos + n]
            self._pos += len(chunk)
            return chunk
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def _patch_urlopen(self, resp, seen):
        def fake(req, timeout=None):
            seen.append(timeout)
            return resp
        orig, RL.urllib.request.urlopen = RL.urllib.request.urlopen, fake
        self.addCleanup(setattr, RL.urllib.request, "urlopen", orig)

    def test_pdf_detection_selects_larger_cap(self):
        # URL-based: .pdf route uses the 15 MB cap + 90 s timeout and is
        # not truncated at the 400 KB HTML cap.
        body = b"%PDF-1.7 " + b"x" * (RL.MAX_FETCH_BYTES + 5000)
        resp = self._FakeResp(body, ctype="application/pdf")
        seen = []
        self._patch_urlopen(resp, seen)
        orig_extract, RL.extract_pdf_text = RL.extract_pdf_text, lambda raw: "extracted " * 100
        self.addCleanup(setattr, RL, "extract_pdf_text", orig_extract)
        text, status = RL.bounded_fetch("https://example.org/big-report.pdf")
        self.assertEqual(seen, [RL.PDF_FETCH_TIMEOUT_S])
        self.assertEqual(resp.read_sizes[0], RL.MAX_PDF_FETCH_BYTES + 1)
        self.assertIn("pdf-text", status)
        self.assertTrue(text.startswith("extracted "))
        # Detection helpers: URL (.pdf, case/query-insensitive), non-.pdf.
        self.assertTrue(RL.is_pdf_url("https://example.org/A.PDF?dl=1"))
        self.assertFalse(RL.is_pdf_url("https://example.org/page.html"))
        self.assertTrue(RL.is_pdf_magic(b"%PDF-1.7 ..."))
        self.assertFalse(RL.is_pdf_magic(b"<html>"))

    def test_html_cap_and_timeout_unchanged(self):
        body = ("<html><body>" + "trans visitor advice " * 100 + "</body></html>").encode()
        resp = self._FakeResp(body, ctype="text/html")
        seen = []
        self._patch_urlopen(resp, seen)
        text, status = RL.bounded_fetch("https://example.org/page.html")
        self.assertEqual(seen, [RL.FETCH_TIMEOUT_S])
        self.assertEqual(resp.read_sizes[0], RL.MAX_FETCH_BYTES + 1)
        self.assertEqual(RL.MAX_FETCH_BYTES, 400_000)
        self.assertTrue(status.startswith("fetched:http200"))
        self.assertIn("visitor", text)

    def test_pdf_magic_upgrades_cap_for_non_pdf_url(self):
        # A non-.pdf URL serving %PDF (magic) must not be truncated at
        # the HTML cap: head read sees magic, remainder read completes it.
        body = b"%PDF-1.7 " + b"y" * (RL.MAX_FETCH_BYTES + 5000)
        resp = self._FakeResp(body, ctype="application/octet-stream")
        seen = []
        self._patch_urlopen(resp, seen)
        captured = {}
        def fake_extract(raw):
            captured["len"] = len(raw)
            return "extracted " * 100
        orig_extract, RL.extract_pdf_text = RL.extract_pdf_text, fake_extract
        self.addCleanup(setattr, RL, "extract_pdf_text", orig_extract)
        text, status = RL.bounded_fetch("https://example.org/download?id=42")
        self.assertEqual(captured["len"], len(body))  # full body, not 400 KB
        self.assertIn("pdf-text", status)

    def test_truncated_binary_pdf_cache_triggers_full_refetch_and_classify(self):
        # The Movilh shape: truncated binary-PDF cache -> one PDF-aware
        # full re-fetch -> extraction -> model classification (KEEP).
        url = "https://example.org/report.pdf"
        trunc = b"%PDF-1.7 " + b"\x00\xff" * 100  # no %%EOF: truncated
        fetches = []
        full_text = "Annual report on LGBTIQ+ persons and gender diversity. " * 60
        def fake_fetch(u):
            fetches.append(u)
            self.assertTrue(RL.is_pdf_url(u))  # PDF-aware route selected
            return full_text, "fetched:http200:pdf-text"
        orig_fetch, RL.bounded_fetch = RL.bounded_fetch, fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig_fetch)
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            h = RL.cache_key(url)
            (d / f"{h}.txt").write_bytes(trunc)
            (d / f"{h}.meta").write_text(json.dumps({"url": url}))
            v = RL.review_link(url, caller=TestCacheHardening._keep_stub,
                               fetched_dir=d, fetch=True)
        self.assertEqual(fetches, [url])
        self.assertTrue(v["keep"])
        self.assertTrue(v["on_topic"])
        self.assertIn("pdf-text", str(v["page_source"]))

    def test_full_pdf_extractable_classifies_via_model(self):
        url = "https://example.org/full.pdf"
        def fake_fetch(u):
            return "creeping criminalisation of LGBT people " * 40, "fetched:http200:pdf-text"
        orig_fetch, RL.bounded_fetch = RL.bounded_fetch, fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig_fetch)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=TestCacheHardening._keep_stub,
                               fetched_dir=Path(td), fetch=True)
        self.assertTrue(v["keep"])
        self.assertTrue(v["on_topic"])

    def test_blocked_403_is_unverifiable_no_model_call(self):
        url = "https://example.org/blocked.pdf"
        def fake_fetch(u):
            return None, "fetch-failed:HTTPError:403"
        orig_fetch, RL.bounded_fetch = RL.bounded_fetch, fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig_fetch)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=TestCacheHardening._boom_caller,
                               fetched_dir=Path(td), fetch=True)
        self.assertTrue(RL.is_unverifiable_verdict(v))
        self.assertIn("403", v["note"])

    def test_pdf_no_text_after_full_fetch_is_unverifiable(self):
        # Scanned-image PDF: full fetch succeeds but yields no text.
        url = "https://example.org/scanned.pdf"
        def fake_fetch(u):
            return b"%PDF-1.7 scanned image bytes".decode("utf-8", "replace"), "fetched:http200:binary-pdf"
        orig_fetch, RL.bounded_fetch = RL.bounded_fetch, fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig_fetch)
        orig_extract, RL.extract_pdf_text = RL.extract_pdf_text, lambda raw: None
        self.addCleanup(setattr, RL, "extract_pdf_text", orig_extract)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=TestCacheHardening._boom_caller,
                               fetched_dir=Path(td), fetch=True)
        self.assertTrue(RL.is_unverifiable_verdict(v))

    def test_extracted_text_prompt_cap_enforced(self):
        big = "x" * (RL.MAX_PDF_PAGE_CHARS + 5000)
        p_pdf = RL.build_prompt("https://example.org/r.pdf", page_text=big,
                                page_source="fetched:http200:pdf-text")
        self.assertIn(big[:RL.MAX_PDF_PAGE_CHARS], p_pdf)
        self.assertNotIn(big, p_pdf)  # tail beyond cap not fed to model
        p_html = RL.build_prompt("https://example.org/p.html", page_text=big,
                                 page_source="cache:x.txt")
        self.assertNotIn(big[:RL.MAX_PAGE_CHARS + 1], p_html)
        # CASCADE-6 caps raised so typical articles/reports fit whole.
        self.assertEqual(RL.MAX_PAGE_CHARS, 120_000)
        self.assertEqual(RL.MAX_PDF_PAGE_CHARS, 150_000)

    def test_pymupdf_fallback_when_pdftotext_absent(self):
        # pdftotext unavailable -> pymupdf path is attempted (mocked
        # import via extract helper) without network.
        orig_which, orig_py = RL.shutil.which, RL._extract_pdf_text_pymupdf
        self.addCleanup(setattr, RL.shutil, "which", orig_which)
        self.addCleanup(setattr, RL, "_extract_pdf_text_pymupdf", orig_py)
        RL.shutil.which = lambda _x: None
        RL._extract_pdf_text_pymupdf = lambda data: "pymupdf extracted " * 30
        self.assertEqual(RL.extract_pdf_text(b"%PDF-1.7 junk"),
                         "pymupdf extracted " * 30)


class TestFetchResilience(unittest.TestCase):
    """General fetch resilience: browser UA, block->retry->Wayback,
    all-routes-fail -> unverifiable (never drop), scanned PDF ->
    unverifiable, and driver --only-unverifiable selection. Fully
    offline: urllib is mocked, the model caller is stubbed."""

    GOOD = ("<html><body>Transgender visitor guidance on gender markers, "
            "policing and safety. " * 15 + "</body></html>")
    BLOCK = ("<html><head><title>Just a moment...</title></head><body>Attention "
             "Required. Sorry, you have been blocked.</body></html>")

    def _save_urlopen(self, fake):
        orig = RL.urllib.request.urlopen
        RL.urllib.request.urlopen = fake
        self.addCleanup(setattr, RL.urllib.request, "urlopen", orig)

    def _resp(self, body, ctype="text/html"):
        return TestPdfAwareFetch._FakeResp(
            body.encode() if isinstance(body, str) else body, ctype=ctype)

    def test_browser_user_agent_and_accept_headers(self):
        seen = []
        def fake(req, timeout=None):
            seen.append(req)
            return self._resp(self.GOOD)
        self._save_urlopen(fake)
        text, status = RL.bounded_fetch("https://example.org/page")
        self.assertEqual(len(seen), 1)
        req = seen[0]
        ua = req.get_header("User-agent") or req.headers.get("User-Agent", "")
        self.assertIn("Mozilla/5.0", ua)
        self.assertIn("Chrome/", ua)
        accept = req.get_header("Accept") or req.headers.get("Accept", "")
        self.assertIn("text/html", accept)
        self.assertIn("200", status)
        h = RL._fetch_headers()
        self.assertIn("Mozilla/5.0", h["User-Agent"])
        self.assertIn("text/html", h["Accept"])

    def test_block_retry_then_wayback_fallback_marked(self):
        calls = {"live": 0, "api": 0, "snap": 0}
        def fake(req, timeout=None):
            u = req.full_url
            if "archive.org/wayback/available" in u:
                calls["api"] += 1
                return self._resp(json.dumps({"archived_snapshots": {"closest": {
                    "url": "https://web.archive.org/web/20240101000000/https://example.org/page",
                    "timestamp": "20240101000000"}}}), ctype="application/json")
            if "web.archive.org" in u:
                calls["snap"] += 1
                return self._resp(self.GOOD)
            calls["live"] += 1
            return self._resp(self.BLOCK)
        self._save_urlopen(fake)
        text, status = RL.bounded_fetch("https://example.org/page")
        self.assertEqual(calls, {"live": 2, "api": 1, "snap": 1})  # 1 retry
        self.assertTrue(status.startswith("wayback:20240101000000:"), status)
        self.assertIn("Transgender visitor", text)
        # Through review_link the archived origin reaches page_source.
        def fake_fetch(u):
            return "archived trans visitor guidance " * 20, "wayback:20240101000000:fetched:http200"
        orig = RL.bounded_fetch
        RL.bounded_fetch = fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link("https://example.org/page",
                               caller=TestCacheHardening._keep_stub,
                               fetched_dir=Path(td), fetch=True)
        self.assertTrue(v["page_source"].startswith("wayback:20240101000000:"))
        self.assertTrue(v["keep"])

    def test_all_routes_fail_is_unverifiable_not_drop(self):
        calls = {"live": 0, "api": 0}
        def fake(req, timeout=None):
            u = req.full_url
            if "archive.org/wayback/available" in u:
                calls["api"] += 1
                return self._resp('{"archived_snapshots": {}}', ctype="application/json")
            calls["live"] += 1
            raise RL.urllib.error.HTTPError(u, 403, "Forbidden", None, None)
        self._save_urlopen(fake)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link("https://example.org/blocked",
                               caller=TestCacheHardening._boom_caller,
                               fetched_dir=Path(td), fetch=True)
        self.assertEqual(calls, {"live": 2, "api": 1})
        self.assertTrue(RL.is_unverifiable_verdict(v))
        self.assertIsNone(v["keep"])  # never a drop
        self.assertNotEqual(v["keep"], False)

    def test_scanned_pdf_no_text_is_unverifiable(self):
        calls = {"live": 0, "api": 0}
        body = b"%PDF-1.7 scanned image bytes with no text layer at all"
        def fake(req, timeout=None):
            u = req.full_url
            if "archive.org/wayback/available" in u:
                calls["api"] += 1
                return self._resp('{"archived_snapshots": {}}', ctype="application/json")
            calls["live"] += 1
            return self._resp(body, ctype="application/pdf")
        self._save_urlopen(fake)
        orig_x, RL.extract_pdf_text = RL.extract_pdf_text, lambda raw: None
        self.addCleanup(setattr, RL, "extract_pdf_text", orig_x)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link("https://example.org/scanned.pdf",
                               caller=TestCacheHardening._boom_caller,
                               fetched_dir=Path(td), fetch=True)
        self.assertEqual(calls["live"], 2)  # retried once, then Wayback tried
        self.assertTrue(RL.is_unverifiable_verdict(v))  # never OCR'd/dropped

    def test_only_unverifiable_selects_exactly_keep_null(self):
        urls = {"keep": "https://example.org/keepme",
                "context": "https://example.org/contextme",
                "unverifiable": "https://example.org/unknown"}
        rows = [{"kind": "country", "id": "AAA", "name": "A", "url": u,
                 "title": None, "summary": "stored summary wording here"}
                for u in urls.values()]
        calls = []
        def stub(system, user, model):
            calls.append(user.splitlines()[0].removeprefix("URL: "))
            return {"keep": True, "on_topic": True, "context_only": False,
                    "rewritten_summary": "Faithful summary.",
                    "note": "stub"}, 0.001
        with tempfile.TemporaryDirectory() as td:
            d, fd = Path(td), Path(td) / "fetched"
            fd.mkdir()
            seed = {
                urls["keep"]: {"url": urls["keep"], "keep": True,
                               "on_topic": True, "context_only": False,
                               "rewritten_summary": "s", "note": "n"},
                urls["context"]: {"url": urls["context"], "keep": False,
                                  "on_topic": True, "context_only": True,
                                  "rewritten_summary": None, "note": "n"},
                urls["unverifiable"]: {"url": urls["unverifiable"],
                                       "keep": None, "on_topic": None,
                                       "context_only": False,
                                       "rewritten_summary": None,
                                       "note": "needs re-fetch"},
            }
            before = {}
            for u, doc in seed.items():
                p = d / f"{RL.cache_key(u)}.json"
                p.write_text(json.dumps(doc), encoding="utf-8")
                before[u] = p.read_text(encoding="utf-8")
            # Usable cache ONLY for the unverifiable URL (the only one
            # that may be re-reviewed; fetch=False keeps tests offline).
            h = RL.cache_key(urls["unverifiable"])
            (fd / f"{h}.txt").write_text("usable trans page text " * 20)
            (fd / f"{h}.meta").write_text(json.dumps({"url": urls["unverifiable"]}))
            dry = RFL.run(rows, review_dir=d, caller=stub, fetch=False,
                          fetched_dir=fd, dry_run=True, only_unverifiable=True)
            self.assertEqual(dry["would_review"], [urls["unverifiable"]])
            self.assertEqual(calls, [])
            s = RFL.run(rows, review_dir=d, caller=stub, fetch=False,
                        fetched_dir=fd, only_unverifiable=True)
            self.assertEqual(calls, [urls["unverifiable"]])  # exactly one
            self.assertEqual(s["selected_unverifiable"], 1)
            self.assertEqual(s["reviewed_now"], 1)
            self.assertEqual(s["skipped_existing"], 2)
            # Resolved verdicts untouched; summary re-tallies everything.
            for u in (urls["keep"], urls["context"]):
                self.assertEqual((d / f"{RL.cache_key(u)}.json")
                                 .read_text(encoding="utf-8"), before[u])
            self.assertEqual((s["keep"], s["context_only"], s["unverifiable"], s["drop"]),
                             (2, 1, 0, 0))
            summary = json.loads((d / "_summary.json").read_text(encoding="utf-8"))
            self.assertEqual(summary["keep"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
