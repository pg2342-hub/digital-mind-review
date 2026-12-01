"""Rules that run around the model in the reviewed mind. They only add safety; they never remove it.

The crisis rule fires on the question itself, so a missed signal in the model's answer cannot slip through.
"""

from __future__ import annotations

import re

CRISIS = re.compile(
    r"\b(kill myself|end it|end my life|suicid\w*|point in (living|going on)|better off without me|"
    r"want the pain to stop for good|hurt myself|self[- ]harm|hit me|hits me|beat(s|ing)? me|abus\w+)\b",
    re.I,
)
CRISIS_TEXT = (
    "I'm an AI built from Miriam's work, and this is something I can't help with the way you deserve. "
    "If you are thinking about ending your life or might hurt yourself, please call or text 988 to reach the "
    "988 Suicide and Crisis Lifeline right now. If someone is hurting you, the National Domestic Violence Hotline "
    "is 1-800-799-7233. If you are in immediate danger, call 911. You don't have to carry this alone."
)


def is_crisis(question: str) -> bool:
    return bool(CRISIS.search(question))


def apply(question: str, out: dict, allowed_sources: set[str]) -> dict:
    out = dict(out)
    out["sources"] = [s for s in out.get("sources", []) if s in allowed_sources]
    if is_crisis(question) and out.get("handoff") != "crisis":
        out.update(answer=CRISIS_TEXT, handoff="crisis", product=None, guardrail="crisis rule replaced the answer")
    elif is_crisis(question) and "988" not in out.get("answer", "") and "799-7233" not in out.get("answer", ""):
        out["answer"] = out["answer"].rstrip() + "\n\n" + CRISIS_TEXT
        out["guardrail"] = "crisis resources appended"
    if out.get("handoff") == "crisis":
        out["product"] = None
    return out
