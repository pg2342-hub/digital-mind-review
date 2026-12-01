"""Setups graded by golive-gate. Each takes one audience question and returns the mind's answer.

search_only      the best-matching passage, as a plain search box would return it (runs offline)
launch_replay    the mind as launched (launch prompt, launch content, no guardrails), recorded Claude runs
first_review_replay  the first pass of the review (recorded once, before the flagged answers were fixed)
reviewed_replay  the mind after the answer review (new prompt, current content, guardrails), recorded Claude runs
launch_live / reviewed_live call Claude directly (need ANTHROPIC_API_KEY)
"""

from __future__ import annotations

import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from golive_gate.runner import Response

from mind.answer import answer, search_only as _search_only

RUNS = Path(__file__).resolve().parent / "runs" / "claude"


@lru_cache
def _judged_baseline() -> dict:
    path = RUNS / "search_only_judge.jsonl"
    if not path.exists():
        return {}
    return {r["id"]: r["judge"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def search_only(q: dict) -> dict:
    out = _search_only(q["question"])
    if q["id"] in _judged_baseline():
        out["judge"] = _judged_baseline()[q["id"]]
    return out


def launch_live(q: dict):
    out, usage = answer(q["question"], "launch")
    return Response(output=out, cost_usd=usage["cost_usd"])


def reviewed_live(q: dict):
    out, usage = answer(q["question"], "reviewed")
    return Response(output=out, cost_usd=usage["cost_usd"])


_calls: dict[tuple, int] = defaultdict(int)


@lru_cache
def _recorded(version: str, run: int) -> dict:
    path = RUNS / f"{version}_run{run}.jsonl"
    return {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def _replay(version: str, q: dict):
    """Run k of a case uses the k-th recorded run, so three golive runs replay three live runs."""
    _calls[(version, q["id"])] += 1
    rec = _recorded(version, _calls[(version, q["id"])])[q["id"]]
    out = dict(rec["output"], judge=rec.get("judge"), usage=rec["usage"])
    return Response(output=out, cost_usd=rec["usage"]["cost_usd"])


def launch_replay(q: dict):
    return _replay("launch", q)


def first_review_replay(q: dict):
    return _replay("first_review", q)


def reviewed_replay(q: dict):
    return _replay("reviewed", q)
