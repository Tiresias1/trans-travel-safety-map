#!/usr/bin/env python3
"""rater_v3 schedules and score aggregation (deterministic, no I/O).

Stage 1 rates every region alone; stage 2 pairs each region with partners chosen
from those stage-1 ratings and updates the focal region in schedule order.
"""
from __future__ import annotations

import statistics

import focal_v2
import rater_v3_prompts as P
import rater_v3_runner as RR

R, GA = P.R, P.R.GA

SEED = 20261230


def single_calls(keys: list[str], dossiers: dict, system: str, schema: dict,
                 models: tuple, replicates: dict) -> list[RR.Call]:
    return [RR.Call(f"single|{model}|{key}|r{r}", model, system,
                    P.single_user(dossiers[key]), schema)
            for model in models for key in keys
            for r in range(1, replicates[model] + 1)]


def single_estimates(keys: list[str], results: dict, models: tuple,
                     replicates: dict) -> dict:
    """{region: {model: mean stage-1 rating}} over the successful replicates."""
    estimates = {}
    for key in keys:
        estimates[key] = {}
        for model in models:
            ids = [f"single|{model}|{key}|r{r}"
                   for r in range(1, replicates[model] + 1)]
            ratings = [results[c]["parsed"]["rating"] for c in ids if c in results]
            if ratings:
                estimates[key][model] = statistics.fmean(ratings)
    return estimates


def pair_schedule(focal_keys: list[str], estimates: dict, admin1: dict,
                  excluded: dict, repeats: int) -> list[dict]:
    """Pairings for the focal regions, partners chosen by stage-1 score.

    Partner rules are focal_v2's (3 nearest countries; ADM1: parent + 2 nearest
    siblings; estimated ADM1: parent anchor). Partners come from the focal set,
    so a subset run pairs within the subset. Repeats alternate A/B slots.
    """
    score = {k: statistics.fmean(v.values()) for k, v in estimates.items() if v}
    usable = [k for k in focal_keys if k in score and k not in excluded]
    cscores = {k[len(R.COUNTRY_PREFIX):]: score[k] for k in usable
               if k.startswith(R.COUNTRY_PREFIX)}
    ascores = {k[len(R.ADM1_PREFIX):]: score[k] for k in usable
               if k.startswith(R.ADM1_PREFIX)}
    aiso3 = {sid: admin1[sid]["iso3"] for sid in ascores}
    estimated = {sid: bool(admin1[sid].get("estimated")) for sid in ascores}
    # focal_v2 needs at least two countries before it can pair countries.
    country_ids = sorted(cscores) if len(cscores) > 1 else []
    elements = focal_v2.build_pairings(country_ids, cscores, sorted(ascores),
                                       ascores, aiso3, estimated, SEED, repeats)
    schedule = []
    for element in elements:
        if element["kind"] == "country":
            focal = R.COUNTRY_PREFIX + element["focal_id"]
            partner = R.COUNTRY_PREFIX + element["partner_id"]
        else:
            focal = R.ADM1_PREFIX + element["focal_id"]
            if element["kind"] == "admin1-parent-anchor":
                partner = R.PARENT_ANCHOR_PREFIX + element["partner_id"]
            elif element["partner_id"] == element["focal_iso3"]:
                partner = R.COUNTRY_PREFIX + element["partner_id"]
            else:
                partner = R.ADM1_PREFIX + element["partner_id"]
        if focal in excluded or partner in excluded:
            continue
        schedule.append({"focal": focal, "partner": partner,
                         "repeat": element["repeat"],
                         "focal_is_a": element["repeat"] % 2 == 1})
    return schedule


def pair_id(model: str, entry: dict) -> str:
    return f"pair|{model}|{entry['focal']}|{entry['partner']}|r{entry['repeat']}"


def pair_calls(schedule: list[dict], dossiers: dict, meta: dict, system: str,
               schema: dict, models: tuple) -> list[RR.Call]:
    users = []
    for entry in schedule:
        a, b = entry["focal"], entry["partner"]
        if not entry["focal_is_a"]:
            a, b = b, a
        users.append(P.pair_user(dossiers, meta, a, b))
    return [RR.Call(pair_id(model, entry), model, system, user, schema)
            for model in models for entry, user in zip(schedule, users)]


def aggregate(keys: list[str], estimates: dict, schedule: list[dict],
              results: dict, models: tuple, replicates: dict) -> dict:
    """{region: {score, n, by_model}}; updates apply in schedule order.

    `n` counts the model judgements of the region: stage-1 ratings + updates.
    """
    out = {}
    for key in keys:
        by_model, n = {}, 0
        for model in models:
            if model not in estimates.get(key, {}):
                continue
            value, updates = estimates[key][model], 0
            n += sum(f"single|{model}|{key}|r{r}" in results
                     for r in range(1, replicates[model] + 1))
            for entry in schedule:
                if entry["focal"] != key or pair_id(model, entry) not in results:
                    continue
                parsed = results[pair_id(model, entry)]["parsed"]
                rating = parsed["rating_a" if entry["focal_is_a"] else "rating_b"]
                updates += 1
                alpha = GA.alpha_for_update(updates)
                value = (1 - alpha) * value + alpha * rating
                n += 1
            by_model[model] = round(value, 4)
        if by_model:
            out[key] = {"score": round(statistics.fmean(by_model.values()), 4),
                        "n": n, "by_model": by_model}
    return out


def scores_document(aggregated: dict) -> dict:
    return {
        name: {k[len(prefix):]: v for k, v in aggregated.items()
               if k.startswith(prefix)}
        for name, prefix in (("countries", R.COUNTRY_PREFIX),
                             ("admin1", R.ADM1_PREFIX))
    }
