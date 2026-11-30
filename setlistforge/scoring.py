"""Scoring for Setlist Forge.

Five weighted axes, then structural caps.  The caps matter: a set with no
slot length cannot score well on runtime no matter how few findings it has,
because the tool simply does not know if it fits.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .brief import Brief
from .findings import AXES, SEVERITY_WEIGHTS

BANDS = [
    (85, "stage_ready", "Stage ready"),
    (72, "solid_set", "Solid set"),
    (56, "needs_work", "Needs work"),
    (0, "rehearsal_required", "Rehearsal required"),
]

SEVERITY_ORDER = ["critical", "high", "medium", "low", "info"]


def band_for(score: float) -> Dict:
    for threshold, key, label in BANDS:
        if score >= threshold:
            return {"key": key, "label": label}
    return {"key": "rehearsal_required", "label": "Rehearsal required"}


def _structural_caps(brief: Brief, plans: Sequence[Dict]) -> List[Dict]:
    """Caps that stop a score from looking better than the evidence allows."""
    caps: List[Dict] = []
    entries = [entry for plan in plans for entry in plan["songs"]]
    song_count = len(entries)
    missing_length = sum(1 for entry in entries if entry["length_sec"] is None)
    keyed = sum(1 for entry in entries if entry["key"])
    rated = sum(1 for entry in entries if entry["energy"] is not None)

    if brief.slot_minutes is None:
        caps.append({
            "reason": "No slot length in the brief, so the running time cannot be checked",
            "axis": "runtime", "axis_cap": 35, "overall_cap": 55,
        })
    if song_count and missing_length / float(song_count) >= 0.25:
        caps.append({
            "reason": "%d of %d songs have no length recorded" % (missing_length, song_count),
            "axis": "runtime", "axis_cap": 45, "overall_cap": 62,
        })
    if any(plan["runtime"]["fit"] == "over" for plan in plans):
        caps.append({
            "reason": "The set overruns the slot",
            "axis": "runtime", "axis_cap": 35, "overall_cap": 58,
        })
    if keyed == 0:
        caps.append({
            "reason": "No keys recorded",
            "axis": "key", "axis_cap": 30, "overall_cap": 55,
        })
    if rated == 0:
        caps.append({
            "reason": "No energy ratings",
            "axis": "energy", "axis_cap": 40, "overall_cap": 60,
        })
    if song_count < 3:
        caps.append({
            "reason": "Only %d song(s) to judge" % song_count,
            "axis": None, "axis_cap": None, "overall_cap": 45,
        })
    return caps


def score(brief: Brief, plans: Sequence[Dict], findings: Sequence[Dict]) -> Dict:
    """Build the 0-100 scorecard."""
    axes: List[Dict] = []
    for key, label, weight in AXES:
        deductions = 0
        count = 0
        for finding in findings:
            if finding["axis"] != key:
                continue
            count += 1
            deductions += SEVERITY_WEIGHTS.get(finding["severity"], 0)
        axes.append({
            "key": key,
            "label": label,
            "weight": weight,
            "score": max(0, 100 - deductions),
            "finding_count": count,
            "capped": False,
        })

    caps = _structural_caps(brief, plans)
    for cap in caps:
        if cap["axis"]:
            for axis in axes:
                if axis["key"] == cap["axis"]:
                    axis["score"] = min(axis["score"], cap["axis_cap"])
                    axis["capped"] = True

    total_weight = float(sum(axis["weight"] for axis in axes)) or 1.0
    overall = sum(axis["score"] * axis["weight"] for axis in axes) / total_weight
    overall_cap = min([cap["overall_cap"] for cap in caps], default=100)
    capped = overall > overall_cap
    overall = min(overall, overall_cap)

    counts = {severity: 0 for severity in SEVERITY_ORDER}
    for finding in findings:
        counts[finding["severity"]] = counts.get(finding["severity"], 0) + 1

    return {
        "overall": int(round(overall)),
        "band": band_for(overall),
        "axes": axes,
        "caps": caps,
        "capped": capped,
        "finding_counts": counts,
        "finding_total": len(findings),
    }
