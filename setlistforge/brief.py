"""Parsing for Setlist Forge briefs.

A brief is plain text.  Everything the app needs is in the paste box:

    [Set]
    Name: Friday at The Rusty Nail
    Venue: The Rusty Nail
    Date: 2026-12-04
    Slot: 45
    Sets: 2
    Talk: 15
    Encore: yes
    Style: soul / classic rock

    [Songs]
    Wild Horses | Rolling Stones | G | 138 | 3:22 | 5 | opener, capo 2
    I Wanna Be Your Man | Rolling Stones | G | 112 | 1:52 | 3 | cover

Songs accept key=value fields too, so the order of columns never matters:

    Wild Horses | artist=Rolling Stones | key=G | bpm=138 | len=3:22 | energy=5 | tags=opener, capo 2
"""

from __future__ import annotations

import re
from typing import Dict, List, Optional

from .music import parse_key

SECTION_RE = re.compile(r"^\s*\[([^\]]{1,40})\]\s*$")
KV_RE = re.compile(r"^\s*([A-Za-z][A-Za-z0-9 _\-/]{0,30}?)\s*:\s*(.+?)\s*$")
CAPO_RE = re.compile(r"capo(?:\s*at)?\s*(\d{1,2})", re.I)
DUR_COLON_RE = re.compile(r"^(\d{1,3}):([0-5]?\d)(?:\.\d)?$")
DUR_MIN_SEC_RE = re.compile(r"^(\d{1,3})\s*m(?:in)?\s*(\d{1,2})\s*s(?:ec)?$")
DUR_DEC_RE = re.compile(r"^(\d{1,2}(?:\.\d{1,2})?)$")
ENERGY_WORD_RE = re.compile(r"^(?:e|energy)\s*([1-5])$", re.I)

ENERGY_WORDS = {
    "max": 5, "maximum": 5, "peak": 5, "banger": 5, "high": 5, "hi": 5, "h": 5,
    "build": 4, "lift": 4,
    "med": 3, "medium": 3, "mid": 3, "m": 3, "steady": 3, "cruise": 3,
    "low": 2, "lo": 2, "soft": 2, "chill": 2, "ballad": 2, "laidback": 2,
    "sparse": 1, "quiet": 1,
}

GEAR_PATTERNS = [
    ("acoustic guitar", r"acoustic"),
    ("electric guitar", r"electric|\belec\b|distortion"),
    ("keys / piano", r"\bkeys?\b|piano|organ|synth"),
    ("drums", r"drum|perc kit"),
    ("bass", r"\bbass\b"),
    ("tambourine", r"tambourine"),
    ("shaker / percussion", r"shaker|claves|conga|percussion|bongos"),
    ("harmonica", r"harmonica"),
    ("saxophone", r"\bsax\b|saxophone"),
    ("brass", r"trumpet|trombone|\bbrass\b"),
    ("strings", r"violin|cello|strings"),
    ("click track", r"click|metronome"),
    ("backing track", r"backing track|playback"),
    ("DI box", r"\bdi box\b|\bDI\b"),
    ("backing vocals", r"harmon(?:y|ies)|backing vocal"),
    ("lights / FX", r"lights|fog|confetti|projector"),
]

GEAR_LABELS = [label for label, _ in GEAR_PATTERNS]

TAG_WORDS = {
    "cover", "opener", "closer", "encore", "filler", "cooldown", "singalong",
    "medley", "acoustic", "electric", "capo", "needs", "practice", "work",
    "rusty", "tight", "new", "keys", "piano", "organ", "drums", "drum",
    "bass", "sax", "tambourine", "shaker", "click", "harmonica", "violin",
    "cello", "trumpet", "brass", "strings", "backing", "vocals", "harmony",
    "optional", "maybe", "drop", "dupe", "feature", "solo", "instrumental",
    "break", "version", "remix", "rhythm", "unison", "tune", "tuning",
}

TAG_WORD_RE = re.compile(r"\b(%s)\b" % "|".join(sorted(TAG_WORDS)))

SET_FIELDS = {
    "name", "set name", "title", "venue", "room", "location", "place", "date",
    "show date", "when", "slot", "slot minutes", "curfew", "minutes", "slot length",
    "sets", "number of sets", "set count", "count", "talk", "talk time",
    "talk seconds", "talking", "banter", "encore", "encores", "style", "genre",
    "sound", "vibe", "mood", "energy", "band", "act", "artist", "group",
    "home key", "homekey", "singer key", "comfortable key", "notes", "note", "comment",
}


