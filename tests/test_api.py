"""Tests for the Setlist Forge HTTP API."""

import os
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from setlistforge.web import create_app

BRIEF = """[Set]
Name: API test gig
Venue: The Rusted Nail
Date: 2026-12-04
Slot: 45
Sets: 1
Talk: 15

[Songs]
Alpha | The A Band | G | 120 | 3:00 | 3 | opener
Bravo | The B Band | D | 130 | 3:30 | 4
Charlie | The C Band | E | 110 | 2:30 | 2 | filler
Delta | The D Band | A | 140 | 4:00 | 5 | closer
"""


@pytest.fixture()
def client():
    app = create_app()
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_health(client):
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.get_json()["status"] == "ok"


def test_index_page_is_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert b"Setlist Forge" in response.data


def test_samples_are_listed(client):
    response = client.get("/api/samples")
    assert response.status_code == 200
    samples = response.get_json()["samples"]
    assert len(samples) >= 4
    assert all("brief" in sample for sample in samples)


def test_analyze_returns_a_full_result(client):
    response = client.post("/api/analyze", json={"brief": BRIEF})
    assert response.status_code == 200
    payload = response.get_json()
    assert payload["sets"][0]["songs"][0]["title"]
    assert payload["score"]["overall"] > 0
    assert "findings" in payload
    assert "rehearsal" in payload


def test_analyze_rejects_a_brief_with_no_songs(client):
    response = client.post("/api/analyze", json={"brief": "[Set]\nName: nothing\n"})
    assert response.status_code == 400
    assert "No songs" in response.get_json()["error"]


def test_export_markdown(client):
    response = client.post("/api/export", json={"brief": BRIEF, "format": "markdown"})
    assert response.status_code == 200
    assert "text/markdown" in response.headers["Content-Type"]
    assert b"Alpha" in response.data


def test_export_unknown_format(client):
    response = client.post("/api/export", json={"brief": BRIEF, "format": "docx"})
    assert response.status_code == 400


def test_save_list_and_delete_a_set(client):
    response = client.post("/api/sets", json={"brief": BRIEF})
    assert response.status_code == 200
    set_id = response.get_json()["id"]

    listing = client.get("/api/sets").get_json()["sets"]
    assert any(record["id"] == set_id for record in listing)

    detail = client.get("/api/sets/%d" % set_id)
    assert detail.status_code == 200
    assert detail.get_json()["name"] == "API test gig"

    rated = client.post("/api/sets/%d/rating" % set_id, json={"rating": 5})
    assert rated.status_code == 200

    exported = client.get("/api/sets/%d/export/csv" % set_id)
    assert exported.status_code == 200
    assert b"Alpha" in exported.data

    assert client.delete("/api/sets/%d" % set_id).status_code == 200
    assert client.get("/api/sets/%d" % set_id).status_code == 404


def test_song_library_endpoint(client):
    client.post("/api/sets", json={"brief": BRIEF})
    songs = client.get("/api/songs").get_json()["songs"]
    assert any(song["title"] == "Alpha" for song in songs)
