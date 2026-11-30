"""Tests for the Setlist Forge engine."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from setlistforge import store
from setlistforge.brief import BriefError, parse_brief, parse_duration, parse_energy
from setlistforge.engine import analyze
from setlistforge.exporters import to_csv, to_ics, to_markdown, render
from setlistforge.music import (
    capo_for,
    ceiling_midi,
    fifths_distance,
    flow_advice,
    modal_home_key,
    parse_key,
    semitone_distance,
)
from setlistforge.planner import build_plans, fmt_time, ideal_energy_curve, optimize_order
from setlistforge.samples import SAMPLES

SIMPLE = """[Set]
Name: Test gig
Venue: The Rusted Nail
Date: 2026-12-04
Slot: 45
Sets: 1
Talk: 15
Encore: yes

[Songs]
Alpha | The A Band | G | 120 | 3:00 | 3 | opener
Bravo | The B Band | D | 130 | 3:30 | 4
Charlie | The C Band | E | 110 | 2:30 | 2 | filler
Delta | The D Band | A | 140 | 4:00 | 5 | closer
Echo | The E Band | C | 100 | 3:00 | 4 | encore
"""


# ---------------------------------------------------------------- parsing

def test_parse_key_major_minor_and_flats():
    assert parse_key("G")["pc"] == 7
    assert parse_key("g")["mode"] == "major"
    assert parse_key("Gm")["mode"] == "minor"
    assert parse_key("G minor")["mode"] == "minor"
    assert parse_key("Bb")["pc"] == 10
    assert parse_key("F#")["pc"] == 6
    assert parse_key("C major")["mode"] == "major"


def test_parse_key_rejects_junk():
    assert parse_key("H") is None
    assert parse_key("") is None
    assert parse_key(None) is None


def test_parse_duration_formats():
    assert parse_duration("3:22") == 202
    assert parse_duration("3m22s") == 202
    assert parse_duration("3.5") == 210
    assert parse_duration("202") == 202
    assert parse_duration("4") == 240
    assert parse_duration("nonsense") is None


def test_parse_energy_words_and_numbers():
    assert parse_energy("5") == 5
    assert parse_energy("high") == 5
    assert parse_energy("ballad") == 2
    assert parse_energy("med") == 3
    assert parse_energy("9") is None


def test_parse_brief_reads_set_fields():
    brief = parse_brief(SIMPLE)
    assert brief.name == "Test gig"
    assert brief.venue == "The Rusted Nail"
    assert brief.slot_minutes == 45
    assert brief.sets == 1
    assert brief.talk_seconds == 15
    assert brief.encore is True
    assert len(brief.songs) == 5


def test_parse_brief_reads_song_columns():
    brief = parse_brief(SIMPLE)
    alpha = brief.songs[0]
    assert alpha.title == "Alpha"
    assert alpha.artist == "The A Band"
    assert alpha.key["label"] == "G"
    assert alpha.bpm == 120
    assert alpha.length_sec == 180
    assert alpha.energy == 3
    assert "opener" in alpha.tags


def test_parse_brief_accepts_key_value_fields():
    brief = parse_brief(
        "[Songs]\nSong One | artist=Someone | key=Bb | bpm=90 | len=2:45 | energy=2 | tags=ballad\n"
    )
    song = brief.songs[0]
    assert song.artist == "Someone"
    assert song.key["label"] == "Bb"
    assert song.bpm == 90
    assert song.length_sec == 165
    assert song.energy == 2


def test_parse_brief_requires_songs():
    with pytest.raises(BriefError):
        parse_brief("[Set]\nName: Nothing here\n")


def test_parse_brief_set_number_sections():
    brief = parse_brief(
        "[Set]\nSets: 2\n\n[Set 1]\nOne | A | G | 100 | 3:00 | 3\n\n[Set 2]\nTwo | B | D | 100 | 3:00 | 4\n"
    )
    assert brief.songs[0].set_number == 1
    assert brief.songs[1].set_number == 2


def test_parse_brief_detects_capo_and_gear():
    brief = parse_brief("[Songs]\nSong | A | G | 100 | 3:00 | 3 | capo 2, acoustic guitar\n")
    tags = brief.songs[0].tags
    assert "capo 2" in tags
    assert "acoustic guitar" in tags
    assert brief.songs[0].capo == 2


# ---------------------------------------------------------------- music maths

def test_semitone_and_fifths_distance():
    assert semitone_distance(0, 1) == 1
    assert semitone_distance(0, 11) == 1
    assert semitone_distance(0, 6) == 6
    assert fifths_distance(0, 7) == 1
    assert fifths_distance(0, 5) == 1
    assert fifths_distance(0, 10) == 2


def test_capo_arithmetic():
    assert capo_for(7, 9) == 2
    assert capo_for(7, 7) == 0
    assert capo_for(9, 7) == 10


def test_ceiling_heuristic_matches_common_chorus_tops():
    assert ceiling_midi(2) == 69    # D -> A4
    assert ceiling_midi(7) == 74    # G -> D5
    assert ceiling_midi(9) == 76    # A -> E5


def test_flow_advice_levels():
    smooth = flow_advice(parse_key("G"), parse_key("A"))
    assert smooth["label"] == "smooth"
    big = flow_advice(parse_key("C"), parse_key("F#"))
    assert big["weight"] >= 8
    same_root = flow_advice(parse_key("C"), parse_key("Cm"))
    assert same_root["label"] == "same root, new mode"


def test_modal_home_key_picks_the_common_key():
    keys = [parse_key("G"), parse_key("G"), parse_key("D"), parse_key("C")]
    assert modal_home_key(keys)["label"] == "G"


# ---------------------------------------------------------------- planning

def test_ideal_energy_curve_shape():
    curve = ideal_energy_curve(10)
    assert curve[0] == pytest.approx(3.0)
    assert max(curve) == pytest.approx(5.0, abs=0.15)
    assert curve[-1] < 5.0
    assert curve[-1] > curve[0]


def test_fmt_time():
    assert fmt_time(202) == "3:22"
    assert fmt_time(3723) == "1:02:03"
    assert fmt_time(None) == "--:--"


def test_optimizer_is_deterministic():
    brief = parse_brief(SIMPLE)
    first = [song.title for song in optimize_order(brief.songs)]
    second = [song.title for song in optimize_order(brief.songs)]
    assert first == second


def test_optimizer_keeps_the_opener_first():
    brief = parse_brief(SIMPLE)
    ordered = optimize_order(brief.songs)
    assert ordered[0].title == "Alpha"
    assert ordered[-1].title == "Echo"


def test_runtime_includes_talk_time():
    brief = parse_brief(SIMPLE)
    plan = build_plans(brief)[0]
    # 180 + 210 + 150 + 240 + 180 = 960 seconds of music, plus 4 gaps of 15s
    assert plan["runtime"]["music_sec"] == 960
    assert plan["runtime"]["talk_sec"] == 60
    assert plan["runtime"]["total_sec"] == 1020


def test_slot_is_split_across_sets():
    brief = parse_brief(
        "[Set]\nSlot: 60\nSets: 2\n\n[Songs]\n"
        "One | A | G | 100 | 5:00 | 3\n"
        "Two | B | D | 100 | 5:00 | 4\n"
        "Three | C | E | 100 | 5:00 | 4\n"
        "Four | D | A | 100 | 5:00 | 5\n"
    )
    plans = build_plans(brief)
    assert len(plans) == 2
    for plan in plans:
        assert plan["runtime"]["target_sec"] == 30 * 60


def test_capo_plan_lifts_low_songs_and_transposes_high_ones():
    brief = parse_brief(
        "[Set]\nSlot: 45\nHome key: C\n\n[Songs]\n"
        "Low | Artist Low | B | 100 | 3:00 | 3\n"
        "High | Artist High | E | 100 | 3:00 | 3\n"
        "Far | Artist Far | F# | 100 | 3:00 | 3\n"
        "Home | Artist Home | C | 100 | 3:00 | 3\n"
    )
    plan = build_plans(brief)[0]
    entries = {entry["title"]: entry for entry in plan["songs"]}
    assert entries["Home"]["capo"] == 0
    assert entries["Low"]["capo"] == 1
    assert entries["High"]["transpose_down"] == 4
    assert entries["High"]["capo"] is None
    # six semitones from the home key is too far to transpose - sing it as written
    assert entries["Far"]["transpose_down"] is None
    assert "6 semitones" in entries["Far"]["capo_advice"]


# ---------------------------------------------------------------- findings and score

def test_analyze_returns_the_whole_result():
    result = analyze(SIMPLE)
    assert result["score"]["overall"] > 0
    assert len(result["sets"]) == 1
    assert len(result["sets"][0]["songs"]) == 5
    assert result["summary"]["total_songs"] == 5


def test_overrun_is_flagged_and_capped():
    brief = (
        "[Set]\nSlot: 10\nSets: 1\n\n[Songs]\n"
        "One | A | G | 100 | 4:00 | 3\n"
        "Two | B | D | 100 | 4:00 | 4\n"
        "Three | C | E | 100 | 4:00 | 4\n"
    )
    result = analyze(brief)
    ids = [finding["id"] for finding in result["findings"]]
    assert "runtime/over-curfew" in ids
    assert result["score"]["overall"] <= 58
    assert result["sets"][0]["trim"]["needed"] is True
    assert result["sets"][0]["trim"]["drop"]


def test_missing_keys_caps_the_score():
    brief = (
        "[Set]\nSlot: 45\n\n[Songs]\n"
        "One | Artist One | 100 | 4:00 | 3\n"
        "Two | Artist Two | 100 | 4:00 | 4\n"
        "Three | Artist Three | 100 | 4:00 | 4\n"
    )
    result = analyze(brief)
    ids = [finding["id"] for finding in result["findings"]]
    assert "key/no-keys" in ids
    assert result["score"]["overall"] <= 55


def test_missing_energy_caps_the_score():
    brief = (
        "[Set]\nSlot: 45\n\n[Songs]\n"
        "One | Artist One | G | 100 | 4:00\n"
        "Two | Artist Two | D | 100 | 4:00\n"
        "Three | Artist Three | E | 100 | 4:00\n"
    )
    result = analyze(brief)
    ids = [finding["id"] for finding in result["findings"]]
    assert "energy/no-data" in ids
    assert result["score"]["overall"] <= 60


def test_every_finding_has_a_fix_and_evidence_field():
    result = analyze(SIMPLE)
    for finding in result["findings"]:
        assert finding["fix"]
        assert isinstance(finding["evidence"], list)
        assert finding["severity"] in ("critical", "high", "medium", "low", "info")


def test_score_bands_are_ordered():
    result = analyze(SIMPLE)
    assert result["score"]["band"]["key"] in (
        "stage_ready", "solid_set", "needs_work", "rehearsal_required",
    )
    assert 0 <= result["score"]["overall"] <= 100


def test_uncertainties_are_flagged():
    brief = (
        "[Set]\nSlot: 45\n\n[Songs]\n"
        "One | Artist One | G | 100 | 4:00 | 3\n"
        "Two | Artist Two | D | 100 | 4:00 | 4\n"
        "Three | Artist Three | E | 100 | 4:00 | 4\n"
    )
    result = analyze(brief)
    ids = [finding["id"] for finding in result["findings"]]
    assert "runtime/talk-assumed" in ids


# ---------------------------------------------------------------- rehearsal

def test_rehearsal_sessions_sit_before_the_show():
    result = analyze(SIMPLE)
    sessions = result["rehearsal"]["sessions"]
    assert sessions
    for session in sessions:
        assert session["date"] < result["brief"]["date"]
    assert sessions[0]["date"] < sessions[-1]["date"]


def test_rehearsal_needs_practice_songs_come_first():
    brief = SIMPLE.replace("| closer", "| closer, needs practice")
    result = analyze(brief)
    focus = result["rehearsal"]["focus_songs"]
    assert focus
    assert focus[0]["reason"] in ("needs work", "new")


# ---------------------------------------------------------------- exports

def test_markdown_export_lists_the_songs():
    result = analyze(SIMPLE)
    markdown = to_markdown(result)
    assert "# Test gig" in markdown
    assert "Alpha" in markdown
    assert "Running time" in markdown


def test_csv_export_has_one_row_per_song():
    result = analyze(SIMPLE)
    rows = to_csv(result).strip().splitlines()
    assert len(rows) == 6  # header plus five songs
    assert rows[0].startswith("set,position,title")


def test_ics_export_has_events():
    result = analyze(SIMPLE)
    calendar = to_ics(result)
    assert calendar.startswith("BEGIN:VCALENDAR")
    assert "BEGIN:VEVENT" in calendar
    assert "END:VCALENDAR" in calendar


def test_render_rejects_unknown_formats():
    assert render(analyze(SIMPLE), "docx") is None
    assert render(analyze(SIMPLE), "markdown")


# ---------------------------------------------------------------- store

def test_store_roundtrip():
    result = analyze(SIMPLE)
    set_id = store.save_set(result, SIMPLE)
    assert set_id > 0
    records = store.list_sets()
    assert any(record["id"] == set_id for record in records)
    record = store.get_set(set_id)
    assert record["name"] == "Test gig"
    assert record["result"]["score"]["overall"] == result["score"]["overall"]
    assert store.rate_set(set_id, 4, "went well") is True
    assert store.get_set(set_id)["rating"] == 4
    assert store.delete_set(set_id) is True
    assert store.get_set(set_id) is None


def test_store_keeps_the_song_library():
    result = analyze(SIMPLE)
    store.save_set(result, SIMPLE)
    songs = store.list_songs()
    titles = {song["title"] for song in songs}
    assert "Alpha" in titles


# ---------------------------------------------------------------- samples

@pytest.mark.parametrize("name", sorted(SAMPLES.keys()))
def test_every_sample_analyses(name):
    result = analyze(SAMPLES[name]["brief"])
    assert result["score"]["overall"] >= 0
    assert result["sets"]
    assert result["sets"][0]["songs"]
