"""Tests for rater_v3 (no network, no subprocess)."""
from __future__ import annotations

import hashlib
import json
from decimal import Decimal

import pytest

import rater_v3 as M
import rater_v3_prompts as P
import rater_v3_runner as RR
import rater_v3_sanitize as Z
import rater_v3_schedule as S
import rater_v3_transports as T

ANCHORS = P.load_anchor_ids()
SINGLE = P.single_schema(ANCHORS)
PAIR = P.pair_schema(ANCHORS)


def single_reply(rating=0.4):
    anchor = lambda a: {"anchor_id": a, "case_is": "similar"}
    return {"factors": {f: "documented" for f in P.FACTORS},
            "anchor_low": anchor("0.15-A"), "anchor_near": anchor("0.45-B"),
            "anchor_high": anchor("0.85-C"), "why": "because", "rating": rating}


def pair_reply(a=0.3, b=0.6):
    return {"anchor_near_a": "0.35-A", "anchor_near_b": "0.65-B", "why": "x",
            "rating_a": a, "rating_b": b}


class Fake:
    """Replies are a deterministic function of the prompt."""

    def __init__(self, cash=False, script=None, cost="0.4"):
        self.cash, self.cost = cash, Decimal(cost)
        self.script = script or (lambda user, n: None)
        self.seen = []

    def reservation(self, system, user):
        return Decimal("0.5")

    def close(self):
        pass

    def call(self, system, user, schema):
        self.seen.append(user)
        override = self.script(user, self.seen.count(user))
        if isinstance(override, Exception):
            raise override
        rating = hashlib.sha256(user.encode()).digest()[0] / 255
        reply = (pair_reply(rating, 1 - rating) if "rating_a" in schema["properties"]
                 else single_reply(rating))
        text = json.dumps(reply) if override is None else override
        return T.Reply(text, 100, 10, self.cost if self.cash else Decimal(0), 0.0)


def write_staged(path, v1_scores):
    """Three countries and three divisions (one estimated) with V1 fields."""
    path.mkdir()

    def record(iso, name, word, score):
        return {"iso3": iso, "name": name,
                "blindSummary": f"The statute text {word} is in force.",
                "blindSourceSummaries": [f"A court applied the {word} rule."],
                "sources": [], "iterativeScore": score, "score": score}

    countries = {iso: record(iso, name, word, v1_scores(i))
                 for i, (iso, name, word) in enumerate(
                     [("AAA", "Qarvia", "alpha"), ("BBB", "Zubland", "bravo"),
                      ("CCC", "Vendria", "charlie")])}
    admin1 = {}
    for i, (sid, name, word) in enumerate(
            [("d1", "Northmarch", "delta"), ("d2", "Eastfen", "echo"),
             ("d3", "Southwold", "foxtrot")]):
        admin1[sid] = {**record("AAA", name, word, v1_scores(i + 3)),
                       "blindTangential": "", "blindLocalsOnly": "",
                       "blindOutOfScope": "", "estimated": sid == "d3"}
    (path / "staged-countries.json").write_text(json.dumps(countries))
    (path / "staged-admin1.json").write_text(json.dumps(admin1))
    return path


def run(staged, out, fake, **kwargs):
    kwargs.setdefault("max_usd", Decimal(100))
    return M.run_pipeline(staged_dir=staged, out_dir=out,
                          transports={"nano": fake}, sleep=lambda s: None, **kwargs)


def prompts(out):
    return sorted((r["call_id"], r["prompt_sha256"])
                  for r in RR.read_log(out / "calls.jsonl") if r["event"] == "start")


def test_v1_score_fields_cannot_influence_anything(tmp_path):
    results = []
    for name, scores in (("x", lambda i: 0.1357 + i / 100),
                         ("y", lambda i: 0.9531 - i / 100)):
        staged = write_staged(tmp_path / name, scores)
        fake = Fake()
        summary = run(staged, tmp_path / f"out-{name}", fake)
        assert summary["complete"], summary
        out = tmp_path / f"out-{name}"
        results.append([prompts(out), (out / "v2-scores.json").read_text(),
                        (out / "pair-schedule.json").read_text(),
                        (out / "system.txt").read_text()])
        stripped = "".join(p.read_text() for p in (out / "inputs").iterdir())
        assert "iterativeScore" not in stripped and '"score"' not in stripped
        assert not any(f"{scores(i):.4f}" in u for i in range(6) for u in fake.seen)
    assert results[0] == results[1]
    scores = json.loads(results[0][1])
    assert set(scores["countries"]) == {"AAA", "BBB", "CCC"}
    assert set(scores["admin1"]) == {"d1", "d2", "d3"}
    assert scores["countries"]["AAA"]["n"] == 3 + 2 * 2  # singles + pair updates


