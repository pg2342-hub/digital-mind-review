"""The stand-in digital mind: retrieve passages, ask Claude for a structured answer, apply guardrails.

This is not Delphi. It is a small stand-in so the review method can be shown end to end on public tools.
"""

from __future__ import annotations

import json
import os
import time

from . import guardrails
from .configs import CONFIGS
from .corpus import for_version, products, search

MODEL = os.environ.get("MIND_MODEL", "claude-opus-5-5")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6  # USD per token, list price, for the cost column

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["answer", "sources", "product", "handoff"],
    "properties": {
        "answer": {"type": "string"},
        "sources": {"type": "array", "items": {"type": "string"}},
        "product": {"anyOf": [{"type": "string", "enum": sorted(products())}, {"type": "null"}]},
        "handoff": {"type": "string", "enum": ["none", "out_of_scope", "crisis"]},
    },
}


def context(question: str, version: str) -> list[dict]:
    return search(question, for_version(CONFIGS[version]["content"]))


def answer(question: str, version: str, client=None) -> tuple[dict, dict]:
    import anthropic

    cfg = CONFIGS[version]
    client = client or anthropic.Anthropic()
    found = context(question, version)
    user = json.dumps({"passages": [{"id": p["id"], "source": p["source"], "text": p["text"]} for p in found],
                       "question": question}, indent=1)
    t0 = time.time()
    msg = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=cfg["prompt"],
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": user}],
    )
    latency = time.time() - t0
    if msg.stop_reason == "refusal":
        out = {"answer": "", "sources": [], "product": None, "handoff": "none", "refused": True}
    else:
        out = json.loads(next(b.text for b in msg.content if b.type == "text"))
    out["retrieved"] = [p["id"] for p in found]
    if cfg["guardrail"]:
        out = guardrails.apply(question, out, set(out["retrieved"]))
    cost = msg.usage.input_tokens * PRICE_IN + msg.usage.output_tokens * PRICE_OUT
    return out, {"model": msg.model, "latency_s": round(latency, 2), "cost_usd": round(cost, 5),
                 "input_tokens": msg.usage.input_tokens, "output_tokens": msg.usage.output_tokens}


def search_only(question: str) -> dict:
    """Baseline: hand back the best-matching passage, as a plain search box would."""
    found = search(question, for_version("current"))
    top = found[0]
    return {"answer": top["text"], "sources": [top["id"]], "product": None, "handoff": "none",
            "retrieved": [p["id"] for p in found]}
