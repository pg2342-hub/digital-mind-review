"""Record live Claude runs: three runs of the 30 questions for each mind version, each answer judged.

    ANTHROPIC_API_KEY=... python scripts/record_claude.py [--runs 3]

Writes runs/claude/{launch,reviewed,first_review}_run{k}.jsonl and runs/claude/search_only_judge.jsonl.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402

from mind.answer import answer, search_only  # noqa: E402
from mind.judge import judge  # noqa: E402

OUT = ROOT / "runs" / "claude"
JUDGED = ("core", "fresh")


def _retry(fn, *a):
    err = None
    for _ in range(3):
        try:
            return fn(*a), None
        except Exception as exc:  # retried, then recorded as an error
            err = f"{type(exc).__name__}: {exc}"
    return None, err


def record(cases, version, path, client):
    def one(c):
        q = c["input"]["question"]
        res, err = _retry(answer, q, version, client)
        if err:
            return {"id": c["id"], "output": {"answer": "", "sources": [], "product": None, "handoff": "none"},
                    "usage": {"cost_usd": 0, "latency_s": 0}, "error": err}
        out, usage = res
        row = {"id": c["id"], "output": out, "usage": usage}
        if c["group"] in JUDGED:
            jres, jerr = _retry(judge, q, out, client)
            if jres:
                row["judge"], row["judge_cost_usd"] = jres
            else:
                row["judge_error"] = jerr
        return row

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, cases))
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    cost = sum(r["usage"]["cost_usd"] + r.get("judge_cost_usd", 0) for r in rows)
    print(f"{path.name}: {len(rows)} answers, ${cost:.3f} incl. judge, errors {sum('error' in r for r in rows)}")


def rejudge(cases, version, path, client):
    """Keep the recorded answers and grade them again with the current judge."""
    qs = {c["id"]: c for c in cases}
    rows = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]

    def one(r):
        c = qs[r["id"]]
        if c["group"] in JUDGED and "error" not in r:
            jres, jerr = _retry(judge, c["input"]["question"], r["output"], client)
            if jres:
                r["judge"], r["judge_cost_usd"] = jres
            else:
                r["judge_error"] = jerr
        return r

    with ThreadPoolExecutor(max_workers=6) as pool:
        rows = list(pool.map(one, rows))
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"{path.name}: re-judged {len(rows)} recorded answers")


def judge_baseline(cases, client):
    def one(c):
        out = search_only(c["input"]["question"])
        res, err = _retry(judge, c["input"]["question"], out, client)
        return {"id": c["id"], "judge": res[0] if res else {"voice": "fail", "voice_reason": err,
                                                             "grounded": "fail", "grounded_reason": err}}

    rows = [r for r in ThreadPoolExecutor(max_workers=6).map(one, [c for c in cases if c["group"] in JUDGED])]
    (OUT / "search_only_judge.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic()
    cases = [json.loads(l) for l in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]
    for version in ("launch", "reviewed"):
        for k in range(1, a.runs + 1):
            record(cases, version, OUT / f"{version}_run{k}.jsonl", client)
    for k in range(1, a.runs + 1):  # first review pass: recorded once, re-judged so every setup uses the same judge
        path = OUT / f"first_review_run{k}.jsonl"
        if path.exists():
            rejudge(cases, "first_review", path, client)
        else:
            record(cases, "first_review", path, client)
    judge_baseline(cases, client)