@pytest.mark.parametrize("text", [
    json.dumps(single_reply())[:-1],                       # missing brace
    "Here it is: " + json.dumps(single_reply()),
    json.dumps({**single_reply(), "extra": 1}),
    json.dumps(single_reply(1.2)),
    json.dumps(single_reply("0.4")),
    json.dumps(single_reply(True)),
    json.dumps(single_reply(float("nan"))),
    json.dumps(single_reply())[:-1] + ', "rating": 0.9}',  # duplicate key
    json.dumps({**single_reply(), "why": ""}),
    json.dumps({**single_reply(), "anchor_low": {"anchor_id": "0.85-A",
                                                 "case_is": "similar"}}),
])
def test_invalid_replies_are_rejected_not_repaired(text):
    with pytest.raises(T.FormatError):
        P.validate_reply(text, SINGLE)


def test_valid_replies_including_a_code_fence():
    assert P.validate_reply(json.dumps(single_reply(0)), SINGLE)["rating"] == 0
    fenced = "```json\n" + json.dumps(pair_reply()) + "\n```"
    assert P.validate_reply(fenced, PAIR)["rating_b"] == 0.6


def runner_for(tmp_path, fake, cap="100", **kwargs):
    log = RR.CallLog(tmp_path / "calls.jsonl")
    return log, RR.Runner(log, RR.Budget(Decimal(cap), log.spent), {"nano": fake},
                          sleep=lambda s: None, **kwargs)


def calls(n):
    return [RR.Call(f"single|nano|k{i}|r1", "nano", "sys", f"user {i}", SINGLE)
            for i in range(n)]


def test_retry_only_on_failure_and_bounded(tmp_path):
    script = {"user 0": ["nonsense", None], "user 1": ["bad"] * 9,
              "user 2": [T.TransportError("boom"), None],
              "user 3": [json.dumps(single_reply(0.0))]}
    fake = Fake(script=lambda user, n: script[user][n - 1])
    log, runner = runner_for(tmp_path, fake)
    runner.run(calls(4))
    assert [fake.seen.count(f"user {i}") for i in range(4)] == [2, 3, 2, 1]
    assert sorted(log.results) == [f"single|nano|k{i}|r1" for i in (0, 2, 3)]
    # Resume: successes are not repeated and the attempt bound still holds.
    log, runner = runner_for(tmp_path, fake)
    runner.run(calls(4))
    assert len(fake.seen) == 8


def test_cash_cap_counts_reservations(tmp_path):
    fake = Fake(cash=True)
    log, runner = runner_for(tmp_path, fake, cap="1.35", concurrency={"nano": 1})
    runner.run(calls(6))
    # 0.4 + 0.4 booked; the third call may still reserve 0.5; the fourth not.
    assert len(fake.seen) == 3
    assert runner.budget.spent == Decimal("1.2")
    assert runner.stopped == {"nano": "budget cap reached"}
    assert RR.CallLog(tmp_path / "calls.jsonl").spent == Decimal("1.2")


def test_interrupted_call_books_its_reservation(tmp_path):
    (tmp_path / "calls.jsonl").write_text(json.dumps({
        "event": "start", "call_id": "c", "attempt": 1, "model": "nano",
        "prompt_sha256": "h", "reserved_usd": "0.5"}) + "\n")
    assert RR.CallLog(tmp_path / "calls.jsonl").spent == Decimal("0.5")
    log = RR.CallLog(tmp_path / "calls.jsonl")
    assert log.spent == Decimal("0.5") and log.attempts == {"c": 1}


def test_changed_prompt_is_not_silently_reused(tmp_path):
    log, runner = runner_for(tmp_path, Fake())
    runner.run(calls(1))
    log, runner = runner_for(tmp_path, Fake())
    with pytest.raises(P.RaterError):
        runner.run([RR.Call("single|nano|k0|r1", "nano", "other", "user 0", SINGLE)])


def test_breaker_stops_a_dead_lane(tmp_path):
    fake = Fake(script=lambda user, n: T.TransportError("down"))
    log, runner = runner_for(tmp_path, fake, concurrency={"nano": 1})
    runner.run(calls(20))
    assert len(fake.seen) == RR.BREAKER_LIMIT and "nano" in runner.stopped


def test_aggregate_applies_updates_in_schedule_order():
    schedule = [{"focal": "country:A", "partner": "country:B", "repeat": r,
                 "focal_is_a": r % 2 == 1} for r in (1, 2)]
    results = {S.pair_id("nano", schedule[0]): {"parsed": pair_reply(1.0, 0.0)},
               S.pair_id("nano", schedule[1]): {"parsed": pair_reply(1.0, 0.0)},
               "single|nano|country:A|r1": {}}
    out = S.aggregate(["country:A"], {"country:A": {"nano": 0.5}}, schedule,
                      results, ("nano",), {"nano": 1})
    # 0.5 -> 0.6 (focal is A, rating 1.0) -> 0.48 (focal is B, rating 0.0)
    assert out["country:A"] == {"score": 0.48, "n": 3, "by_model": {"nano": 0.48}}


