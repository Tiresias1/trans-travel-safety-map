#!/usr/bin/env python3
"""Offline regression tests for the CASCADE-6 evidence-quality fixes.

Covers (mocked transport / stub callers only -- no network, no paid calls,
no real-data mutation):
  * raised HTML (120000) / PDF (150000) prompt caps;
  * boilerplate stripping (nav/script/style/header/footer) + main-article
    extraction;
  * NEGATIVE-VERDICT SAFETY: truncated extract + model on_topic=false ->
    unverifiable (text_truncated=true), never off-topic; full text +
    negative -> off-topic stands; positive from partial text is fine;
  * WRAPPER/BINARY-ONLY: Wayback wrapper around a PDF / binary-pdf with
    no extractable text -> unverifiable, never keep=true; genuine
    pdf-text -> model classification may keep;
  * apply_link_review propagation: rewritten_summary -> retained
    sources[].summary + parallel blind re-derived via neutralization
    (mocked + real harness), non-parallel blind left for regen, visible
    prose untouched, corrections_applied flag in scope output;
  * restore-from-baseline re-inserts a pruned source + re-derives blind;
  * identity-leak / banned-vocab detection UNCHANGED (harness.find_identity_leaks
    + neutralize still flag/remove identity terms).

Run: python3 tools/test_evidence_quality.py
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
sys.path.insert(0, str(ROOT / "research" / "experiments"
                       / "country-calibration-audit" / "five-way"))
os.environ.setdefault("OPENROUTER_KEY", "dummy-test-key")

import apply_link_review as ALR  # noqa: E402
import harness as H  # noqa: E402
import review_link as RL  # noqa: E402


def _neg_stub(system, user, model):
    return {"keep": False, "on_topic": False, "context_only": False,
            "rewritten_summary": None, "note": "nothing on-topic here"}, 0.001


def _keep_stub(system, user, model):
    return {"keep": True, "on_topic": True, "context_only": False,
            "rewritten_summary": "Faithful corrected summary.",
            "note": "stub evidence"}, 0.001


def _boom(system, user, model):
    raise AssertionError("model must not be called for unverifiable")


def _seed_cache(d, url, content):
    d = Path(d)
    h = RL.cache_key(url)
    data = content if isinstance(content, bytes) else content.encode()
    (d / f"{h}.txt").write_bytes(data)
    (d / f"{h}.meta").write_text(json.dumps({"url": url}))
    return d


class TestCaps(unittest.TestCase):
    def test_html_and_pdf_caps_raised(self):
        self.assertEqual(RL.MAX_PAGE_CHARS, 120_000)
        self.assertEqual(RL.MAX_PDF_PAGE_CHARS, 150_000)
        self.assertEqual(RL.MAX_EXTRACTED_TEXT_CHARS, RL.MAX_PDF_PAGE_CHARS)
        # PDF cap applies to pdf-text; HTML cap to plain pages.
        self.assertEqual(RL.page_cap_for("https://x.org/a.pdf",
                                         "cache:x.txt:pdf-text"), 150_000)
        self.assertEqual(RL.page_cap_for("https://x.org/a.html",
                                         "cache:x.txt"), 120_000)


class TestBoilerplate(unittest.TestCase):
    def test_nav_header_footer_script_stripped_main_kept(self):
        article = "Transgender visitors face document checks. " * 10
        html = ("<html><head><title>T</title><script>evil()</script>"
                "<style>.x{}</style></head><body>"
                "<header>HEADERCHROME " + "nav " * 40 + "</header>"
                "<nav>NAVCHROME " + "menu " * 40 + "</nav>"
                f"<article>{article}</article>"
                "<footer>FOOTERCHROME " + "links " * 40 + "</footer>"
                "</body></html>")
        text = RL.extract_main_article_text(html)
        self.assertIn("Transgender visitors face document checks.", text)
        self.assertNotIn("HEADERCHROME", text)
        self.assertNotIn("NAVCHROME", text)
        self.assertNotIn("FOOTERCHROME", text)
        self.assertNotIn("evil", text)
        # Fallback: no article/main -> boilerplate-stripped whole page.
        plain = ("<html><body><nav>NAVCHROME</nav><p>"
                 + "real body text about trans safety " * 10
                 + "</p></body></html>")
        out = RL.extract_main_article_text(plain)
        self.assertNotIn("NAVCHROME", out)
        self.assertIn("real body text", out)


class TestTruncatedNegativeSafety(unittest.TestCase):
    def test_truncated_html_negative_becomes_unverifiable(self):
        url = "https://example.org/long-article"
        big = ("<html><body><p>" + "general tourism text follows later. "
               * ((RL.MAX_PAGE_CHARS // 30) + 200) + "</p></body></html>")
        with tempfile.TemporaryDirectory() as td:
            d = _seed_cache(td, url, big)
            v = RL.review_link(url, caller=_neg_stub, fetched_dir=d,
                               fetch=False)
        self.assertTrue(RL.is_unverifiable_verdict(v), v)
        self.assertIsNone(v["keep"])
        self.assertIsNone(v["on_topic"])
        self.assertIs(v["text_truncated"], True)
        self.assertIn("truncated extract; off-topic not established "
                      "from partial text", v["note"])

    def test_full_html_negative_stays_off_topic(self):
        url = "https://example.org/short-off-topic"
        small = ("<html><body><p>General tourism guide with nothing "
                 "about gender identity or sexuality law at all. "
                 + "Filler sentence about hotels. " * 10 + "</p></body></html>")
        with tempfile.TemporaryDirectory() as td:
            d = _seed_cache(td, url, small)
            v = RL.review_link(url, caller=_neg_stub, fetched_dir=d,
                               fetch=False)
        self.assertIs(v["keep"], False)
        self.assertIs(v["on_topic"], False)
        self.assertIs(v["text_truncated"], False)

    def test_truncated_positive_is_fine(self):
        url = "https://example.org/long-on-topic"
        big = ("<html><body><p>Gendermarkers and trans visitor safety "
               "are discussed. " + "more substantive detail here. "
               * ((RL.MAX_PAGE_CHARS // 25) + 200) + "</p></body></html>")
        with tempfile.TemporaryDirectory() as td:
            d = _seed_cache(td, url, big)
            v = RL.review_link(url, caller=_keep_stub, fetched_dir=d,
                               fetch=False)
        self.assertTrue(v["keep"], v)
        self.assertTrue(v["on_topic"])
        self.assertIs(v["text_truncated"], True)
        self.assertIn("text_truncated=true", v["note"])

    def test_truncated_pdf_negative_becomes_unverifiable(self):
        url = "https://example.org/long-report.pdf"
        chunks = []

        def fake_fetch(u):
            chunks.append(u)
            return ("general administrative introduction. "
                    * ((RL.MAX_PDF_PAGE_CHARS // 33) + 200),
                    "fetched:http200:pdf-text")
        orig = RL.bounded_fetch
        RL.bounded_fetch = fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=_neg_stub, fetched_dir=Path(td),
                               fetch=True)
        self.assertTrue(RL.is_unverifiable_verdict(v), v)
        self.assertIs(v["text_truncated"], True)


class TestWrapperBinarySafety(unittest.TestCase):
    WRAPPER_PAGE = (
        "<html><head><title>Wayback Machine</title></head><body>"
        "This page has been saved on web.archive.org. "
        "The archived PDF document is available below. "
        + "wrapper banner text only. " * 12 + "</body></html>")

    def test_wayback_pdf_wrapper_url_is_unverifiable_no_model(self):
        url = ("https://web.archive.org/web/20121128033018/"
               "http://www.example.org/constitution.pdf")
        with tempfile.TemporaryDirectory() as td:
            d = _seed_cache(td, url, self.WRAPPER_PAGE)
            v = RL.review_link(url, caller=_boom, fetched_dir=d, fetch=False)
        self.assertTrue(RL.is_unverifiable_verdict(v), v)
        self.assertNotEqual(v["keep"], True)

    def test_binary_pdf_source_is_wrapper_unverifiable_no_model(self):
        url = "https://example.org/scanned-report.pdf"
        def fake_fetch(u):
            return ("%PDF-1.7 scanned image bytes no text",
                    "fetched:http200:binary-pdf")
        orig = RL.bounded_fetch
        RL.bounded_fetch = fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=_boom, fetched_dir=Path(td),
                               fetch=True)
        self.assertTrue(RL.is_unverifiable_verdict(v), v)
        self.assertNotEqual(v["keep"], True)

    def test_is_pdf_wrapper_source_classification(self):
        self.assertTrue(RL.is_pdf_wrapper_source(
            "https://web.archive.org/web/2024/http://x.org/d.pdf",
            "wayback:2024:fetched:http200", "banner"))
        self.assertTrue(RL.is_pdf_wrapper_source(
            "https://x.org/d.pdf", "fetched:http200:binary-pdf", "%PDF"))
        self.assertFalse(RL.is_pdf_wrapper_source(
            "https://x.org/d.pdf", "fetched:http200:pdf-text",
            "genuine extracted text"))
        self.assertFalse(RL.is_pdf_wrapper_source(
            "https://x.org/article.html", "cache:x.txt",
            "genuine html article text"))

    def test_genuine_pdf_text_may_keep(self):
        url = "https://example.org/real-report.pdf"
        def fake_fetch(u):
            return ("Extracted report on criminalisation of LGBT people "
                    "and trans-specific offences. " * 20,
                    "fetched:http200:pdf-text")
        orig = RL.bounded_fetch
        RL.bounded_fetch = fake_fetch
        self.addCleanup(setattr, RL, "bounded_fetch", orig)
        with tempfile.TemporaryDirectory() as td:
            v = RL.review_link(url, caller=_keep_stub, fetched_dir=Path(td),
                               fetch=True)
        self.assertTrue(v["keep"], v)
        self.assertTrue(v["on_topic"])
        self.assertIn("pdf-text", str(v["page_source"]))

    def test_wayback_raw_variant_fetches_actual_pdf(self):
        # URL is itself a Wayback snapshot of a PDF: the fetch route
        # must try the raw id_ variant (archived bytes) and extract.
        snap = ("https://web.archive.org/web/20240101000000/"
                "http://example.org/law.pdf")
        raw_variant = RL.wayback_raw_snapshot_url(snap)
        self.assertEqual(
            raw_variant,
            "https://web.archive.org/web/20240101000000id_/"
            "http://example.org/law.pdf")
        seen = []

        class _Resp(TestPdfLike := object):
            pass

        # Drive _bounded_fetch_wayback with mocked urlopen like the
        # resilience tests do.
        def fake_urlopen(req, timeout=None):
            u = req.full_url
            seen.append(u)
            if "archive.org/wayback/available" in u:
                body = json.dumps({"archived_snapshots": {"closest": {
                    "url": snap, "timestamp": "20240101000000"}}}).encode()
                ctype = "application/json"
            elif "id_" in u:
                body = b"%PDF-1.7 real archived pdf bytes"
                ctype = "application/pdf"
            else:
                body = self.WRAPPER_PAGE.encode()
                ctype = "text/html"
            return _FakeResp(body, ctype)
        orig_open = RL.urllib.request.urlopen
        RL.urllib.request.urlopen = fake_urlopen
        self.addCleanup(setattr, RL.urllib.request, "urlopen", orig_open)
        orig_x = RL.extract_pdf_text
        RL.extract_pdf_text = lambda raw: "actual pdf text extracted " * 20
        self.addCleanup(setattr, RL, "extract_pdf_text", orig_x)
        text, status = RL._bounded_fetch_wayback(
            "http://example.org/law.pdf")
        self.assertIn("pdf-text", status)
        self.assertIn("actual pdf text", text)


class _FakeResp:
    def __init__(self, body, ctype="text/html", status=200):
        self._body = body
        self.status = status
        self._pos = 0
        outer = self

        class _H:
            def __init__(self, c):
                self._c = c

            def get_content_type(self):
                return self._c

            def get(self, k, d=None):
                return self._c if k.lower() == "content-type" else d
        self.headers = _H(ctype)

    def read(self, n=-1):
        if n < 0:
            n = len(self._body) - self._pos
        chunk = self._body[self._pos:self._pos + n]
        self._pos += len(chunk)
        return chunk

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


# --- apply_link_review propagation / restore ----------------------------

KEEP = "https://example.org/trans-stadium-incident"
OTHER = "https://example.org/other-source"
CORRECTED = ("Statistics Canada reported 139 gender-identity hate crimes "
             "in Testland in 2024, correcting the stored rate.")


def _rec(sources=None, blind=None, name="Testland"):
    rec = {"name": name, "iso3": "XXX",
           "summary": "<p>Visible prose mentioning Testland stays.</p>",
           "displaySummary": "<p>Display prose.</p>",
           "blindSummary": "<p>Blind prose.</p>",
           "sources": sources if sources is not None else [
               {"url": KEEP, "title": "Stadium",
                "summary": "Stadium incident, rate 12.1 per 100,000."},
               {"url": OTHER, "summary": "Unreviewed other source."}],
           "needsIntake": False}
    if blind is not None:
        rec["blindSourceSummaries"] = blind
    return rec


def _verdicts():
    return {KEEP: {"url": KEEP, "keep": True, "on_topic": True,
                   "context_only": False, "text_truncated": False,
                   "rewritten_summary": CORRECTED, "note": "corrected"}}


class TestPropagation(unittest.TestCase):
    def test_propagates_to_summary_and_rederives_blind_mocked(self):
        seen = {}

        def fake_neutralize(text, name, iso, parent, *a, **k):
            seen["text"] = text
            return "NEUTRALIZED:" + text.replace(name, "this division")

        rec = _rec(blind=["old-blind-keep", "old-blind-other"])
        ALR.apply_record(rec, _verdicts(), neutralize=fake_neutralize)
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)
        self.assertEqual(seen["text"], CORRECTED)
        self.assertEqual(rec["blindSourceSummaries"][0],
                         "NEUTRALIZED:" + CORRECTED.replace(
                             "Testland", "this division"))
        self.assertEqual(rec["blindSourceSummaries"][1], "old-blind-other")
        # corrected summary contains no raw identity copy in blind
        self.assertNotEqual(rec["blindSourceSummaries"][0], CORRECTED)

    def test_propagates_blind_with_real_neutralizer(self):
        rec = _rec(blind=["old-blind-keep", "old-blind-other"])
        ALR.apply_record(rec, _verdicts())  # real harness.neutralize
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)
        derived = rec["blindSourceSummaries"][0]
        self.assertNotIn("Testland", derived)
        self.assertIn("139", derived)
        self.assertEqual(rec["blindSourceSummaries"][1], "old-blind-other")

    def test_nonparallel_blind_left_for_regen(self):
        rec = _rec(blind=["only-one-entry"])
        ALR.apply_record(rec, _verdicts(),
                         neutralize=lambda t, n, i, p, *a, **k: "X:" + t)
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)
        self.assertEqual(rec["blindSourceSummaries"], ["only-one-entry"])

    def test_no_blind_left_absent(self):
        rec = _rec()  # no blindSourceSummaries key
        ALR.apply_record(rec, _verdicts(),
                         neutralize=lambda t, n, i, p, *a, **k: "X:" + t)
        self.assertNotIn("blindSourceSummaries", rec)
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)

    def test_visible_prose_never_touched(self):
        rec = _rec(blind=["b1", "b2"])
        before = {k: copy.deepcopy(rec[k]) for k in
                  ("summary", "displaySummary", "blindSummary")}
        ALR.apply_record(rec, _verdicts())
        for k, v in before.items():
            self.assertEqual(rec[k], v, k)

    def test_scope_flags_corrections(self):
        rec = _rec(blind=["b1", "b2"])
        e = ALR.record_entry("XXX", "country", rec, _verdicts())
        self.assertTrue(e["corrections_applied"])
        self.assertEqual(e["corrections_applied_urls"], [KEEP])
        scope = ALR.build_scope({"XXX": rec}, {}, _verdicts())
        self.assertEqual(scope["totals"]["records_with_corrections"], 1)
        self.assertEqual(scope["totals"]["sources_corrected"], 1)
        # scope build must not mutate
        self.assertEqual(rec["sources"][0]["summary"],
                         "Stadium incident, rate 12.1 per 100,000.")

    def test_identical_rewrite_is_not_a_correction(self):
        v = _verdicts()
        v[KEEP]["rewritten_summary"] = rec_summary = (
            "Stadium incident, rate 12.1 per 100,000.")
        rec = _rec(blind=["b1", "b2"])
        e = ALR.record_entry("XXX", "country", rec, v)
        self.assertFalse(e["corrections_applied"])

    def test_context_only_retained_also_propagates(self):
        v = {KEEP: {"url": KEEP, "keep": False, "on_topic": True,
                    "context_only": True, "text_truncated": False,
                    "rewritten_summary": CORRECTED, "note": "ctx"}}
        rec = _rec(blind=["b1", "b2"])
        ALR.apply_record(rec, v, neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)
        self.assertEqual(rec["blindSourceSummaries"][0], "N:" + CORRECTED)


class TestRestore(unittest.TestCase):
    PRUNED = "https://example.org/pruned-trans-law"
    BASELINE_SRC = {"url": PRUNED, "title": "Trans Law",
                    "summary": "Baseline summary of Testland trans law."}

    def _baseline(self):
        countries = {"XXX": {"name": "Testland", "iso3": "XXX",
                             "sources": [copy.deepcopy(self.BASELINE_SRC)]}}
        return countries, {}

    def test_restore_reinserts_and_rederives_blind(self):
        bc, ba = self._baseline()
        rec = _rec(sources=[{"url": OTHER, "summary": "o"}],
                   blind=["blind-other"])
        v = {self.PRUNED: {"url": self.PRUNED, "keep": True,
                           "on_topic": True, "context_only": False,
                           "rewritten_summary": None, "note": "reversed",
                           "text_truncated": False}}
        restored = ALR.restore_record(rec, v, bc, ba,
                                      neutralize=lambda t, n, i, p, *a, **k:
                                      "N:" + t.replace(n, "this division"))
        self.assertEqual(restored, [self.PRUNED])
        self.assertEqual([s["url"] for s in rec["sources"]],
                         [OTHER, self.PRUNED])
        self.assertEqual(rec["sources"][1]["summary"],
                         self.BASELINE_SRC["summary"])
        self.assertEqual(rec["blindSourceSummaries"],
                         ["blind-other",
                          "N:" + self.BASELINE_SRC["summary"].replace(
                              "Testland", "this division")])

    def test_restore_applies_verdict_correction(self):
        bc, ba = self._baseline()
        rec = _rec(sources=[{"url": OTHER, "summary": "o"}],
                   blind=["blind-other"])
        v = {self.PRUNED: {"url": self.PRUNED, "keep": True,
                           "on_topic": True, "context_only": False,
                           "rewritten_summary":
                               "Corrected Testland trans law summary 2025.",
                           "note": "reversed+corrected",
                           "text_truncated": False}}
        ALR.restore_record(rec, v, bc, ba,
                           neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
        self.assertEqual(rec["sources"][1]["summary"],
                         "Corrected Testland trans law summary 2025.")

    def test_restore_noop_when_present_or_not_on_topic(self):
        bc, ba = self._baseline()
        rec = _rec(sources=[{"url": self.PRUNED, "summary": "already"}],
                   blind=["b"])
        v = {self.PRUNED: {"url": self.PRUNED, "keep": True,
                           "on_topic": True, "context_only": False,
                           "rewritten_summary": None, "note": "x",
                           "text_truncated": False}}
        self.assertEqual(ALR.restore_record(rec, v, bc, ba), [])
        self.assertEqual(len(rec["sources"]), 1)
        rec2 = _rec(sources=[{"url": OTHER, "summary": "o"}], blind=["b"])
        v2 = {self.PRUNED: {"url": self.PRUNED, "keep": False,
                            "on_topic": False, "context_only": False,
                            "rewritten_summary": None, "note": "still off"}}
        self.assertEqual(ALR.restore_record(rec2, v2, bc, ba), [])

    def test_restore_nonparallel_blind_left_for_regen(self):
        bc, ba = self._baseline()
        # 2 blind entries for 1 source: non-parallel, left for regen.
        rec = _rec(sources=[{"url": OTHER, "summary": "o"}],
                   blind=["only-one", "stale-second"])
        v = {self.PRUNED: {"url": self.PRUNED, "keep": True,
                           "on_topic": True, "context_only": False,
                           "rewritten_summary": None, "note": "reversed",
                           "text_truncated": False}}
        ALR.restore_record(rec, v, bc, ba,
                           neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
        self.assertEqual(len(rec["sources"]), 2)
        self.assertEqual(rec["blindSourceSummaries"],
                         ["only-one", "stale-second"])

    def test_load_baseline_via_mocked_git_runner(self):
        def runner(argv):
            self.assertEqual(argv[:2], ["git", "show"])
            if argv[2].endswith("countries.json"):
                return json.dumps({"XXX": {"sources": [self.BASELINE_SRC]}})
            return json.dumps({})
        c, a = ALR.load_baseline("2a4bb607", runner=runner)
        self.assertEqual(c["XXX"]["sources"][0]["url"], self.PRUNED)
        self.assertEqual(a, {})


class TestFullTextGateAndOnlyUrls(unittest.TestCase):
    """Propagation safety rule: corrections/restores ONLY from
    full-text-verified verdicts (text_truncated present and False);
    legacy/truncated verdicts never propagate. --only-urls scopes
    prune/propagate/restore to matching URLs only."""

    def _v(self, **kw):
        base = {"url": KEEP, "keep": True, "on_topic": True,
                "context_only": False, "rewritten_summary": CORRECTED,
                "note": "gate"}
        base.update(kw)
        return {KEEP: base}

    def test_is_full_text_verified_helper(self):
        self.assertFalse(ALR.is_full_text_verified({}))
        self.assertFalse(ALR.is_full_text_verified(
            {"text_truncated": True}))
        self.assertTrue(ALR.is_full_text_verified(
            {"text_truncated": False}))
        self.assertFalse(ALR.is_full_text_verified(None))

    def test_legacy_verdict_does_not_propagate(self):
        rec = _rec(blind=["b1", "b2"])  # no text_truncated field
        v = self._v()
        self.assertEqual(ALR.pending_corrections(rec, v), [])
        ALR.apply_record(rec, v)
        self.assertEqual(rec["sources"][0]["summary"],
                         "Stadium incident, rate 12.1 per 100,000.")
        self.assertEqual(rec["blindSourceSummaries"], ["b1", "b2"])
        e = ALR.record_entry("XXX", "country", _rec(blind=["b1", "b2"]), v)
        self.assertFalse(e["corrections_applied"])

    def test_truncated_verdict_does_not_propagate(self):
        rec = _rec(blind=["b1", "b2"])
        v = self._v(text_truncated=True)
        self.assertEqual(ALR.pending_corrections(rec, v), [])
        ALR.apply_record(rec, v)
        self.assertEqual(rec["sources"][0]["summary"],
                         "Stadium incident, rate 12.1 per 100,000.")
        self.assertEqual(rec["blindSourceSummaries"], ["b1", "b2"])

    def test_full_text_material_difference_propagates(self):
        rec = _rec(blind=["b1", "b2"])
        v = self._v(text_truncated=False)
        self.assertEqual(len(ALR.pending_corrections(rec, v)), 1)
        ALR.apply_record(rec, v,
                         neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)

    def test_legacy_off_topic_still_prunes(self):
        # Gate does NOT change pruning: legacy off-topic still prunes.
        v = {KEEP: {"url": KEEP, "keep": False, "on_topic": False,
                    "context_only": False, "note": "legacy drop"}}
        rec = _rec(blind=["b1", "b2"])
        ALR.apply_record(rec, v)
        self.assertEqual([s["url"] for s in rec["sources"]], [OTHER])
        self.assertTrue(rec["needsIntake"])

    def test_restore_only_from_full_text_verified(self):
        base_c = {"XXX": {"name": "Testland", "iso3": "XXX", "sources": [
            {"url": KEEP, "title": "T",
             "summary": "Baseline stored summary here."}]}}
        for kw, expect in (({}, 0), ({"text_truncated": True}, 0),
                           ({"text_truncated": False}, 1)):
            rec = _rec(sources=[{"url": OTHER, "summary": "o"}],
                       blind=["blind-other"])
            v = {KEEP: {"url": KEEP, "keep": True, "on_topic": True,
                        "context_only": False,
                        "rewritten_summary": None, "note": "reversal",
                        **kw}}
            got = ALR.restore_record(
                rec, v, base_c, {},
                neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
            self.assertEqual(len(got), expect, kw)
            self.assertEqual(len(rec["sources"]), 1 + expect, kw)

    def test_only_urls_scopes_propagation_and_pruning(self):
        out_url = "https://example.org/out-of-scope-drop"
        vmap = {
            KEEP: {"url": KEEP, "keep": True, "on_topic": True,
                   "context_only": False, "text_truncated": False,
                   "rewritten_summary": CORRECTED, "note": "in"},
            out_url: {"url": out_url, "keep": False, "on_topic": False,
                      "context_only": False, "note": "out-of-scope"},
        }
        rec = _rec(sources=[
            {"url": KEEP, "summary": "Stadium incident, rate 12.1."},
            {"url": out_url, "summary": "Out of scope source."},
            {"url": OTHER, "summary": "Unreviewed other source."}],
            blind=["b1", "b2", "b3"])
        only = ALR.load_only_urls.__wrapped__ if hasattr(
            ALR.load_only_urls, "__wrapped__") else {KEEP}
        e = ALR.record_entry("XXX", "country", rec, vmap,
                             only_urls={KEEP})
        self.assertEqual(e["pruned_urls"], [])
        self.assertEqual(e["corrections_applied_urls"], [KEEP])
        ALR.apply_record(rec, vmap, only_urls={KEEP},
                         neutralize=lambda t, n, i, p, *a, **k: "N:" + t)
        urls = [s["url"] for s in rec["sources"]]
        self.assertIn(out_url, urls)  # out-of-scope NOT pruned
        self.assertEqual(rec["sources"][0]["summary"], CORRECTED)
        # record carrying only out-of-scope URLs: untouched no-op
        rec2 = _rec(sources=[{"url": out_url, "summary": "keep me"}],
                    blind=["bx"])
        before = copy.deepcopy(rec2)
        self.assertFalse(ALR.apply_record(rec2, vmap,
                                          only_urls={KEEP}))
        self.assertEqual(rec2, before)

    def test_only_urls_normalized_and_prefix_matching(self):
        self.assertTrue(ALR._url_in_scope(KEEP + "#gsc.tab=0", {KEEP}))
        self.assertTrue(ALR._url_in_scope(KEEP, {KEEP + "#frag"}))
        self.assertTrue(ALR._url_in_scope(KEEP + "/deeper", {KEEP}))
        self.assertFalse(ALR._url_in_scope(OTHER, {KEEP}))
        self.assertTrue(ALR._url_in_scope(OTHER, None))

    def test_only_urls_cli_scopes_apply(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            countries = {"XXX": _rec(blind=["b1", "b2"])}
            cp, ap = d / "countries.json", d / "admin1.json"
            cp.write_text(json.dumps(countries))
            ap.write_text(json.dumps({}))
            rd = d / "link_review"
            rd.mkdir()
            (rd / "v.json").write_text(json.dumps(
                self._v(text_truncated=False)[KEEP]))
            onlyf = d / "only.txt"
            onlyf.write_text(OTHER + "\n# comment\n\n")
            rc = ALR.main(["--apply", "--only-urls", str(onlyf),
                           "--review-dir", str(rd),
                           "--countries", str(cp), "--admin1", str(ap),
                           "--scope-out", str(d / "scope.json")])
            self.assertEqual(rc, 0)
            out = json.loads(cp.read_text())
            # KEEP out of scope: summary untouched, no correction.
            self.assertEqual(out["XXX"]["sources"][0]["summary"],
                             "Stadium incident, rate 12.1 per 100,000.")
            scope = json.loads((d / "scope.json").read_text())
            self.assertEqual(scope["totals"]["sources_corrected"], 0)
            self.assertEqual(scope["only_urls"], [OTHER])


class TestIdentityLeakUnchanged(unittest.TestCase):
    def test_neutralize_and_leak_gate_still_work(self):
        out = H.neutralize(
            "The Scottish Parliament and Police Scotland in Scotland "
            "(United Kingdom, GBR) ruled.",
            "Scotland", "GBR", "United Kingdom")
        self.assertNotIn("Scotland", out)
        self.assertNotIn("Scottish", out)
        self.assertNotIn("GBR", out)
        leaks = H.find_identity_leaks(
            "Scotland ruled in the United Kingdom.", "Scotland",
            "United Kingdom", "GBR")
        self.assertTrue(leaks)
        self.assertEqual(H.find_identity_leaks(
            "this division ruled in this country.", "Scotland",
            "United Kingdom", "GBR"), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