class BriefError(ValueError):
    """Raised when a brief cannot be understood at all."""


class Song:
    """One song in the setlist."""

    __slots__ = ("title", "artist", "key", "bpm", "length_sec", "energy",
                 "tags", "notes", "set_number", "raw")

    def __init__(self, title: str, artist: str = "", key=None, bpm=None,
                 length_sec=None, energy=None, tags=None, notes: str = "",
                 set_number=None, raw: str = ""):
        self.title = title
        self.artist = artist
        self.key = key
        self.bpm = bpm
        self.length_sec = length_sec
        self.energy = energy
        self.tags = tags if tags is not None else []
        self.notes = notes
        self.set_number = set_number
        self.raw = raw

    @property
    def is_cover(self) -> bool:
        return any("cover" in tag for tag in self.tags)

    @property
    def capo(self) -> Optional[int]:
        for tag in self.tags:
            if tag.startswith("capo "):
                try:
                    return int(tag.split()[1])
                except (ValueError, IndexError):
                    return None
        return None

    @property
    def gear(self) -> List[str]:
        return [tag for tag in self.tags if tag in GEAR_LABELS]

    def to_dict(self) -> Dict:
        return {
            "title": self.title,
            "artist": self.artist,
            "key": self.key["label"] if self.key else None,
            "key_pc": self.key["pc"] if self.key else None,
            "key_mode": self.key["mode"] if self.key else None,
            "bpm": self.bpm,
            "length_sec": self.length_sec,
            "energy": self.energy,
            "tags": list(self.tags),
            "notes": self.notes,
            "set_number": self.set_number,
        }


class Brief:
    """A parsed set brief: the show details plus the songs."""

    def __init__(self):
        self.name = "Untitled set"
        self.venue = ""
        self.date = ""
        self.slot_minutes: Optional[float] = None
        self.sets: int = 1
        self.talk_seconds: float = 15.0
        self.talk_provided: bool = False
        self.encore: bool = True
        self.style = ""
        self.vibe = ""
        self.band = ""
        self.home_key = None
        self.notes = ""
        self.songs: List[Song] = []
        self.warnings: List[str] = []

    def to_dict(self) -> Dict:
        return {
            "name": self.name,
            "venue": self.venue,
            "date": self.date,
            "slot_minutes": self.slot_minutes,
            "sets": self.sets,
            "talk_seconds": self.talk_seconds,
            "encore": self.encore,
            "style": self.style,
            "vibe": self.vibe,
            "band": self.band,
            "home_key": self.home_key["label"] if self.home_key else None,
            "notes": self.notes,
            "songs": [song.to_dict() for song in self.songs],
            "warnings": list(self.warnings),
        }


def parse_duration(value) -> Optional[int]:
    """Parse a song length into seconds.

    '3:22' becomes 202 seconds, '3m22s' becomes 202, '3.5' becomes 210 and
    '202' becomes 202 seconds.  A bare number of 60 or more is read as
    seconds, anything smaller as minutes.
    """
    if value is None:
        return None
    raw = str(value).strip().lower()
    if not raw:
        return None
    match = DUR_COLON_RE.match(raw)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2))
    match = DUR_MIN_SEC_RE.match(raw)
    if match:
        return int(match.group(1)) * 60 + int(match.group(2))
    match = DUR_DEC_RE.match(raw)
    if match:
        return int(round(float(match.group(1)) * 60))
    if raw.isdigit():
        number = int(raw)
        return number if number >= 60 else number * 60
    return None


def parse_energy(value) -> Optional[int]:
    """Parse an energy rating into a 1-5 number."""
    if value is None:
        return None
    raw = str(value).strip().lower()
    if not raw:
        return None
    match = ENERGY_WORD_RE.match(raw)
    if match:
        return int(match.group(1))
    if raw.isdigit():
        number = int(raw)
        return number if 1 <= number <= 5 else None
    return ENERGY_WORDS.get(raw)


def split_tags(value) -> List[str]:
    parts = re.split(r"[,;/+&]", str(value))
    return [part.strip().lower() for part in parts if part.strip()]