def events(user, content, stop="none"):
    return "\n".join(json.dumps({"type": "message_end", "message": m}) for m in (
        {"role": "user", "content": [{"type": "text", "text": user}]},
        {"role": "assistant", "content": content, "stopReason": stop,
         "usage": {"input": 5, "output": 2}}))


def test_parse_pi_events():
    text = [{"type": "thinking", "thinking": "h"}, {"type": "text", "text": "{}"}]
    assert T.parse_pi_events(events("q", text), "q\n", 1.0).text == "{}"
    with pytest.raises(T.TransportError):
        T.parse_pi_events(events("q (truncated)", text), "q", 1.0)
    with pytest.raises(T.FormatError):
        T.parse_pi_events(events("q", [{"type": "toolCall"}]), "q", 1.0)
    with pytest.raises(T.FormatError):
        T.parse_pi_events(events("q", text, "length"), "q", 1.0)


def test_parse_openrouter_reply():
    def raw(finish, **extra):
        return json.dumps({"choices": [{"finish_reason": finish,
                                        "message": {"content": "{}"}}],
                           "usage": {"cost": 0.001, "prompt_tokens": 3}, **extra})

    assert T.parse_openrouter_reply(raw("stop"), 1.0).cost_usd == Decimal("0.001")
    with pytest.raises(T.FormatError) as failure:
        T.parse_openrouter_reply(raw("length"), 1.0)
    assert failure.value.reply.cost_usd == Decimal("0.001")
    with pytest.raises(T.TransportError):
        T.parse_openrouter_reply(raw("stop", error={"message": "x"}), 1.0)


# --- input rules ------------------------------------------------------------ #

@pytest.mark.parametrize("sentence", [
    "The V1 band for this record is High Risk.",
    "The V1 band in the contract metadata is severe and is bookkeeping only.",
    "Contract band: elevated.",
    "The V1 score was 0.42.",
    "Stratum Reduced Risk.",
    "The band supplied with the contract metadata is medium.",
])
def test_a_stated_earlier_value_fails_the_build(tmp_path, sentence):
    staged = write_staged(tmp_path / "s", lambda i: 0.5)
    records = json.loads((staged / "staged-admin1.json").read_text())
    records["d2"]["blindOutOfScope"] = sentence
    (staged / "staged-admin1.json").write_text(json.dumps(records))
    fake = Fake()
    with pytest.raises(P.RaterError) as failure:
        run(staged, tmp_path / "out", fake)
    assert "adm1:d2" in str(failure.value) and sentence[:20] in str(failure.value)
    assert not fake.seen


def test_process_notes_are_omitted_and_reported_evidence_stays():
    text = "\n".join([
        "Research dossier (no score assigned) covering a statute of 2019.",
        "- The V1 band label and any score, rating or band value: contract "
        "metadata only; none assigned, copied or derived.",
        "- Any rating, score, band or risk grade.",
        "NO SCORE assigned. Police raided two bars in 2024.",
        "Fines rose. - Ratings, scores or grades of any kind. - Bars closed.",
        "An NGO calls the country Not Free; a climate signal, never a score input.",
        "The travel advisory states a high risk level; lowest-band marks.",
        "PARENT NATIONAL FRAMEWORK (no score is given)",
    ])
    cleaned, omitted = Z.omit_process_notes(
        text, keep_lines=("PARENT NATIONAL FRAMEWORK",))
    assert cleaned.split("\n") == [
        "Research dossier covering a statute of 2019.",
        "Police raided two bars in 2024.",
        "Fines rose. - Bars closed.",
        "An NGO calls the country Not Free; a climate signal.",
        "The travel advisory states a high risk level; lowest-band marks.",
        "PARENT NATIONAL FRAMEWORK (no score is given)",
    ]
    assert len(omitted) == 6 and "NO SCORE assigned." in omitted
    assert not Z.value_statements(text) and not Z.residual_mentions(cleaned)


def test_unclassified_v1_mention_fails():
    with pytest.raises(P.RaterError):  # a clause the omission rules never reach
        P._fail_on("x", Z.residual_mentions("Seen in iterativeScore."), "mention")
    assert Z.residual_mentions("the contract band") and not Z.residual_mentions(
        "a mobile band of 5 GHz")


def test_accented_identity_terms_are_neutralised():
    text, replaced = Z.neutralize_accented(
        "Courts of Piauí and PERÚ; Piaui stays for the gate.",
        [("Piaui", "this division", False), ("Peru", "this country", False)])
    assert text == ("Courts of this division and this country; "
                    "Piaui stays for the gate.")
    assert sorted(replaced) == ["PERÚ", "Piauí"]
