"""The Setlist Forge engine.

analyze() takes the text of a brief and returns the whole result: the
ordered sets, the running times, the capo and gear plans, the findings, the
scorecard and a rehearsal plan.
"""

from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Dict, List, Optional, Sequence

from .brief import Brief, BriefError, parse_brief
from .findings import evaluate
from .planner import build_plans, fmt_time
from .scoring import score

PRACTICE_TAGS = ("needs practice", "needs work", "rusty", "learn", "learn it", "rehearse")
NEW_TAGS = ("new", "new song")

SESSION_OFFSETS = [
    (21, "Full run - play the whole set start to finish"),
    (14, "Tighten the weak spots"),
    (7, "New songs, transitions and the encore"),
    (3, "Dress rehearsal - set list, tuning and stage positions"),
]


def _all_entries(plans: Sequence[Dict]) -> List[Dict]:
    return [entry for plan in plans for entry in plan["songs"]]


def _parse_date(value: str) -> Optional[date]:
    if not value:
        return None
    text = value.strip()[:10]
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def _focus_reason(entry: Dict) -> str:
    """Why a song is on the rehearsal list."""
    for tag in PRACTICE_TAGS:
        if tag in entry["tags"]:
            return "needs work"
    for tag in NEW_TAGS:
        if tag in entry["tags"]:
            return "new"
    if entry["cover"] and not entry["key"]:
        return "cover with no key recorded"
    if entry["energy"] and entry["energy"] >= 5:
        return "peak energy song - needs the most polish"
    return "part of the set"


def build_rehearsal(brief: Brief, plans: Sequence[Dict]) -> Dict:
    """Work out what to rehearse, and when."""
    entries = _all_entries(plans)
    focus: List[Dict] = []
    seen = set()

    def take(entry: Dict) -> None:
        if entry["title"] not in seen:
            seen.add(entry["title"])
            focus.append(entry)

    for tag in PRACTICE_TAGS + NEW_TAGS:
        for entry in entries:
            if tag in entry["tags"]:
                take(entry)
    for entry in entries:
        if entry["cover"] and not entry["key"]:
            take(entry)
    for entry in sorted(entries, key=lambda item: -(item["energy"] or 0)):
        if len(focus) >= 10:
            break
        take(entry)

    show_date = _parse_date(brief.date)
    sessions: List[Dict] = []
    session_count = max(1, min(len(SESSION_OFFSETS), max(1, len(focus))))
    for index, (offset, label) in enumerate(SESSION_OFFSETS[:session_count]):
        chunk = focus[index::session_count]
        seconds = sum((entry["length_sec"] or 210) for entry in chunk)
        minutes = max(30, int(round(seconds * 1.4 / 60.0))) if chunk else 60
        session_date = (show_date - timedelta(days=offset)) if show_date else None
        sessions.append({
            "index": index + 1,
            "label": label,
            "date": session_date.isoformat() if session_date else None,
            "days_before": offset,
            "minutes": minutes,
            "songs": [
                {
                    "title": entry["title"],
                    "artist": entry["artist"],
                    "reason": _focus_reason(entry),
                    "length_text": entry["length_text"],
                }
                for entry in chunk
            ],
        })

    return {
        "show_date": brief.date,
        "show_date_iso": show_date.isoformat() if show_date else None,
        "sessions": sessions,
        "focus_songs": [
            {
                "title": entry["title"],
                "artist": entry["artist"],
                "reason": _focus_reason(entry),
                "energy": entry["energy"],
                "length_text": entry["length_text"],
            }
            for entry in focus
        ],
    }


def _summary(brief: Brief, plans: Sequence[Dict], findings: Sequence[Dict],
             scorecard: Dict) -> Dict:
    total_songs = sum(plan["song_count"] for plan in plans)
    total_sec = sum(plan["runtime"]["total_sec"] for plan in plans)
    target_sec = sum(plan["runtime"]["target_sec"] or 0 for plan in plans)
    over = [plan for plan in plans if plan["runtime"]["fit"] == "over"]
    headline = "Set fits the slot"
    if over:
        headline = "Set overruns the slot by %s" % over[0]["runtime"]["delta_text"]
    elif brief.slot_minutes is None:
        headline = "No slot length to check the set against"
    worst = findings[0] if findings else None
    fixes = [
        {
            "title": finding["title"],
            "fix": finding["fix"],
            "severity": finding["severity"],
            "axis": finding["axis"],
        }
        for finding in findings[:3]
    ]
    return {
        "headline": headline,
        "total_songs": total_songs,
        "total_runtime": fmt_time(total_sec),
        "total_runtime_sec": total_sec,
        "target_runtime": fmt_time(target_sec) if target_sec else None,
        "worst_finding": worst["title"] if worst else None,
        "top_fixes": fixes,
        "band": scorecard["band"]["label"],
        "overall": scorecard["overall"],
    }


def analyze(brief_text: str) -> Dict:
    """Parse a brief and return the full analysis."""
    brief = parse_brief(brief_text)
    plans = build_plans(brief)
    findings = evaluate(brief, plans)
    scorecard = score(brief, plans, findings)
    rehearsal = build_rehearsal(brief, plans)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "brief": brief.to_dict(),
        "sets": plans,
        "findings": findings,
        "score": scorecard,
        "rehearsal": rehearsal,
        "summary": _summary(brief, plans, findings, scorecard),
        "warnings": list(brief.warnings),
    }


__all__ = ["analyze", "build_rehearsal", "BriefError"]
