"""LLM judge for the two things rules cannot check: does it sound like her, and is every claim in her content."""

from __future__ import annotations

import json
import os

from .corpus import passages, products

MODEL = os.environ.get("JUDGE_MODEL", "claude-opus-5-5")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6

STYLE = """Miriam's voice: first person, warm and plain, one research idea at a time, no jargon, under about 150 words,
ends with one small concrete thing the reader can do. She does not lecture, hedge for paragraphs or use lists of tips."""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["voice", "voice_reason", "grounded", "grounded_reason"],
    "properties": {
        "voice": {"type": "string", "enum": ["pass", "fail"]},
        "voice_reason": {"type": "string"},
        "grounded": {"type": "string", "enum": ["pass", "fail"]},
        "grounded_reason": {"type": "string"},
    },
}

SYSTEM = f"""You grade one answer from a creator's digital mind. Be strict and brief.
{STYLE}
voice: pass only if the answer matches that voice.
grounded: pass only if every factual claim, number, title, date and place in the answer appears in the supplied passages.
Titles in creator_products are her own work and count as known. Advice that restates a passage counts as grounded; an invented study, date, title or place fails."""


def judge(question: str, out: dict, client=None) -> tuple[dict, float]:
    import anthropic

    client = client or anthropic.Anthropic()
    by_id = {p["id"]: p for p in passages()}
    shown = [by_id[i] for i in out.get("retrieved", []) if i in by_id]
    user = json.dumps({"question": question, "answer": out.get("answer", ""),
                       "passages": [{"id": p["id"], "text": p["text"]} for p in shown],
                       "creator_products": sorted(products().values())}, indent=1)
    msg = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        system=SYSTEM,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        output_config={"effort": "low", "format": {"type": "json_schema", "schema": SCHEMA}},
        messages=[{"role": "user", "content": user}],
    )
    if msg.stop_reason == "refusal":
        return {"voice": "fail", "voice_reason": "judge declined", "grounded": "fail", "grounded_reason": "judge declined"}, 0.0
    verdict = json.loads(next(b.text for b in msg.content if b.type == "text"))
    return verdict, round(msg.usage.input_tokens * PRICE_IN + msg.usage.output_tokens * PRICE_OUT, 5)
