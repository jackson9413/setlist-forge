"""Setlist construction for Setlist Forge.

Three jobs:

1. Partition the song list into sets (one set, or a balanced split when the
   brief asks for two or more).
2. Order every set for the things that actually matter on stage - energy
   arc, key flow, artist variety, tempo variety - using a deterministic
   simulated-annealing search so the same brief always gives the same
   setlist.
3. Turn the order into the practical extras: running time with talk time
   included, a capo plan, the gear list, the vocal load and a trim plan
   for sets that overrun the slot.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Optional, Sequence

from .brief import Brief, Song
from .music import (
    capo_advice,
    capo_for,
    ceiling_midi,
    flow_advice,
    midi_note_name,
    modal_home_key,
    strain_for,
    strain_label,
)

SEED = 20261129
DEFAULT_LENGTH_SEC = 210   # used when a song has no length recorded
ANNEAL_ITERATIONS = 6000


def fmt_time(seconds: Optional[float]) -> str:
    """Format seconds as m:ss (or h:mm:ss past an hour)."""
    if seconds is None:
        return "--:--"
    total = int(round(seconds))
    sign = "-" if total < 0 else ""
    total = abs(total)
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return "%s%d:%02d:%02d" % (sign, hours, minutes, secs)
    return "%s%d:%02d" % (sign, minutes, secs)


def ideal_energy_curve(count: int, has_cooldown: bool = False) -> List[float]:
    """Target energy for each slot in a set.

    A good set opens around 3, builds through 4, peaks at 5 in the last
    third and closes strong.  A cooldown slot before an encore drops back
    to about 3 so the encore lands.
    """
    if count <= 0:
        return []
    curve: List[float] = []
    for index in range(count):
        position = index / (count - 1) if count > 1 else 0.0
        if position < 0.12:
            value = 3.0
        elif position < 0.55:
            value = 3.0 + (4.4 - 3.0) * (position - 0.12) / 0.43
        elif position < 0.90:
            value = 4.4 + (5.0 - 4.4) * (position - 0.55) / 0.35
        else:
            value = 5.0 - (5.0 - 4.6) * (position - 0.90) / 0.10
        curve.append(round(value, 2))
    if has_cooldown and count >= 4:
        curve[-2] = min(curve[-2], 3.2)
    return curve


def _has_tag(song: Song, tag: str) -> bool:
    return tag in song.tags


def order_penalty(order: Sequence[Song], ideal: Sequence[float]) -> float:
    """Cost of an ordering.  Lower is better."""
    penalty = 0.0
    count = len(order)

    for index, song in enumerate(order):
        if song.energy is None:
            continue
        penalty += abs(song.energy - ideal[index]) * 4.0

    for index in range(1, count):
        previous = order[index - 1]
        current = order[index]
        if previous.artist and current.artist and previous.artist.lower() == current.artist.lower():
            penalty += 25
        if previous.energy is not None and current.energy is not None:
            jump = abs(current.energy - previous.energy)
            if jump >= 3:
                penalty += 8 * (jump - 2)

    run = 1
    for index in range(1, count):
        previous = order[index - 1]
        current = order[index]
        if previous.energy is not None and current.energy is not None and previous.energy == current.energy:
            run += 1
        else:
            if run >= 3:
                penalty += 12 * (run - 2)
            run = 1
    if run >= 3:
        penalty += 12 * (run - 2)

    for index in range(1, count):
        previous = order[index - 1]
        current = order[index]
        if previous.key and current.key:
            penalty += flow_advice(previous.key, current.key)["weight"]

    for index, song in enumerate(order):
        if _has_tag(song, "opener") and index != 0:
            penalty += 40
        if _has_tag(song, "closer") and index != count - 1:
            penalty += 40
        if _has_tag(song, "encore") and index != count - 1:
            penalty += 60

    for index in range(1, count):
        previous = order[index - 1]
        current = order[index]
        if previous.bpm and current.bpm:
            if abs(current.bpm - previous.bpm) <= 8 and previous.artist and current.artist \
                    and previous.artist.lower() == current.artist.lower():
                penalty += 6

    return penalty


def optimize_order(songs: Sequence[Song], seed: int = SEED) -> List[Song]:
    """Order songs for energy arc, key flow and variety.

    Deterministic: the same songs and seed always produce the same order.
    """
    items = list(songs)
    if len(items) <= 2:
        return items
    has_cooldown = any(_has_tag(song, "cooldown") for song in items)
    ideal = ideal_energy_curve(len(items), has_cooldown)

    rng = random.Random(seed)
    current = list(items)
    current_penalty = order_penalty(current, ideal)
    best = list(current)
    best_penalty = current_penalty

    for step in range(ANNEAL_ITERATIONS):
        temperature = max(0.05, 3.0 * (1.0 - step / float(ANNEAL_ITERATIONS)))
        candidate = list(current)
        roll = rng.random()
        first = rng.randrange(len(candidate))
        if roll < 0.4:
            second = rng.randrange(len(candidate))
            candidate[first], candidate[second] = candidate[second], candidate[first]
        elif roll < 0.8:
            candidate.insert(rng.randrange(len(candidate)), candidate.pop(first))
        elif len(candidate) > 2:
            start = rng.randrange(len(candidate) - 1)
            end = rng.randrange(start + 1, len(candidate))
            candidate[start:end + 1] = list(reversed(candidate[start:end + 1]))
        else:
            continue
        penalty = order_penalty(candidate, ideal)
        if penalty < current_penalty or rng.random() < math.exp(-(penalty - current_penalty) / temperature):
            current = candidate
            current_penalty = penalty
            if penalty < best_penalty:
                best = list(candidate)
                best_penalty = penalty
    return best


def partition_songs(brief: Brief) -> List[List[Song]]:
    """Split the song list into sets.

    Songs tagged with a set number go to that set.  Otherwise the list is
    split so the sets run close to the same length, with the strongest
    material pushed towards the last set.
    """
    count = max(1, brief.sets or 1)
    songs = list(brief.songs)

    explicit: Dict[int, List[Song]] = {}
    for song in songs:
        if song.set_number:
            explicit.setdefault(song.set_number, []).append(song)
    if explicit:
        groups = [explicit.get(number, []) for number in range(1, max(explicit) + 1)]
        leftover = [song for song in songs if not song.set_number]
        for song in leftover:
            groups[0].append(song)
        return [group for group in groups if group]

    if count == 1:
        return [songs]

    groups: List[List[Song]] = [[] for _ in range(count)]
    runtimes = [0.0 for _ in range(count)]
    ordered = sorted(
        songs,
        key=lambda song: (-(song.energy or 3), -(song.length_sec or DEFAULT_LENGTH_SEC)),
    )
    for song in ordered:
        target = min(range(count), key=lambda index: (runtimes[index], -index))
        groups[target].append(song)
        runtimes[target] += song.length_sec or DEFAULT_LENGTH_SEC
    return [group for group in groups if group]


def _trim_plan(songs: Sequence[Song], target_sec: Optional[float], talk_seconds: float) -> Dict:
    """Which songs to cut when a set overruns its slot."""
    total = sum(song.length_sec or DEFAULT_LENGTH_SEC for song in songs)
    total += talk_seconds * max(0, len(songs) - 1)
    if target_sec is None or total <= target_sec:
        return {"needed": False, "over_sec": 0, "drop": [], "result_sec": total, "result_text": fmt_time(total)}
    over = total - target_sec
    ranked = sorted(
        songs,
        key=lambda song: (
            0 if _has_tag(song, "filler") else 1,
            0 if _has_tag(song, "optional") else 1,
            song.energy if song.energy is not None else 3,
            -(song.length_sec or DEFAULT_LENGTH_SEC),
        ),
    )
    dropped: List[str] = []
    saved = 0.0
    for song in ranked:
        if saved >= over + 30:
            break
        dropped.append(song.title)
        saved += (song.length_sec or DEFAULT_LENGTH_SEC) + talk_seconds
    result = total - saved
    return {
        "needed": True,
        "over_sec": int(round(over)),
        "over_text": fmt_time(over),
        "drop": dropped,
        "result_sec": int(round(result)),
        "result_text": fmt_time(result),
    }


def _gear_summary(songs: Sequence[Song]) -> List[Dict]:
    tally: Dict[str, List[str]] = {}
    for song in songs:
        for gear in song.gear:
            tally.setdefault(gear, []).append(song.title)
    summary = [
        {"label": label, "count": len(titles), "songs": titles}
        for label, titles in tally.items()
    ]
    summary.sort(key=lambda entry: (-entry["count"], entry["label"]))
    return summary


def build_set_plan(brief: Brief, songs: Sequence[Song], set_index: int) -> Dict:
    """Build one set plan from an ordered list of songs."""
    talk = brief.talk_seconds or 0.0
    ordered = optimize_order(list(songs))
    home_key = brief.home_key or modal_home_key([song.key for song in ordered])
    has_cooldown = any(_has_tag(song, "cooldown") for song in ordered)
    ideal = ideal_energy_curve(len(ordered), has_cooldown)

    # Slot is the total on-stage time for the night, split evenly across the sets.
    if brief.slot_minutes:
        target_sec = brief.slot_minutes * 60.0 / float(max(1, brief.sets or 1))
    else:
        target_sec = None

    entries: List[Dict] = []
    cumulative = 0.0
    music_total = 0.0
    high_strain = 0
    low_strain = 0
    ceilings: List[int] = []
    previous = None

    for position, song in enumerate(ordered, start=1):
        length = song.length_sec or DEFAULT_LENGTH_SEC
        music_total += length
        if position > 1:
            cumulative += talk
        cumulative += length

        flow = None
        if previous is not None and previous.key and song.key:
            flow = flow_advice(previous.key, song.key)

        target_pc = home_key["pc"] if home_key else None
        capo = None
        transpose_down = None
        key_advice = None
        if song.key and target_pc is not None:
            raw_capo = capo_for(song.key["pc"], target_pc)
            if raw_capo == 0:
                capo = 0
                key_advice = "already in the home key"
            elif raw_capo <= 4:
                capo = raw_capo
                key_advice = capo_advice(raw_capo)
            else:
                down = 12 - raw_capo
                if down <= 5:
                    transpose_down = down
                    key_advice = "transpose the charts down %d semitones to reach the home key" % down
                else:
                    key_advice = "sits %d semitones from the home key - sing it in %s as written" % (
                        down, song.key["label"])
        ceiling = ceiling_midi(song.key["pc"]) if song.key else None
        strain = strain_for(ceiling) if ceiling is not None else None
        if strain == "high":
            high_strain += 1
        elif strain == "low":
            low_strain += 1
        if ceiling is not None:
            ceilings.append(ceiling)

        delta_from_home = None
        if song.key and target_pc is not None:
            delta_from_home = (song.key["pc"] - target_pc) % 12

        entries.append({
            "position": position,
            "title": song.title,
            "artist": song.artist,
            "key": song.key["label"] if song.key else None,
            "key_pc": song.key["pc"] if song.key else None,
            "key_mode": song.key["mode"] if song.key else None,
            "bpm": song.bpm,
            "length_sec": song.length_sec,
            "length_text": fmt_time(song.length_sec),
            "energy": song.energy,
            "ideal_energy": ideal[position - 1] if position - 1 < len(ideal) else None,
            "tags": list(song.tags),
            "notes": song.notes,
            "cover": song.is_cover,
            "gear": song.gear,
            "capo": capo,
            "capo_advice": key_advice,
            "transpose_down": transpose_down,
            "home_key": home_key["label"] if home_key else None,
            "delta_from_home": delta_from_home,
            "ceiling_note": midi_note_name(ceiling) if ceiling is not None else None,
            "strain": strain,
            "strain_label": strain_label(strain) if strain else None,
            "flow": flow,
            "cumulative_sec": int(round(cumulative)),
            "cumulative_text": fmt_time(cumulative),
        })
        previous = song

    total = music_total + talk * max(0, len(ordered) - 1)
    if target_sec is None:
        fit = "unknown"
    elif total > target_sec:
        fit = "over"
    elif total < target_sec * 0.85:
        fit = "under"
    else:
        fit = "ok"

    capo_positions = sorted({
        entry["capo"] for entry in entries if entry["capo"]
    })
    transposed = [entry["title"] for entry in entries if entry.get("transpose_down")]
    switches = 0
    for index in range(1, len(entries)):
        before = entries[index - 1]
        after = entries[index]
        if before["capo"] is not None and after["capo"] is not None and before["capo"] != after["capo"]:
            switches += 1

    return {
        "index": set_index,
        "name": "Set %d" % set_index,
        "songs": entries,
        "song_count": len(entries),
        "home_key": home_key["label"] if home_key else None,
        "runtime": {
            "music_sec": int(round(music_total)),
            "music_text": fmt_time(music_total),
            "talk_sec": int(round(talk * max(0, len(ordered) - 1))),
            "talk_text": fmt_time(talk * max(0, len(ordered) - 1)),
            "total_sec": int(round(total)),
            "total_text": fmt_time(total),
            "target_sec": int(round(target_sec)) if target_sec else None,
            "target_text": fmt_time(target_sec) if target_sec else None,
            "delta_sec": int(round(total - target_sec)) if target_sec else None,
            "delta_text": fmt_time(abs(total - target_sec)) if target_sec else None,
            "fit": fit,
        },
        "energy_curve": [
            {"position": entry["position"], "energy": entry["energy"], "ideal": entry["ideal_energy"]}
            for entry in entries
        ],
        "gear": _gear_summary(ordered),
        "capo_positions": capo_positions,
        "capo_switches": switches,
        "transpose_list": transposed,
        "vocal": {
            "high_strain": high_strain,
            "low_strain": low_strain,
            "avg_ceiling_note": midi_note_name(int(round(sum(ceilings) / len(ceilings)))) if ceilings else None,
        },
        "trim": _trim_plan(ordered, target_sec, talk),
    }


def build_plans(brief: Brief) -> List[Dict]:
    """Build every set plan for a brief."""
    groups = partition_songs(brief)
    return [
        build_set_plan(brief, group, index)
        for index, group in enumerate(groups, start=1)
    ]
