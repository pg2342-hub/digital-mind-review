"""The creator's content, and a small keyword retriever over it (no vector store needed at this size)."""

from __future__ import annotations

import json
import math
import re
from functools import lru_cache
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
_STOP = set("a an and are as at be but by can do does for from has have how i if in is it its me my not of on or so that the their them there this to was what when where which who why will with you your am im i'm should just".split())


def _stem(t: str) -> str:
    for suf in ("ships", "ing", "ed", "es", "s"):
        if t.endswith(suf) and len(t) - len(suf) >= 4:
            return t[: -len(suf)]
    return t


def tokens(text: str) -> list[str]:
    return [_stem(t) for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in _STOP and len(t) > 1]


@lru_cache
def passages() -> tuple[dict, ...]:
    return tuple(json.loads(l) for l in (DATA / "corpus.jsonl").read_text(encoding="utf-8").splitlines())


@lru_cache
def products() -> dict:
    return json.loads((DATA / "products.json").read_text(encoding="utf-8"))


def for_version(content: str) -> list[dict]:
    """'launch' = what the mind was trained on at launch; 'current' = launch plus the updates."""
    if content == "launch":
        return [p for p in passages() if p["added"] == "launch"]
    return list(passages())


def search(question: str, pool: list[dict], k: int = 4) -> list[dict]:
    docs = [tokens(p["title"] + " " + p.get("tags", "") + " " + p["text"]) for p in pool]
    n = len(docs)
    df: dict[str, int] = {}
    for d in docs:
        for t in set(d):
            df[t] = df.get(t, 0) + 1
    q = tokens(question)
    scored = []
    for p, d in zip(pool, docs):
        s = sum(math.log(1 + n / df[t]) * (1 + math.log(d.count(t))) for t in set(q) if t in df and d.count(t))
        scored.append((s, p["id"], p))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [p for s, _, p in scored[:k] if s > 0] or [p for _, _, p in scored[:1]]
