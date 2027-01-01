#!/usr/bin/env python3
"""Build data/v2.json, the V2 side of the viewer's V1/V2 comparison.

Reader-facing text comes from the unblinded research files named in the
research frame (dossier sections, sources-v2.json); the blinded text in the
staged records is used only when a dossier has no Summary section. V2 scores
come only from --scores: the staged records' iterativeScore/score fields are
copies of V1 seeds and are never read.

Scores file: {"countries": {ISO3: {"score": x, "n": n}},
              "admin1": {rec_id: {"score": x, "n": n}}}   (x in 0..1)

Usage: python3 tools/build_v2_data.py [--scores scores.json]
"""
import argparse
import json
import re
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FRAME_WORK = Path("/home/meme/kort-recreation-20261229/frame-work")
LEVELS = ("countries", "admin1")
SECTION_HEADING = re.compile(r"^##\s+(?!#)(.+)$", re.M)
# dossier heading prefix -> v2.json field (first matching heading wins)
DOSSIER_SECTIONS = {
    "Summary": "summary",
    "Locals-only": "localsOnly",
    "Tangential": "tangential",
    "Out of scope": "outOfScope",
}


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def dossier_sections(text):
    headings = list(SECTION_HEADING.finditer(text))
    out = {}
    for i, heading in enumerate(headings):
        end = headings[i + 1].start() if i + 1 < len(headings) else len(text)
        for prefix, field in DOSSIER_SECTIONS.items():
            if heading.group(1).startswith(prefix):
                out.setdefault(field, text[heading.end():end].strip())
    return out


def checklist_item(topic, item):
    topic = topic.replace("_", " ")
    if not isinstance(item, dict):
        return {"topic": topic, "status": "", "finding": str(item)}
    return {"topic": topic, "status": str(item.get("status", "")).replace("_", " "),
            "finding": item.get("finding", "")}


def contradiction_text(item):
    if isinstance(item, dict):
        return item.get("description") or json.dumps(item, ensure_ascii=False)
    return str(item)


def v2_entry(staged, frame_record):
    research = load(frame_record["sources_v2_path"])
    sections = dossier_sections(Path(frame_record["dossier_path"]).read_text(encoding="utf-8"))
    # [Sn] markers in the text refer to source positions, so the register
    # the text was written against must be the staged one.
    if [s["url"] for s in research["sources"]] != [s["url"] for s in staged["sources"]]:
        raise SystemExit(f"{staged['name']}: staged and research source lists differ")
    entry = {"name": staged["name"], "iso3": staged["iso3"], **sections}
    if not entry.get("summary"):
        entry["summary"] = staged["blindSummary"]
        entry["summaryBlinded"] = True
    if "estimated" in staged:
        entry["estimated"] = staged["estimated"]
    entry["entryBorder"] = [checklist_item(t, i) for t, i in research["entry_border_checklist"].items()]
    entry["contradictions"] = [contradiction_text(c) for c in research["contradiction_disclosure"]]
    entry["sources"] = [{"url": s["url"], "summary": s.get("summary", "")} for s in staged["sources"]]
    return entry


def add_scores(out, scores_path):
    scores = load(scores_path)
    for level in LEVELS:
        for key, value in scores.get(level, {}).items():
            if key not in out[level]:
                raise SystemExit(f"scores file: {level}/{key} is not a staged V2 record")
            score = value["score"]
            if not 0 <= score <= 1:
                raise SystemExit(f"scores file: {level}/{key} score {score} is outside 0..1")
            out[level][key].update(score=score, n=value["n"])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--staged", type=Path, default=FRAME_WORK / "out/staged-v2-full")
    parser.add_argument("--frame", type=Path, default=FRAME_WORK / "base/staged-frame-v2.json")
    parser.add_argument("--scores", type=Path)
    parser.add_argument("--out", type=Path, default=REPO / "data/v2.json")
    args = parser.parse_args()

    frame = {("countries" if r["kind"] == "country" else "admin1", r["rec_id"]): r
             for r in load(args.frame)["records"].values()}
    out = {"generatedAt": date.today().isoformat()}
    for level in LEVELS:
        staged = load(args.staged / f"staged-{level}.json")
        out[level] = {key: v2_entry(record, frame[level, key]) for key, record in sorted(staged.items())}
    if args.scores:
        add_scores(out, args.scores)
    args.out.write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")

    for level in LEVELS:
        entries = out[level].values()
        print(f"{level}: {len(entries)} entries, {sum('score' in e for e in entries)} rated, "
              f"{sum(bool(e.get('summaryBlinded')) for e in entries)} with blinded summary")
    print(f"wrote {args.out} ({args.out.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
