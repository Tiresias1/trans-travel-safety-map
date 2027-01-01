#!/usr/bin/env python3
"""rater_v3 diagnostics: call-log statistics, model disagreement, leakage audit."""
from __future__ import annotations

import json
import re
import statistics
from decimal import Decimal
from pathlib import Path

import rater_v3_prompts as P
import rater_v3_runner as RR

H, R = P.H, P.R

OUTLIER_SPREAD = 0.15  # max-min between per-model estimates that gets flagged


def _mean(values):
    return round(statistics.fmean(values), 4) if values else None


def _spread_stats(groups) -> dict:
    """Pairwise absolute differences inside each group of repeated ratings."""
    diffs = [abs(a - b) for values in groups
             for i, a in enumerate(values) for b in values[i + 1:]]
    return {"mean_abs_diff": _mean(diffs),
            "max_abs_diff": round(max(diffs), 4) if diffs else None}


def log_statistics(path: Path) -> dict:
    """Per-model attempt, failure, token, latency, cost and agreement figures."""
    ends = [r for r in RR.read_log(path) if r["event"] == "end"]
    stats, singles = {}, {}
    for model in sorted({r["model"] for r in ends}):
        rows = [r for r in ends if r["model"] == model]
        ok = [r for r in rows if r["status"] == "ok"]
        calls = {r["call_id"] for r in rows}
        latencies = [r["latency_s"] for r in ok]
        single, pair = singles.setdefault(model, {}), {}
        for r in ok:
            parts = r["call_id"].split("|")
            if parts[0] == "single":
                single.setdefault(parts[2], []).append(r["parsed"]["rating"])
            else:
                slot = "rating_a" if int(parts[4][1:]) % 2 else "rating_b"
                pair.setdefault((parts[2], parts[3]), []).append(r["parsed"][slot])
        stats[model] = {
            "attempts": len(rows), "ok": len(ok), "calls": len(calls),
            "retries": len(rows) - len(calls),
            "never_succeeded": len(calls - {r["call_id"] for r in ok}),
            **{f"{status}s": sum(r["status"] == status for r in rows)
               for status in ("format_error", "transport_error")},
            "interrupted": sum(r["status"] == "interrupted" for r in rows),
            "latency_s_mean": _mean(latencies),
            "latency_s_median": statistics.median(latencies) if ok else None,
            "input_tokens_mean": _mean([r["input_tokens"] for r in ok
                                        if r.get("input_tokens") is not None]),
            "output_tokens_mean": _mean([r["output_tokens"] for r in ok
                                         if r.get("output_tokens") is not None]),
            "charged_usd": str(sum((Decimal(r["charged_usd"]) for r in rows),
                                   Decimal(0))),
            "providers": {p: sum(r.get("provider") == p for r in rows)
                          for p in sorted({r.get("provider") or "" for r in rows})},
            "stage1_replicates": _spread_stats(single.values()),
            "pair_ab_orders": _spread_stats(pair.values()),
        }
    between = {}
    for i, first in enumerate(sorted(singles)):
        for second in sorted(singles)[i + 1:]:
            diffs = [statistics.fmean(singles[first][k])
                     - statistics.fmean(singles[second][k])
                     for k in sorted(set(singles[first]) & set(singles[second]))]
            if diffs:
                between[f"{first}-{second}"] = {
                    "regions": len(diffs), "mean_diff": _mean(diffs),
                    "mean_abs_diff": _mean([abs(d) for d in diffs]),
                    "max_abs_diff": round(max(map(abs, diffs)), 4)}
    return {"by_model": stats, "between_models_stage1": between}


def disagreement(scores: dict) -> dict:
    """Between-model spread of the final per-model estimates."""
    spreads = {}
    for section, regions in scores.items():
        for key, entry in regions.items():
            values = entry["by_model"].values()
            if len(values) > 1:
                spreads[f"{section}:{key}"] = (round(max(values) - min(values), 4),
                                               entry["by_model"])
    ordered = sorted(spreads.items(), key=lambda kv: (-kv[1][0], kv[0]))
    return {
        "regions_with_two_or_more_models": len(spreads),
        "mean_spread": _mean([s for s, _ in spreads.values()]),
        "outliers": {k: {"spread": s, "by_model": m}
                     for k, (s, m) in ordered if s > OUTLIER_SPREAD},
    }


V1_MENTION_RE = re.compile(r"\bV1\b|contract band|iterativeScore|previous score",
                           re.IGNORECASE)


def audit(staged_dir: Path, work_dir: Path) -> dict:
    """Check staged text, anchors and prompts for V1 score values.

    This is the only code that reads the staged score fields, and its output
    feeds nothing.
    """
    countries, admin1 = P.load_staged(staged_dir)
    system = P.build_system(countries, admin1, work_dir)
    dossiers, meta, excluded, changes = P.render_dossiers(countries, admin1)
    P.write_json(work_dir / "input-rules.json", changes)
    raw_countries = json.loads((staged_dir / "staged-countries.json").read_text())
    raw_admin1 = json.loads((staged_dir / "staged-admin1.json").read_text())
    scores = {}
    for prefix, records in ((R.COUNTRY_PREFIX, raw_countries),
                            (R.ADM1_PREFIX, raw_admin1)):
        for key, record in records.items():
            for name in ("score", "iterativeScore"):
                if isinstance(record.get(name), (int, float)):
                    scores[prefix + key] = float(record[name])
    changed = [key for key in dossiers
               if R.render_region(key, countries, admin1)
               != R.render_region(key, raw_countries, raw_admin1)]

    anchors = (work_dir / "anchors.md").read_text(encoding="utf-8")  # as sent
    value_hits = []
    for key, value in sorted(scores.items()):
        # 3+ decimal spellings are specific enough to search for anywhere; the
        # two-decimal spelling collides with anchor ids and the scale, so it is
        # searched only in that region's own dossier.
        decimals = len(repr(value).partition(".")[2])
        if decimals >= 3:
            form = repr(value)
            value_hits += [{"region": key, "form": form, "where": where}
                           for where, text in [("system", system), *dossiers.items()]
                           if form in text]
        for form in {f"{value:.2f}", f"{value:.3f}", f"{value:.4f}", repr(value)}:
            if re.search(rf"(?<![\d.]){re.escape(form)}(?!\d)", dossiers.get(key, "")):
                value_hits.append({"region": key, "form": form, "where": "own dossier"})
    mentions = {}
    for where, text in [("system", system), ("anchors", anchors), *dossiers.items()]:
        found = [line.strip()[:240] for line in text.split("\n")
                 if V1_MENTION_RE.search(line)]
        if found:
            mentions[where] = found
    anchor_identity_hits = {}
    for key, (name, parent, iso3, siblings) in meta.items():
        hits = H.find_identity_leaks(anchors, name, parent, iso3, siblings)
        if hits:
            anchor_identity_hits[key] = list(hits)
    return {
        "regions_with_v1_score": len(scores), "dossiers_rendered": len(dossiers),
        "excluded_by_leak_gate": excluded,
        "dossiers_changed_by_stripping_score_fields": changed,
        "v1_score_value_hits": value_hits, "v1_mentions_sent": mentions,
        "input_rules": {name: {"regions": len(by_region),
                               "items": sum(map(len, by_region.values()))}
                        for name, by_region in changes.items()},
        "anchor_identity_hits": anchor_identity_hits,
        "system_chars": len(system),
        "dossier_chars_mean": round(statistics.fmean(map(len, dossiers.values()))),
        "dossier_chars_max": max(map(len, dossiers.values())),
    }