def detect_capo(text) -> Optional[int]:
    match = CAPO_RE.search(text or "")
    return int(match.group(1)) if match else None


def detect_gear(text) -> List[str]:
    """Find instrument / gear requirements mentioned in free text."""
    found = []
    lowered = (text or "").lower()
    for label, pattern in GEAR_PATTERNS:
        if re.search(pattern, lowered):
            found.append(label)
    return found


def _looks_like_bpm(value: str) -> bool:
    return value.isdigit() and 40 <= int(value) <= 250


def _looks_like_artist(value: str) -> bool:
    """Is this column the artist rather than a key, tempo, length or note?"""
    text = value.strip()
    if not text or len(text) > 60:
        return False
    if len(text) <= 3 and parse_key(text) is not None:
        return False
    if re.fullmatch(r"[\d:.]+", text):
        return False
    if parse_energy(text) is not None and len(text) <= 8:
        return False
    if TAG_WORD_RE.search(text.lower()):
        return False
    return True


def _apply_field(song: Song, value: str, hint: str = "") -> None:
    """Assign one field of a song line, using the hint when we have one."""
    value = str(value).strip()
    if not value:
        return
    hint = (hint or "").strip().lower()
    if hint == "key":
        parsed = parse_key(value)
        if parsed:
            song.key = parsed
        return
    if hint in ("bpm", "tempo"):
        match = re.search(r"(\d{2,3})", value)
        if match:
            song.bpm = int(match.group(1))
        return
    if hint in ("len", "length", "dur", "duration"):
        duration = parse_duration(value)
        if duration is not None:
            song.length_sec = duration
        return
    if hint in ("energy", "e"):
        energy = parse_energy(value)
        if energy is not None:
            song.energy = energy
        return
    if hint in ("tags", "tag", "labels"):
        song.tags.extend(split_tags(value))
        return
    if hint in ("notes", "note", "comment"):
        song.notes = (song.notes + " " + value).strip()
        return
    if hint in ("artist", "by", "band"):
        song.artist = value
        return
    if hint in ("set", "setno", "set_no", "set number"):
        digits = re.sub(r"[^0-9]", "", value)
        if digits:
            song.set_number = int(digits)
        return
    if hint == "title":
        song.title = value
        return

    # No usable hint - infer what the value looks like.
    if len(value) <= 4 and song.key is None and parse_key(value):
        song.key = parse_key(value)
        return
    match = re.fullmatch(r"(\d{2,3})\s*bpm", value.lower())
    if match:
        song.bpm = int(match.group(1))
        return
    if ":" in value:
        duration = parse_duration(value)
        if duration is not None:
            song.length_sec = duration
            return
    if "." in value:
        duration = parse_duration(value)
        if duration is not None:
            song.length_sec = duration
            return
    if value.isdigit() and 1 <= int(value) <= 5 and song.energy is None:
        song.energy = int(value)
        return
    if _looks_like_bpm(value) and song.bpm is None:
        song.bpm = int(value)
        return
    energy = parse_energy(value)
    if energy is not None and song.energy is None:
        song.energy = energy
        return
    duration = parse_duration(value)
    if duration is not None and song.length_sec is None:
        song.length_sec = duration
        return
    song.tags.extend(split_tags(value))


def _parse_song_line(line: str) -> Optional[Song]:
    parts = [part.strip() for part in line.split("|")]
    if not parts or not parts[0]:
        return None
    song = Song(title=parts[0], raw=line)
    rest = parts[1:]

    # 'Title - Artist' or 'Title by Artist' in the first column.
    if not rest:
        lowered = song.title.lower()
        marker = None
        if " - " in song.title:
            marker = " - "
        elif " by " in lowered:
            marker = " by "
        if marker:
            idx = lowered.find(marker)
            if idx > 0:
                original = song.title
                song.title = original[:idx].strip()
                song.artist = original[idx + len(marker):].strip()

    for index, part in enumerate(rest, start=1):
        if "=" in part:
            hint, _, value = part.partition("=")
            _apply_field(song, value, hint)
            continue
        if index == 1 and not song.artist and _looks_like_artist(part):
            song.artist = part
            continue
        _apply_field(song, part)

    if " - " in song.title and not song.artist:
        title, _, artist = song.title.partition(" - ")
        song.title = title.strip()
        song.artist = artist.strip()

    blob = " ".join(song.tags) + " " + song.notes
    capo = detect_capo(blob)
    if capo is not None and not any(tag.startswith("capo ") for tag in song.tags):
        song.tags.append("capo %d" % capo)
    for gear in detect_gear(blob):
        if gear not in song.tags:
            song.tags.append(gear)
    if song.key and song.key["mode"] == "minor" and "minor" not in song.tags:
        song.tags.append("minor")
    return song


