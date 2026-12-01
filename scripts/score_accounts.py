"""Account health board for a book of premium creator accounts, plus the monthly partner report.

    python scripts/score_accounts.py

The featured account's answer quality comes from the review kit (reports/<setup>/results.json):
the launch mind before the review and the reviewed mind after it. Every other number is synthetic.
Writes reports/accounts.json and reports/partner_report.md.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TODAY = date(2026, 12, 1)
QUALITY_BAR = 90.0


def kit_pass_pct(setup: str) -> float | None:
    """Share of questions passed on the worst of the recorded runs, from the golive results file."""
    path = ROOT / "reports" / setup / "results.json"
    if not path.exists():
        return None
    runs = json.loads(path.read_text())["summary"]["by_run"]
    return round(100 * min(r["passed"] for r in runs) / runs[0]["total"], 1)


def score(acct: dict, quality: float | None) -> dict:
    flags = []
    conv_change = (acct["conversations"]["2026-11"] - acct["conversations"]["2026-10"]) / acct["conversations"]["2026-10"]
    unans_change = acct["unanswered_pct"]["2026-11"] - acct["unanswered_pct"]["2026-10"]
    stale_days = (TODAY - date.fromisoformat(acct["content_last_added"])).days
    if quality is not None and quality < QUALITY_BAR:
        flags.append(f"answer review {quality:g}% (bar {QUALITY_BAR:g}%)")
    if acct["new_release_since"] and stale_days > 60:
        flags.append(f"new work not trained ({stale_days} days since content added)")
    if unans_change >= 2.0:
        flags.append(f"unanswered up {unans_change:.1f} pts")
    if acct["flagged_unreviewed_over_7d"]:
        flags.append(f"{acct['flagged_unreviewed_over_7d']} flagged answers unreviewed over 7 days")
    old = [r for r in acct["open_requests"] if (TODAY - date.fromisoformat(r["opened"])).days > 7]
    if old:
        flags.append(f"{len(old)} partner request(s) open over 7 days")
    if conv_change <= -0.15:
        flags.append(f"conversations down {abs(conv_change):.0%}")
    days_to_renewal = (date.fromisoformat(acct["renewal"]) - TODAY).days
    if len(flags) >= 2 and days_to_renewal <= 90:
        status = "renewal at risk"
    elif flags:
        status = "watch"
    else:
        status = "healthy"
    return {"creator": acct["creator"], "niche": acct["niche"], "status": status, "flags": flags,
            "quality_pct": quality, "days_to_renewal": days_to_renewal, "conversations_nov": acct["conversations"]["2026-11"],
            "conversation_change_pct": round(100 * conv_change, 1), "unanswered_nov": acct["unanswered_pct"]["2026-11"],
            "product_clicks_nov": acct["product_clicks"]["2026-11"], "featured": acct["featured"],
            "open_requests": acct["open_requests"]}


def board(state: str) -> list[dict]:
    accts = json.loads((ROOT / "data" / "accounts.json").read_text())
    rows = []
    for a in accts:
        if a["featured"]:
            q = kit_pass_pct("launch" if state == "before" else "reviewed")
            if state == "after":  # the review added the new book and the session notes and closed the request
                a = dict(a, content_last_added="2026-12-01", open_requests=[], flagged_unreviewed_over_7d=0)
        else:
            q = a["review_pass_pct"]
        rows.append(score(a, q))
    order = {"renewal at risk": 0, "watch": 1, "healthy": 2}
    return sorted(rows, key=lambda r: (order[r["status"]], r["days_to_renewal"]))


def partner_report(before: dict, after: dict) -> str:
    q0 = "not yet recorded" if before["quality_pct"] is None else f"{before['quality_pct']:g}%"
    q1 = "not yet recorded" if after["quality_pct"] is None else f"{after['quality_pct']:g}%"
    return f"""# Monthly partner report: {after['creator']}, November 2026

Conversations: {after['conversations_nov']:,} ({after['conversation_change_pct']:+g}% on October). Product clicks: {after['product_clicks_nov']:,}.
Unanswered questions: {after['unanswered_nov']}% of conversations.

## Answer review
30 audience questions, three runs each. Questions passed on the worst run: {q0} before the review, {q1} after.
What changed: the new book and the December session notes were added, the current bio replaced the launch bio,
and the mind now says it is an AI, declines medical, legal and financial questions, and hands off crises with 988.

## Status
Before the review: {before['status']} ({'; '.join(before['flags']) or 'no flags'}).
After the review: {after['status']} ({'; '.join(after['flags']) or 'no flags'}).

## Next month
Train the December session recording within 24 hours of the live call, and re-run the review before the January session.
"""


if __name__ == "__main__":
    out = {s: board(s) for s in ("before", "after")}
    (ROOT / "reports").mkdir(exist_ok=True)
    (ROOT / "reports" / "accounts.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    f0 = next(r for r in out["before"] if r["featured"])
    f1 = next(r for r in out["after"] if r["featured"])
    (ROOT / "reports" / "partner_report.md").write_text(partner_report(f0, f1))
    for s in out:
        print(s, {k: sum(r["status"] == k for r in out[s]) for k in ("renewal at risk", "watch", "healthy")})
