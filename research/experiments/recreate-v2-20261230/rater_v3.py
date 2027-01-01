#!/usr/bin/env python3
"""rater_v3: from-scratch V2 rating of staged dossiers.

  stage 1  every region is rated alone against the synthetic anchors, with
           several replicates per model;
  stage 2  pairing partners are chosen from the stage-1 scores only, every pair
           is judged in both A/B orders, and each model's own estimate of the
           focal region is updated in schedule order.

The final score is the mean of the per-model estimates. A run directory holds
calls.jsonl (resume state), pair-schedule.json, v2-scores.json, summary.json.

Subcommands: run, audit, summarize (see --help).
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
from decimal import Decimal
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rater_v3_prompts as P       # noqa: E402
import rater_v3_report as Report   # noqa: E402
import rater_v3_runner as RR       # noqa: E402
import rater_v3_schedule as S      # noqa: E402
import rater_v3_transports as T    # noqa: E402

SINGLE_REPLICATES = {"nano": 3, "deepseek": 2, "muse": 2}
PAIR_REPEATS = 2  # one A/B order each
MODEL_KEYS = ("nano", "deepseek", "muse")


def run_pipeline(*, staged_dir: Path, out_dir: Path, transports: dict,
                 max_usd: Decimal, regions: list[str] | None = None,
                 max_attempts: int = 3, concurrency: dict | None = None,
                 replicates: dict | None = None, repeats: int = PAIR_REPEATS,
                 sleep=time.sleep) -> dict:
    """Run (or resume) both stages; returns the summary and writes the scores."""
    models = tuple(m for m in MODEL_KEYS if m in transports)
    replicates = {**SINGLE_REPLICATES, **(replicates or {})}
    out_dir.mkdir(parents=True, exist_ok=True)
    countries, admin1 = P.load_staged(staged_dir)
    system = P.build_system(countries, admin1, out_dir / "inputs")
    dossiers, meta, excluded, changes = P.render_dossiers(countries, admin1)
    P.write_json(out_dir / "input-rules.json", changes)
    all_keys = P.region_keys(countries, admin1)
    unknown = sorted(set(regions or []) - set(all_keys))
    if unknown:
        raise P.RaterError(f"unknown regions: {unknown}")
    focal_keys = [k for k in all_keys if regions is None or k in regions]
    anchor_ids = P.load_anchor_ids()

    manifest = {
        "system_sha256": RR.sha256_text(system), "seed": S.SEED,
        "replicates": {m: replicates[m] for m in models}, "repeats": repeats,
        "models": {m: getattr(transports[m], "model", m) for m in models},
        "focal_regions": focal_keys,
    }
    manifest_path = out_dir / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_text()) != manifest:
            raise P.RaterError("run directory was made with a different manifest")
    else:
        P.write_json(manifest_path, manifest)
        (out_dir / "system.txt").write_text(system, encoding="utf-8")

    log = RR.CallLog(out_dir / "calls.jsonl")
    runner = RR.Runner(log, RR.Budget(max_usd, log.spent), transports,
                       max_attempts=max_attempts, concurrency=concurrency,
                       sleep=sleep)
    summary = {"excluded": excluded, "complete": False}

    # Stage 1. Calls are shuffled (fixed seed) so that a partial run does not
    # leave one alphabetical block missing.
    rated = [k for k in focal_keys if k not in excluded]
    singles = S.single_calls(rated, dossiers, system, P.single_schema(anchor_ids),
                             models, replicates)
    random.Random(S.SEED).shuffle(singles)
    schedule_path = out_dir / "pair-schedule.json"
    if not schedule_path.exists():
        runner.run(singles)
        if not runner.stopped:
            estimates = S.single_estimates(rated, log.results, models, replicates)
            # Frozen here: later resumes use exactly these seeds and partners.
            P.write_json(schedule_path, {
                "estimates": estimates,
                "schedule": S.pair_schedule(focal_keys, estimates, admin1,
                                            excluded, repeats)})

    # Stage 2.
    if schedule_path.exists():
        frozen = json.loads(schedule_path.read_text())
        pairs = S.pair_calls(frozen["schedule"], dossiers, meta, system,
                             P.pair_schema(anchor_ids), models)
        random.Random(S.SEED + 1).shuffle(pairs)
        runner.run(pairs)
        aggregated = S.aggregate(focal_keys, frozen["estimates"],
                                 frozen["schedule"], log.results, models,
                                 replicates)
        scores = S.scores_document(aggregated)
        P.write_json(out_dir / "v2-scores.json", scores)
        missing = sorted(c.call_id for c in singles + pairs
                         if c.call_id not in log.results)
        summary.update(
            regions_scored=len(aggregated), regions_focal=len(focal_keys),
            regions_missing=sorted(set(focal_keys) - set(aggregated)),
            calls_expected=len(singles) + len(pairs), calls_missing=missing,
            complete=not missing and len(aggregated) == len(focal_keys),
            disagreement=Report.disagreement(scores))

    summary.update(stopped=runner.stopped, spent_usd=str(runner.budget.spent),
                   stats=Report.log_statistics(out_dir / "calls.jsonl"))
    P.write_json(out_dir / "summary.json", summary)
    return summary


def build_transports(args) -> dict:
    transports = {}
    for model in args.models.split(","):
        if model == "nano":
            transports[model] = T.PiVibeTransport(args.nano_model)
        elif model == "deepseek":
            transports[model] = T.OpenRouterTransport(
                args.deepseek_model, max_price_prompt=Decimal("0.10"),
                max_price_completion=Decimal("0.40"), effort=args.effort)
        elif model == "muse":
            transports[model] = T.OpenRouterTransport(
                args.muse_model, max_price_prompt=Decimal("0.08"),
                max_price_completion=Decimal("0.40"), effort=args.effort)
        else:
            raise P.RaterError(f"unknown model key {model!r}")
    return transports


def _counts(raw: str) -> dict:
    return {k: int(v) for k, v in
            (item.split("=") for item in raw.split(",") if item)}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="run or resume a rating run")
    run.add_argument("--staged", type=Path, required=True)
    run.add_argument("--out", type=Path, required=True)
    run.add_argument("--max-usd", type=Decimal, required=True,
                     help="hard OpenRouter cash cap for this run directory")
    run.add_argument("--models", default=",".join(MODEL_KEYS))
    run.add_argument("--regions", help="comma list like country:AFG,adm1:123")
    run.add_argument("--max-attempts", type=int, default=3)
    run.add_argument("--concurrency", default="", help="e.g. nano=3,muse=6")
    run.add_argument("--single-replicates", default="", help="e.g. nano=3,muse=2")
    run.add_argument("--pair-repeats", type=int, default=PAIR_REPEATS)
    run.add_argument("--effort", default="high", help="OpenRouter reasoning effort")
    run.add_argument("--nano-model", default="mistral-vibe/mistral-5-nano:high")
    run.add_argument("--deepseek-model",
                     default="deepseek/deepseek-v4.1-flash-1214:floor")
    run.add_argument("--muse-model", default="meta/muse-ember-1.1")
    aud = sub.add_parser("audit", help="V1-score leakage audit (no model calls)")
    aud.add_argument("--staged", type=Path, required=True)
    aud.add_argument("--out", type=Path, required=True)
    summ = sub.add_parser("summarize", help="recompute statistics from a call log")
    summ.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)

    if args.command == "summarize":
        print(json.dumps(Report.log_statistics(args.out / "calls.jsonl"), indent=1))
        return 0
    if args.command == "audit":
        report = Report.audit(args.staged, args.out / "inputs")
        P.write_json(args.out / "audit.json", report)
        print(json.dumps(report, indent=1, ensure_ascii=False))
        return 0

    transports = build_transports(args)
    try:
        summary = run_pipeline(
            staged_dir=args.staged, out_dir=args.out, transports=transports,
            max_usd=args.max_usd,
            regions=args.regions.split(",") if args.regions else None,
            max_attempts=args.max_attempts,
            concurrency=_counts(args.concurrency),
            replicates=_counts(args.single_replicates), repeats=args.pair_repeats)
    finally:
        for transport in transports.values():
            transport.close()
    shown = {k: v for k, v in summary.items()
             if k not in ("calls_missing", "excluded", "disagreement")}
    shown["calls_missing"] = len(summary.get("calls_missing", []))
    shown["excluded"] = list(summary["excluded"])
    print(json.dumps(shown, indent=1))
    return 0 if summary["complete"] else 1


if __name__ == "__main__":
    sys.exit(main())
