"""The rules engine for Setlist Forge.

Around fifty rules across five axes:

  runtime   - does the set fit the slot, including talk time?
  key       - does the voice move smoothly, and will it survive the set?
  energy    - does the crowd arc go somewhere?
  variety   - is the set too samey?
  readiness - is the band actually ready to play this?

Every finding carries the songs that triggered it and a concrete fix.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence

from .brief import Brief

AXES = [
    ("runtime", "Runtime & pacing", 25),
    ("key", "Key flow & vocal load", 20),
    ("energy", "Energy arc", 25),
    ("variety", "Variety & set balance", 15),
    ("readiness", "Readiness & logistics", 15),
]

SEVERITY_WEIGHTS = {
    "critical": 30,
    "high": 15,
    "medium": 8,
    "low": 3,
    "info": 0,
}

PRACTICE_TAGS = {"needs practice", "needs work", "rusty", "learn", "learn it", "rehearse"}
NEW_TAGS = {"new", "new song"}
FILLER_TAGS = {"filler", "optional", "maybe", "dupe", "drop"}


def _finding(rule_id: str, axis: str, severity: str, title: str, detail: str,
             fix: str, evidence: Optional[Sequence[str]] = None) -> Dict:
    return {
        "id": rule_id,
        "axis": axis,
        "severity": severity,
        "title": title,
        "detail": detail,
        "fix": fix,
        "evidence": list(evidence or []),
    }


def _entries(plans: Sequence[Dict]) -> List[Dict]:
    flat = []
    for plan in plans:
        for entry in plan["songs"]:
            flat.append(entry)
    return flat


def _stddev(values: Sequence[float]) -> float:
    if len(values) < 2:
        return 0.0
    mean = sum(values) / float(len(values))
    variance = sum((value - mean) ** 2 for value in values) / float(len(values))
    return variance ** 0.5


def _runtime_findings(brief: Brief, plans: Sequence[Dict], findings: List[Dict]) -> None:
    if brief.slot_minutes is None:
        findings.append(_finding(
            "runtime/no-slot", "runtime", "critical",
            "No slot length in the brief",
            "Without a slot length there is nothing to check the running time against, "
            "so the set could overrun the curfew by any amount.",
            "Add a line like 'Slot: 45' (minutes on stage) to the [Set] section.",
        ))
    if not brief.talk_provided:
        findings.append(_finding(
            "runtime/talk-assumed", "runtime", "low",
            "Talk time is an assumption, not a plan",
            "Talk time defaults to %d seconds between songs. Real banter, tuning up and "
            "audience noise usually adds more than that." % int(brief.talk_seconds),
            "Add 'Talk: 20' to the [Set] section so the running time is honest.",
        ))

    over_sets = []
    near_sets = []
    under_sets = []
    for plan in plans:
        runtime = plan["runtime"]
        if runtime["fit"] == "over":
            over_sets.append(plan)
        elif runtime["fit"] == "under":
            under_sets.append(plan)
        elif runtime["fit"] == "ok" and runtime["delta_sec"] is not None and 0 < runtime["delta_sec"] <= 120:
            near_sets.append(plan)

    if over_sets:
        worst = max(over_sets, key=lambda plan: plan["runtime"]["delta_sec"])
        findings.append(_finding(
            "runtime/over-curfew", "runtime", "critical",
            "Set overruns the slot",
            "%s runs %s over the %s slot with talk time included." % (
                worst["name"], worst["runtime"]["delta_text"], worst["runtime"]["target_text"]),
            "Use the trim plan on that set to drop the listed songs, or cut talk time.",
            [worst["name"]],
        ))
    if near_sets:
        plan = near_sets[0]
        findings.append(_finding(
            "runtime/near-curfew", "runtime", "medium",
            "Set finishes right on the curfew",
            "%s finishes with only %s to spare. One slow sound check or an encore request "
            "turns that into an overrun." % (plan["name"], plan["runtime"]["delta_text"]),
            "Bank a cut song: the trim plan marks the least valuable ones to drop.",
            [plan["name"]],
        ))
    if under_sets:
        plan = under_sets[0]
        findings.append(_finding(
            "runtime/under-curfew", "runtime", "low",
            "Set leaves a chunk of the slot empty",
            "%s is %s shorter than the slot." % (plan["name"], plan["runtime"]["delta_text"]),
            "Add one more song or a longer one, or use the space for banter and a second encore.",
            [plan["name"]],
        ))
    if len(over_sets) and len(under_sets):
        findings.append(_finding(
            "runtime/set-imbalance", "runtime", "medium",
            "Sets are unbalanced against each other",
            "One set overruns while another finishes early. The material is not spread evenly.",
            "Move a song from the long set to the short one, or rebalance with 'Sets: 2'.",
            [plan["name"] for plan in over_sets + under_sets],
        ))

    missing_length = [entry["title"] for entry in _entries(plans) if entry["length_sec"] is None]
    if missing_length:
        findings.append(_finding(
            "runtime/missing-lengths", "runtime", "high",
            "Song lengths are missing, so the running time is a guess",
            "%d song(s) have no length recorded, which makes the running time unreliable "
            "in every other rule on this axis." % len(missing_length),
            "Add the length of each song, for example '3:22'.",
            missing_length,
        ))

    encore_songs = [entry for entry in _entries(plans) if "encore" in entry["tags"]]
    if brief.encore and not encore_songs:
        findings.append(_finding(
            "runtime/no-encore", "runtime", "medium",
            "No encore song",
            "The brief asks for an encore but no song is marked as one, so there is "
            "nothing to go back out and play.",
            "Tag one song with 'encore' in its notes column.",
        ))
    for entry in encore_songs:
        plan = next((p for p in plans if entry in p["songs"]), None)
        if plan and entry is not plan["songs"][-1]:
            findings.append(_finding(
                "runtime/encore-not-last", "runtime", "high",
                "Encore song is not the last song",
                "%s is marked as the encore but sits at position %d of %s." % (
                    entry["title"], entry["position"], plan["name"]),
                "Move the encore to the end - the setlist order already tries to do this.",
                [entry["title"]],
            ))

    long_songs = [entry["title"] for entry in _entries(plans)
                  if entry["length_sec"] and entry["length_sec"] >= 330]
    if len(long_songs) >= 2:
        findings.append(_finding(
            "runtime/ballad-drag", "runtime", "medium",
            "Several very long songs in one set",
            "%d songs run 5:30 or longer. Long material in the middle of a short slot is "
            "where sets lose the room." % len(long_songs),
            "Spread the long songs across sets, or shorten the set by cutting one.",
            long_songs,
        ))

    for plan in plans:
        fillers = [entry["title"] for entry in plan["songs"]
                   if any(tag in FILLER_TAGS for tag in entry["tags"])]
        if plan["song_count"] >= 12 and not fillers:
            findings.append(_finding(
                "runtime/no-fillers", "runtime", "low",
                "No filler songs marked in a long set",
                "%s has %d songs and none of them is marked as a cuttable filler." % (
                    plan["name"], plan["song_count"]),
                "Mark one or two songs as 'filler' so the trim plan knows what to drop.",
                [plan["name"]],
            ))


def _key_findings(brief: Brief, plans: Sequence[Dict], findings: List[Dict]) -> None:
    entries = _entries(plans)
    keyed = [entry for entry in entries if entry["key"]]
    if not keyed:
        findings.append(_finding(
            "key/no-keys", "key", "critical",
            "No keys recorded",
            "Without keys there is no way to check the vocal flow, no capo plan and no "
            "warning about the songs that will hurt to sing.",
            "Add the key of each song, for example 'Gm' or 'Bb'.",
        ))
        return

    unkeyed = [entry["title"] for entry in entries if not entry["key"]]
    if unkeyed:
        findings.append(_finding(
            "key/missing-keys", "key", "medium",
            "Some songs have no key",
            "%d song(s) have no key recorded, so they are skipped by the key flow check." % len(unkeyed),
            "Add the key for those songs before printing the setlist for the band.",
            unkeyed,
        ))

    big_moves = []
    workables = []
    for plan in plans:
        for entry in plan["songs"]:
            flow = entry.get("flow")
            if not flow:
                continue
            if flow["weight"] >= 8:
                big_moves.append((entry, flow))
            elif flow["weight"] == 3:
                workables.append((entry, flow))
    if big_moves:
        titles = [entry["title"] for entry, _ in big_moves]
        worst = big_moves[0]
        findings.append(_finding(
            "key/big-leap", "key", "high",
            "Big vocal leaps between songs",
            "%d transition(s) move the voice by six semitones or more. The worst is into "
            "%s (%s, %d semitones)." % (
                len(big_moves), worst[0]["title"], worst[1]["label"], worst[1]["delta"]),
            "Transpose the second song a step or two, or move it next to a song in a "
            "nearby key.",
            titles,
        ))
    if workables:
        findings.append(_finding(
            "key/workable-leaps", "key", "low",
            "A few workable key changes",
            "%d transition(s) move the voice by three or four semitones. Singable, but "
            "worth a count-in." % len(workables),
            "Check those transitions in rehearsal - they are the ones that wobble live.",
            [entry["title"] for entry, _ in workables],
        ))

    far_from_home = [entry for entry in keyed
                      if entry.get("delta_from_home") is not None and entry["delta_from_home"] > 7]
    if far_from_home:
        findings.append(_finding(
            "key/far-from-home", "key", "medium",
            "Songs far from the singer's home key",
            "The home key is %s. %d song(s) sit more than seven semitones away from it, "
            "which is a lot of reaching." % (
                keyed[0]["home_key"] or "unknown", len(far_from_home)),
            "Use the capo plan to pull those songs back towards the home key.",
            [entry["title"] for entry in far_from_home],
        ))

    high = [entry["title"] for entry in keyed if entry["strain"] == "high"]
    low = [entry["title"] for entry in keyed if entry["strain"] == "low"]
    if high:
        findings.append(_finding(
            "key/high-strain", "key", "high",
            "Songs that will strain the voice",
            "%d song(s) have a chorus top near or above G5: %s." % (
                len(high), ", ".join(entry["title"] for entry in keyed if entry["strain"] == "high")),
            "Transpose down a tone or two, or move them early in the set before the "
            "voice is tired.",
            high,
        ))
    if low:
        findings.append(_finding(
            "key/low-strain", "key", "medium",
            "Songs that sit too low to carry a room",
            "%d song(s) top out around F4 or below. They lose energy in a loud room." % len(low),
            "Transpose up a tone or two, or move them earlier in the set.",
            low,
        ))

    for plan in plans:
        if plan["vocal"]["high_strain"] >= 3:
            findings.append(_finding(
                "key/strain-burden", "key", "medium",
                "Too many high-strain songs in one set",
                "%s asks for %d songs that top out near G5 or above." % (
                    plan["name"], plan["vocal"]["high_strain"]),
                "Transpose one of them down, or spread them between the sets.",
                [plan["name"]],
            ))

    for plan in plans:
        if len(plan["capo_positions"]) >= 4:
            findings.append(_finding(
                "key/capo-churn", "key", "medium",
                "Too many capo positions in one set",
                "%s uses %d different capo positions (%d change mid-set). Every change "
                "is a chance to fumble on stage." % (
                    plan["name"], len(plan["capo_positions"]), plan["capo_switches"]),
                "Group songs by capo position and transpose one or two instead.",
                [plan["name"]],
            ))
    transposed = [entry["title"] for entry in keyed if entry.get("transpose_down")]
    if len(transposed) >= 3:
        findings.append(_finding(
            "key/many-transpositions", "key", "medium",
            "Several songs need their charts transposed",
            "%d song(s) sit above the home key, so the charts have to come down a step or "
            "two before the show. Transposing on the night is how sets go wrong." % len(transposed),
            "Sort the charts before the show and mark the new key on each one.",
            transposed,
        ))

    flips = 0
    for plan in plans:
        modes = [entry["key_mode"] for entry in plan["songs"] if entry["key_mode"]]
        for index in range(1, len(modes)):
            if modes[index] != modes[index - 1]:
                flips += 1
    if flips >= 3:
        findings.append(_finding(
            "key/mode-flip", "key", "low",
            "The set flips between major and minor a lot",
            "%d mode changes across the set. It can feel restless." % flips,
            "Group the minor songs together, or lean into it deliberately.",
        ))

    same_run = []
    for plan in plans:
        run = 1
        for index in range(1, len(plan["songs"])):
            before = plan["songs"][index - 1]
            after = plan["songs"][index]
            if before["key"] and after["key"] and before["key"] == after["key"]:
                run += 1
                if run == 3:
                    same_run.append(after["title"])
            else:
                run = 1
    if same_run:
        findings.append(_finding(
            "key/same-key-run", "key", "low",
            "Three songs in a row in the same key",
            "Repeating a key that often flattens the lift between songs.",
            "Break the run with a song in a nearby key.",
            same_run,
        ))


def _energy_findings(brief: Brief, plans: Sequence[Dict], findings: List[Dict]) -> None:
    entries = _entries(plans)
    rated = [entry for entry in entries if entry["energy"] is not None]
    if not rated:
        findings.append(_finding(
            "energy/no-data", "energy", "critical",
            "No energy ratings",
            "Without energy ratings the setlist cannot be shaped into an arc - the tool "
            "has nothing to build the order around.",
            "Rate each song 1 (sparse) to 5 (peak), or use words like 'high' and 'ballad'.",
        ))
        return

    for plan in plans:
        values = [entry["energy"] for entry in plan["songs"] if entry["energy"] is not None]
        if not values:
            continue
        if _stddev(values) < 0.6:
            findings.append(_finding(
                "energy/flat-arc", "energy", "high",
                "Every song is the same energy",
                "The energy ratings in %s barely move (spread %.1f). A set with no "
                "dynamic shape is a set with no arc." % (plan["name"], _stddev(values)),
                "Push the last third of the set up to 5 and open around 3.",
                [plan["name"]],
            ))
        if max(values) < 4:
            findings.append(_finding(
                "energy/no-peak", "energy", "high",
                "The set never peaks",
                "The highest energy in %s is %d. There is no moment the room lifts for." % (
                    plan["name"], max(values)),
                "Promote one strong song to 5 and place it in the last third.",
                [plan["name"]],
            ))
        peak_value = max(values)
        peak_index = max(index for index, value in enumerate(values) if value == peak_value)
        if peak_index < len(values) / 2.0 and len(values) >= 4:
            findings.append(_finding(
                "energy/peak-early", "energy", "medium",
                "The peak lands too early",
                "The strongest song in %s is at position %d of %d, so the set spends its "
                "climax early." % (plan["name"], peak_index + 1, len(values)),
                "Swap it with a later song so the room peaks near the end.",
                [plan["name"]],
            ))
        if values and values[0] >= 5:
            findings.append(_finding(
                "energy/opener-too-hot", "energy", "medium",
                "The opener is the loudest song in the set",
                "Opening at full energy spends the top of the range in the first minute.",
                "Open with a 3 and build.",
                [plan["name"]],
            ))
        if values and values[-1] <= 3:
            findings.append(_finding(
                "energy/weak-closer", "energy", "high",
                "The set ends flat",
                "The last song in %s has energy %d. Sets that end low get forgotten." % (
                    plan["name"], values[-1]),
                "Close on a 4 or 5, or put the encore before a quiet final number.",
                [plan["name"]],
            ))
        for index in range(1, len(values)):
            if abs(values[index] - values[index - 1]) >= 3:
                findings.append(_finding(
                    "energy/abrupt-jump", "energy", "medium",
                    "Big jumps in energy between songs",
                    "%s jumps from %d to %d between positions %d and %d." % (
                        plan["name"], values[index - 1], values[index], index, index + 1),
                    "Put one mid-energy song between them.",
                    [plan["name"]],
                ))
                break
        middle_start = int(len(values) * 0.3)
        middle_end = max(middle_start + 1, int(len(values) * 0.7))
        for index in range(middle_start, middle_end - 1):
            if values[index] <= 2 and values[index + 1] <= 2:
                findings.append(_finding(
                    "energy/dead-spot", "energy", "medium",
                    "The middle of the set sags",
                    "Two low-energy songs sit back to back in the middle third of %s." % plan["name"],
                    "Move one of them into the opening ramp.",
                    [plan["name"]],
                ))
                break
        hot_run = 1
        for index in range(1, len(values)):
            if values[index] >= 4 and values[index - 1] >= 4:
                hot_run += 1
            else:
                hot_run = 1
            if hot_run == 5:
                findings.append(_finding(
                    "energy/long-hot-run", "energy", "low",
                    "A long run of high-energy songs",
                    "Five songs in a row at energy 4 or above. The room stops peaking when "
                    "everything is at the top.",
                    "Drop one of them to a 3 to give the run a shape.",
                    [plan["name"]],
                ))
                break

    encore_entries = [entry for entry in entries if "encore" in entry["tags"]]
    for entry in encore_entries:
        peak = max((item["energy"] for item in rated if item["energy"] is not None), default=0)
        if entry["energy"] is not None and peak and entry["energy"] < peak:
            findings.append(_finding(
                "energy/encore-weak", "energy", "medium",
                "The encore is weaker than the peak",
                "%s is the encore at energy %d while the set peaks at %d." % (
                    entry["title"], entry["energy"], peak),
                "Swap the encore for the strongest song you have.",
                [entry["title"]],
            ))


def _variety_findings(brief: Brief, plans: Sequence[Dict], findings: List[Dict]) -> None:
    entries = _entries(plans)
    for plan in plans:
        adjacent = []
        for index in range(1, len(plan["songs"])):
            before = plan["songs"][index - 1]
            after = plan["songs"][index]
            if before["artist"] and after["artist"] \
                    and before["artist"].lower() == after["artist"].lower():
                adjacent.append(after["title"])
        if adjacent:
            findings.append(_finding(
                "variety/same-artist-adjacent", "variety", "high",
                "Two songs by the same artist back to back",
                "%d transition(s) in %s put the same artist twice in a row." % (
                    len(adjacent), plan["name"]),
                "Separate them with a song by someone else.",
                adjacent,
            ))

    artists = [entry["artist"] for entry in entries if entry["artist"]]
    if artists:
        counts = {}
        for artist in artists:
            counts[artist] = counts.get(artist, 0) + 1
        top_artist, top_count = max(counts.items(), key=lambda item: item[1])
        if len(artists) >= 5 and top_count / float(len(artists)) > 0.4:
            findings.append(_finding(
                "variety/artist-domination", "variety", "medium",
                "One artist dominates the set",
                "%s appears in %d of %d songs." % (top_artist, top_count, len(artists)),
                "Trade one of those for a different artist.",
                [top_artist],
            ))

    for plan in plans:
        monotony = 0
        for index in range(1, len(plan["songs"])):
            before = plan["songs"][index - 1]
            after = plan["songs"][index]
            if before["bpm"] and after["bpm"] and abs(after["bpm"] - before["bpm"]) <= 10:
                monotony += 1
            else:
                monotony = 0
            if monotony >= 2:
                findings.append(_finding(
                    "variety/tempo-monotony", "variety", "medium",
                    "Three songs in a row at the same tempo",
                    "In %s the tempo barely changes across three songs, which makes the "
                    "set feel like one long song." % plan["name"],
                    "Put a faster or slower song in the middle.",
                    [plan["name"]],
                ))
                break

    if entries:
        covers = [entry["title"] for entry in entries if entry["cover"]]
        if len(covers) == len(entries):
            findings.append(_finding(
                "variety/all-covers", "variety", "medium",
                "Every song is a cover",
                "A set of only covers puts all of your weight on the original keys and "
                "on arrangements you do not control.",
                "Include at least one song the band owns outright.",
                covers[:6],
            ))
        elif covers and not (len(entries) - len(covers)):
            findings.append(_finding(
                "variety/no-originals", "variety", "low",
                "No original material in the set",
                "Every song is a cover - the band owns none of this material.",
                "Consider adding one original.",
            ))

    titles = {}
    for entry in entries:
        titles.setdefault(entry["title"].strip().lower(), []).append(entry["title"])
    duplicates = [value[0] for value in titles.values() if len(value) > 1]
    if duplicates:
        findings.append(_finding(
            "variety/duplicate-title", "variety", "medium",
            "The same song appears twice",
            "%d title(s) appear more than once in the set." % len(duplicates),
            "Remove the accidental duplicate before printing the setlist.",
            duplicates,
        ))

    for plan in plans:
        if plan["song_count"] < 4:
            findings.append(_finding(
                "variety/too-short", "variety", "low",
                "Very few songs in this set",
                "%s has %d song(s), which is too few to shape an arc." % (
                    plan["name"], plan["song_count"]),
                "Add more material or merge the sets.",
                [plan["name"]],
            ))
        elif plan["song_count"] > 20:
            findings.append(_finding(
                "variety/too-long", "variety", "low",
                "A lot of songs in one set",
                "%s has %d songs. Long sets lose the room before the end." % (
                    plan["name"], plan["song_count"]),
                "Move material into a second set.",
                [plan["name"]],
            ))

    gear_labels = set()
    for plan in plans:
        for entry in plan["gear"]:
            gear_labels.add(entry["label"])
    if len(gear_labels) > 8:
        findings.append(_finding(
            "variety/gear-drift", "variety", "low",
            "The stage setup keeps changing",
            "%d different gear requirements across the set." % len(gear_labels),
            "Group songs by setup, or move the odd instrument into another set.",
        ))

    for plan in plans:
        for index in range(1, len(plan["songs"])):
            before = plan["songs"][index - 1]
            after = plan["songs"][index]
            if before["key"] and after["key"] and before["key"] == after["key"] \
                    and before["bpm"] and after["bpm"] \
                    and abs(before["bpm"] - after["bpm"]) <= 5:
                findings.append(_finding(
                    "variety/clone-pair", "variety", "low",
                    "Two songs with the same key and tempo",
                    "%s and %s sit in the same key at the same tempo." % (
                        before["title"], after["title"]),
                    "Swap one of them or change the arrangement tempo.",
                    [before["title"], after["title"]],
                ))
                break

    long_set = [plan for plan in plans if plan["runtime"]["total_sec"] >= 2400]
    for plan in long_set:
        instrumentals = [entry for entry in plan["songs"]
                         if any(tag in ("instrumental", "solo", "break") for tag in entry["tags"])]
        if not instrumentals:
            findings.append(_finding(
                "variety/no-instrumental", "variety", "low",
                "No instrumental moment in a long set",
                "%s runs %s with no instrumental break marked." % (
                    plan["name"], plan["runtime"]["total_text"]),
                "An instrumental gives the band a breather and the crowd something else.",
                [plan["name"]],
            ))


def _readiness_findings(brief: Brief, plans: Sequence[Dict], findings: List[Dict]) -> None:
    entries = _entries(plans)
    practice = [entry["title"] for entry in entries
                if any(tag in PRACTICE_TAGS for tag in entry["tags"])]
    if practice:
        findings.append(_finding(
            "readiness/needs-practice", "readiness", "high",
            "Songs in the set are not ready",
            "%d song(s) are marked as needing work. Those are the songs that decide "
            "whether the set is finished." % len(practice),
            "Work these first - the rehearsal plan puts them at the top.",
            practice,
        ))
    fresh = [entry["title"] for entry in entries if any(tag in NEW_TAGS for tag in entry["tags"])]
    if fresh:
        findings.append(_finding(
            "readiness/new-songs", "readiness", "medium",
            "New material in the set",
            "%d song(s) are new. New songs are where sets fall apart." % len(fresh),
            "Rehearse them early and often, or drop one if the date is close.",
            fresh,
        ))

    missing_bpm = [entry["title"] for entry in entries if not entry["bpm"]]
    if missing_bpm and len(missing_bpm) < len(entries):
        findings.append(_finding(
            "readiness/missing-bpm", "readiness", "low",
            "Missing tempos",
            "%d song(s) have no tempo recorded, so there is no click track plan." % len(missing_bpm),
            "Add the tempo for each song.",
            missing_bpm,
        ))

    cover_no_key = [entry["title"] for entry in entries if entry["cover"] and not entry["key"]]
    if cover_no_key:
        findings.append(_finding(
            "readiness/cover-no-key", "readiness", "high",
            "Covers with no key",
            "%d cover(s) have no key recorded. A cover in the wrong key is the classic "
            "mid-set disaster." % len(cover_no_key),
            "Record the key - ideally the original key - for every cover.",
            cover_no_key,
        ))

    if not brief.date:
        findings.append(_finding(
            "readiness/no-date", "readiness", "medium",
            "No show date",
            "Without a date there is no rehearsal calendar and no countdown to the night.",
            "Add a line like 'Date: 2026-12-04'.",
        ))
    if not brief.venue:
        findings.append(_finding(
            "readiness/no-venue", "readiness", "low",
            "No venue",
            "The venue is not recorded, so load-in and curfew notes have nothing to hang on.",
            "Add a line like 'Venue: The Rusty Nail'.",
        ))
    if not brief.band:
        findings.append(_finding(
            "readiness/no-band", "readiness", "info",
            "No band name",
            "The brief does not say who is playing. It is the one field the setlist print "
            "is missing.",
            "Add a line like 'Band: The Nightjar Trio'.",
        ))


def evaluate(brief: Brief, plans: Sequence[Dict]) -> List[Dict]:
    """Run every rule and return the findings, worst first."""
    findings: List[Dict] = []
    _runtime_findings(brief, plans, findings)
    _key_findings(brief, plans, findings)
    _energy_findings(brief, plans, findings)
    _variety_findings(brief, plans, findings)
    _readiness_findings(brief, plans, findings)
    order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
    findings.sort(key=lambda item: (order.get(item["severity"], 5), item["id"]))
    return findings
