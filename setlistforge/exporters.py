"""Exports for Setlist Forge: Markdown setlist, CSV, JSON and an iCalendar
rehearsal plan.

The Markdown export is the thing a band actually prints and carries: the
running time, the capo plan, the gear list and the songs in order.
"""

from __future__ import annotations

import csv
import io
import json
from datetime import date, datetime
from typing import Dict, List, Optional, Sequence


def _slot_note(brief: Dict) -> str:
    slot = brief.get("slot_minutes")
    if not slot:
        return "no slot length given"
    sets = max(1, int(brief.get("sets") or 1))
    if sets == 1:
        return "%g min on stage" % float(slot)
    return "%g min on stage, %d sets of %g min" % (float(slot), sets, float(slot) / sets)


def _song_label(entry: Dict) -> str:
    if entry.get("artist"):
        return "%s - %s" % (entry["title"], entry["artist"])
    return entry["title"]


def to_markdown(result: Dict) -> str:
    """Render the whole analysis as a printable setlist."""
    brief = result.get("brief", {})
    score = result.get("score", {})
    lines: List[str] = []
    lines.append("# %s" % (brief.get("name") or "Setlist"))
    lines.append("")
    lines.append("- Venue: %s" % (brief.get("venue") or "not given"))
    lines.append("- Date: %s" % (brief.get("date") or "not given"))
    lines.append("- Band: %s" % (brief.get("band") or "not given"))
    lines.append("- Slot: %s" % _slot_note(brief))
    lines.append("- Style: %s" % (brief.get("style") or "not given"))
    if brief.get("home_key"):
        lines.append("- Home key: %s" % brief["home_key"])
    lines.append("- Talk time: %g s between songs" % float(brief.get("talk_seconds") or 0))
    lines.append("")
    lines.append("**Score %s/100 - %s**" % (score.get("overall"), score.get("band", {}).get("label", "")))
    for axis in score.get("axes", []):
        lines.append("- %s: %d/100" % (axis["label"], axis["score"]))
    lines.append("")

    for plan in result.get("sets", []):
        runtime = plan["runtime"]
        lines.append("## %s - %d songs, %s%s" % (
            plan["name"], plan["song_count"], runtime["total_text"],
            " (target %s)" % runtime["target_text"] if runtime.get("target_text") else "",
        ))
        lines.append("")
        lines.append("| # | Song | Artist | Key | To home key | BPM | Length | Energy |")
        lines.append("|---|------|--------|-----|-------------|-----|--------|--------|")
        for entry in plan["songs"]:
            if entry.get("capo") is not None and entry["capo"] > 0:
                key_move = "capo %d" % entry["capo"]
            elif entry.get("transpose_down"):
                key_move = "down %d st" % entry["transpose_down"]
            else:
                key_move = "-"
            lines.append("| %d | %s | %s | %s | %s | %s | %s | %s |" % (
                entry["position"],
                entry["title"],
                entry.get("artist") or "",
                entry.get("key") or "?",
                key_move,
                entry.get("bpm") or "",
                entry.get("length_text") or "",
                entry.get("energy") if entry.get("energy") is not None else "",
            ))
        lines.append("")
        lines.append("### Running time")
        lines.append("")
        lines.append("- Music: %s" % runtime["music_text"])
        lines.append("- Talk and gaps: %s" % runtime["talk_text"])
        lines.append("- Total on stage: %s%s" % (
            runtime["total_text"],
            " (target %s)" % runtime["target_text"] if runtime.get("target_text") else "",
        ))
        if runtime.get("fit") == "over":
            lines.append("- Over the slot by %s" % runtime["delta_text"])
        elif runtime.get("fit") == "under":
            lines.append("- %s under the slot" % runtime["delta_text"])
        lines.append("")

        if plan.get("gear"):
            lines.append("### Gear")
            lines.append("")
            for gear in plan["gear"]:
                lines.append("- %s - %d song(s): %s" % (
                    gear["label"], gear["count"], ", ".join(gear["songs"])))
            lines.append("")

        if plan.get("trim", {}).get("needed"):
            lines.append("### Trim plan")
            lines.append("")
            lines.append("- The set runs %s over. Drop: %s" % (
                plan["trim"]["over_text"], ", ".join(plan["trim"]["drop"])))
            lines.append("- That lands the set at %s" % plan["trim"]["result_text"])
            lines.append("")

    findings = result.get("findings", [])
    if findings:
        lines.append("## What to fix")
        lines.append("")
        for finding in findings:
            lines.append("### %s (%s)" % (finding["title"], finding["severity"]))
            lines.append("")
            lines.append(finding["detail"])
            lines.append("")
            lines.append("**Fix:** %s" % finding["fix"])
            if finding.get("evidence"):
                lines.append("")
                lines.append("In: %s" % ", ".join(finding["evidence"][:8]))
            lines.append("")

    rehearsal = result.get("rehearsal", {})
    if rehearsal.get("sessions"):
        lines.append("## Rehearsal plan")
        lines.append("")
        for session in rehearsal["sessions"]:
            when = session["date"] or "session %d" % session["index"]
            lines.append("### %s - %s (%d min)" % (when, session["label"], session["minutes"]))
            lines.append("")
            for song in session["songs"]:
                lines.append("- %s%s - %s" % (
                    song["title"],
                    " (%s)" % song["artist"] if song.get("artist") else "",
                    song["reason"],
                ))
            lines.append("")

    lines.append("")
    lines.append("Generated by Setlist Forge on %s." % result.get("generated_at", ""))
    lines.append("")
    return "\n".join(lines)