def _apply_set_value(brief: Brief, key: str, value: str) -> None:
    key = key.strip().lower()
    value = value.strip()
    if key in ("name", "set name", "title"):
        brief.name = value
    elif key in ("venue", "room", "location", "place"):
        brief.venue = value
    elif key in ("date", "show date", "when"):
        brief.date = value
    elif key in ("slot", "slot minutes", "curfew", "minutes", "slot length"):
        try:
            brief.slot_minutes = float(re.sub(r"[^0-9.]", "", value) or 0)
        except ValueError:
            brief.warnings.append("Could not read slot length: %s" % value)
    elif key in ("sets", "number of sets", "set count", "count"):
        digits = re.sub(r"[^0-9]", "", value)
        if digits:
            brief.sets = max(1, int(digits))
    elif key in ("talk", "talk time", "talk seconds", "talking", "banter"):
        brief.talk_provided = True
        try:
            brief.talk_seconds = float(re.sub(r"[^0-9.]", "", value) or 0)
        except ValueError:
            brief.warnings.append("Could not read talk time: %s" % value)
    elif key in ("encore", "encores"):
        brief.encore = value.lower() not in ("no", "false", "none", "0", "off")
    elif key in ("style", "genre", "sound"):
        brief.style = value
    elif key in ("vibe", "mood", "energy"):
        brief.vibe = value
    elif key in ("band", "act", "artist", "group"):
        brief.band = value
    elif key in ("home key", "homekey", "singer key", "comfortable key"):
        parsed = parse_key(value)
        if parsed:
            brief.home_key = parsed
        else:
            brief.warnings.append("Could not read home key: %s" % value)
    elif key in ("notes", "note", "comment"):
        brief.notes = (brief.notes + " " + value).strip()
    else:
        brief.warnings.append("Ignored unknown field: %s" % key)


def parse_brief(text: str) -> Brief:
    """Parse a whole brief.  Raises BriefError when there are no songs."""
    brief = Brief()
    section = "set"
    song_section = False
    current_set_number = None

    for raw_line in (text or "").splitlines():
        line = raw_line.rstrip()
        if not line.strip():
            continue
        if line.strip().startswith("#"):
            continue

        match = SECTION_RE.match(line)
        if match:
            name = match.group(1).strip().lower()
            if name.startswith("song") or name in ("repertoire", "tunes", "setlist"):
                section = "songs"
                song_section = True
                current_set_number = None
            elif name.startswith("set"):
                digits = re.sub(r"[^0-9]", "", name)
                if digits:
                    # '[Set 1]' opens the songs for that set
                    current_set_number = int(digits)
                    brief.sets = max(brief.sets, current_set_number)
                    section = "songs"
                    song_section = True
                else:
                    section = "set"
                    song_section = False
                    current_set_number = None
            else:
                section = name
                song_section = False
            continue

        if song_section or section in ("songs", "songlist", "repertoire", "tunes"):
            body = line.strip()
            if "|" not in body:
                kv = KV_RE.match(body)
                if kv and kv.group(1).strip().lower() in SET_FIELDS:
                    _apply_set_value(brief, kv.group(1), kv.group(2))
                    continue
            if body.startswith("- ") or body.startswith("* "):
                body = body[2:]
            if not body:
                continue
            song = _parse_song_line(body)
            if song is None:
                continue
            if song.set_number is None and current_set_number is not None:
                song.set_number = current_set_number
            brief.songs.append(song)
            continue

        kv = KV_RE.match(line)
        if kv:
            _apply_set_value(brief, kv.group(1), kv.group(2))

    if not brief.songs:
        raise BriefError(
            "No songs found. Add a [Songs] section with one song per line, "
            "for example: Wild Horses | Rolling Stones | G | 138 | 3:22 | 5"
        )
    return brief
