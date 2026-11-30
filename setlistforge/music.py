"""Key, capo and vocal-range maths for Setlist Forge.

Pure standard library: pitch-class arithmetic, circle-of-fifths distance,
capo arithmetic and a simple vocal-ceiling heuristic used to flag songs
that will strain (or flatten) a singer.

The vocal ceiling heuristic: a chorus top note usually sits an octave plus
a fifth above the tonic of the written key.  A song in D peaks around A4,
in G around D5, in A around E5.  That mapping is what makes the "this will
hurt" flag usable rather than hand-wavy.
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Sequence

SHARP_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
FLAT_NAMES = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]

_PC_BY_LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_FLAT_PCS = {1, 3, 6, 8, 10}

KEY_RE = re.compile(
    r"^([A-Ga-g])([#b]?)\s*(m|min|minor|maj|major|aeolian|dorian|ionian|mixolydian)?$"
)

MODE_MAJOR = "major"
MODE_MINOR = "minor"

_MAJOR_WORDS = {"maj", "major", "ionian"}
_MINOR_WORDS = {"m", "min", "minor", "aeolian", "dorian", "mixolydian"}

CEILING_OFFSET = 19
HIGH_STRAIN_MIDI = 79   # G5 and above: belt territory
LOW_STRAIN_MIDI = 65    # F4 and below: gets muddy and loses energy
COMFORT_MIDI = 74       # E5


def note_name(pc: int, prefer_flat: bool = False) -> str:
    pc %= 12
    return (FLAT_NAMES if prefer_flat else SHARP_NAMES)[pc]


def parse_key(text) -> Optional[Dict]:
    """Parse a key such as 'G', 'Bb', 'F#m' or 'C major' into a key record."""
    if text is None:
        return None
    raw = str(text).strip()
    if not raw:
        return None
    match = KEY_RE.match(raw)
    if not match:
        return None
    letter = match.group(1).upper()
    accidental = match.group(2)
    word = (match.group(3) or "").lower()
    pc = _PC_BY_LETTER[letter]
    if accidental == "#":
        pc += 1
    elif accidental == "b":
        pc -= 1
    pc %= 12
    if word in _MINOR_WORDS:
        mode = MODE_MINOR
    elif word in _MAJOR_WORDS:
        mode = MODE_MAJOR
    else:
        mode = MODE_MAJOR
    prefer_flat = pc in _FLAT_PCS
    label = note_name(pc, prefer_flat)
    if mode == MODE_MINOR:
        label += "m"
    return {
        "pc": pc,
        "mode": mode,
        "label": label,
        "name": note_name(pc, prefer_flat) + (" minor" if mode == MODE_MINOR else " major"),
        "sharp_label": note_name(pc, False) + ("m" if mode == MODE_MINOR else ""),
    }


def key_pc(text) -> Optional[int]:
    key = parse_key(text)
    return key["pc"] if key else None


def transpose_pc(pc: int, semitones: int) -> int:
    return (int(pc) + int(semitones)) % 12


def semitone_distance(a: int, b: int) -> int:
    """Smallest number of semitones between two pitch classes (0-6)."""
    d = abs(int(a) - int(b)) % 12
    return min(d, 12 - d)


def fifths_index(pc: int) -> int:
    """Position of a pitch class on the circle of fifths."""
    return (int(pc) * 7) % 12


def fifths_distance(a: int, b: int) -> int:
    """Number of fifth-steps between two pitch classes (0-6)."""
    d = abs(fifths_index(a) - fifths_index(b)) % 12
    return min(d, 12 - d)


def capo_for(written_pc: int, target_pc: int) -> int:
    """Fret to capo at so a song written in written_pc sounds in target_pc.

    A capo lifts everything by one semitone per fret, so capo 2 on a song
    written in G sounds in A.  The chord shapes stay the same, the singer
    moves to the relative key.
    """
    return (int(target_pc) - int(written_pc)) % 12


def capo_advice(fret: int) -> str:
    if fret == 0:
        return "no capo - play it as written"
    if fret <= 2:
        return "capo %d - easy shapes, sing relative" % fret
    if fret <= 4:
        return "capo %d - comfortable shapes" % fret
    if fret <= 7:
        return "capo %d - shapes get awkward, transpose instead" % fret
    return "capo %d - avoid; transpose the charts down %d semitones" % (fret, fret)


def transpose_advice(semitones: int) -> str:
    if semitones == 0:
        return "play as written"
    direction = "down" if semitones > 0 else "up"
    return "transpose charts %s %d semitones" % (direction, abs(semitones))


def ceiling_midi(pc: int) -> int:
    """Estimated top note of the vocal line for a song in this key."""
    return 48 + (int(pc) % 12) + CEILING_OFFSET


def strain_for(ceiling: int) -> str:
    if ceiling >= HIGH_STRAIN_MIDI:
        return "high"
    if ceiling <= LOW_STRAIN_MIDI:
        return "low"
    return "ok"


def strain_label(strain: str) -> str:
    return {
        "high": "high strain",
        "low": "low strain",
        "ok": "comfortable",
    }.get(strain, "comfortable")


def midi_note_name(midi: int) -> str:
    return SHARP_NAMES[int(midi) % 12] + str(int(midi) // 12 - 1)


def modal_home_key(keys: Sequence[Optional[Dict]]) -> Optional[Dict]:
    """Pick the singer's most likely home key from a list of key records.

    The most common key wins; ties are broken by how comfortable that key
    sits for a typical voice (a chorus top near E5).
    """
    usable = [k for k in keys if k]
    if not usable:
        return None
    counts: Dict[tuple, int] = {}
    for key in usable:
        slot = (key["pc"], key["mode"])
        counts[slot] = counts.get(slot, 0) + 1
    best_slot = None
    best_score = None
    for slot, count in counts.items():
        comfort = -abs(ceiling_midi(slot[0]) - COMFORT_MIDI)
        score = (count, comfort)
        if best_score is None or score > best_score:
            best_score = score
            best_slot = slot
    pc, mode = best_slot
    return parse_key(note_name(pc, pc in _FLAT_PCS) + ("m" if mode == MODE_MINOR else ""))


def flow_advice(prev: Dict, nxt: Dict) -> Dict:
    """Describe how hard it is to move the voice between two keys."""
    delta_up = (nxt["pc"] - prev["pc"]) % 12
    delta = min(delta_up, 12 - delta_up)
    same_root = prev["pc"] == nxt["pc"]
    if same_root and prev["mode"] != nxt["mode"]:
        label, weight = "same root, new mode", 0
    elif delta <= 2:
        label, weight = "smooth", 0
    elif delta <= 4:
        label, weight = "workable", 3
    elif delta <= 7:
        label, weight = "big move", 8
    else:
        label, weight = "huge move", 15
    return {
        "delta": delta,
        "delta_up": delta_up,
        "label": label,
        "weight": weight,
        "fifths": fifths_distance(prev["pc"], nxt["pc"]),
        "same_root": same_root,
    }