def to_csv(result: Dict) -> str:
    """One row per song, in setlist order."""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow([
        "set", "position", "title", "artist", "key", "capo", "transpose_down",
        "bpm", "length_sec", "length", "energy", "cumulative", "cover", "tags", "notes",
    ])
    for plan in result.get("sets", []):
        for entry in plan["songs"]:
            writer.writerow([
                plan["index"],
                entry["position"],
                entry["title"],
                entry.get("artist") or "",
                entry.get("key") or "",
                entry.get("capo") if entry.get("capo") is not None else "",
                entry.get("transpose_down") or "",
                entry.get("bpm") or "",
                entry.get("length_sec") if entry.get("length_sec") is not None else "",
                entry.get("length_text") or "",
                entry.get("energy") if entry.get("energy") is not None else "",
                entry.get("cumulative_text") or "",
                "yes" if entry.get("cover") else "",
                "; ".join(entry.get("tags") or []),
                entry.get("notes") or "",
            ])
    return buffer.getvalue()


def to_json(result: Dict) -> str:
    return json.dumps(result, indent=2, ensure_ascii=False)


def _ics_stamp(text: str) -> str:
    try:
        parsed = datetime.strptime(text, "%Y-%m-%d")
    except (ValueError, TypeError):
        return ""
    return parsed.strftime("%Y%m%d")


def _ics_escape(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace(";", "\\;").replace(",", "\\,").replace("\n", "\\n")


def to_ics(result: Dict) -> str:
    """A calendar with the show and the rehearsal sessions."""
    brief = result.get("brief", {})
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Setlist Forge//Setlist and rehearsal plan//EN",
        "CALSCALE:GREGORIAN",
    ]
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    rehearsal = result.get("rehearsal", {})

    show_stamp = _ics_stamp(brief.get("date", ""))
    if show_stamp:
        lines.extend([
            "BEGIN:VEVENT",
            "UID:setlist-forge-show-%s@local" % show_stamp,
            "DTSTAMP:%s" % stamp,
            "DTSTART;VALUE=DATE:%s" % show_stamp,
            "DTEND;VALUE=DATE:%s" % show_stamp,
            "SUMMARY:%s" % _ics_escape(brief.get("name") or "Show"),
            "LOCATION:%s" % _ics_escape(brief.get("venue") or ""),
            "DESCRIPTION:%s" % _ics_escape(
                "Slot: %s. Band: %s." % (_slot_note(brief), brief.get("band") or "not given")),
            "END:VEVENT",
        ])

    for session in rehearsal.get("sessions", []):
        session_stamp = _ics_stamp(session.get("date") or "")
        if not session_stamp:
            continue
        songs = "; ".join(song["title"] for song in session.get("songs", []))
        lines.extend([
            "BEGIN:VEVENT",
            "UID:setlist-forge-rehearsal-%s-%s@local" % (session_stamp, session["index"]),
            "DTSTAMP:%s" % stamp,
            "DTSTART;VALUE=DATE:%s" % session_stamp,
            "DTEND;VALUE=DATE:%s" % session_stamp,
            "SUMMARY:Rehearsal %d - %s" % (session["index"], _ics_escape(session["label"])),
            "DESCRIPTION:%s" % _ics_escape(
                "%s (%d min). Focus: %s" % (
                    session["label"], session["minutes"], songs or "full run")),
            "END:VEVENT",
        ])

    lines.append("END:VCALENDAR")
    return "\n".join(lines) + "\n"


EXPORTERS = {
    "markdown": ("text/markdown", "md"),
    "csv": ("text/csv", "csv"),
    "json": ("application/json", "json"),
    "ics": ("text/calendar", "ics"),
}


def render(result: Dict, fmt: str) -> Optional[str]:
    """Render one of the export formats, or None for an unknown format."""
    fmt = (fmt or "").lower()
    if fmt in ("markdown", "md"):
        return to_markdown(result)
    if fmt == "csv":
        return to_csv(result)
    if fmt == "json":
        return to_json(result)
    if fmt in ("ics", "ical", "calendar"):
        return to_ics(result)
    return None
