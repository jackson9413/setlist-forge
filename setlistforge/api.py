"""REST API for Setlist Forge.

Everything the web UI does, it does through these routes, so the same
thing is available to a script.
"""

from __future__ import annotations

import json
from typing import Dict

from flask import Blueprint, Response, jsonify, request

from . import store
from .brief import BriefError
from .engine import analyze
from .exporters import EXPORTERS, render
from .samples import sample_list

bp = Blueprint("api", __name__, url_prefix="/api")


def _error(message: str, status: int = 400):
    return jsonify({"error": message}), status


@bp.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "setlist-forge",
        "saved_sets": len(store.list_sets()),
    })


@bp.get("/samples")
def samples():
    return jsonify({"samples": sample_list()})


@bp.post("/analyze")
def analyze_route():
    data = request.get_json(silent=True) or {}
    brief = data.get("brief") or ""
    try:
        result = analyze(brief)
    except BriefError as exc:
        return _error(str(exc))
    except Exception as exc:  # pragma: no cover - defensive
        return _error("Could not analyse that brief: %s" % exc, 500)
    return jsonify(result)


@bp.post("/sets")
def save_set():
    data = request.get_json(silent=True) or {}
    brief = data.get("brief") or ""
    try:
        result = analyze(brief)
    except BriefError as exc:
        return _error(str(exc))
    set_id = store.save_set(result, brief)
    return jsonify({"id": set_id, "result": result})


@bp.get("/sets")
def list_sets():
    return jsonify({"sets": store.list_sets()})


@bp.get("/sets/<int:set_id>")
def get_set(set_id: int):
    record = store.get_set(set_id)
    if not record:
        return _error("No saved set with id %d" % set_id, 404)
    return jsonify(record)


@bp.post("/sets/<int:set_id>/rating")
def rate_set(set_id: int):
    data = request.get_json(silent=True) or {}
    try:
        rating = int(data.get("rating", 0))
    except (TypeError, ValueError):
        return _error("rating must be a number from 0 to 5")
    notes = data.get("notes", "")
    if not store.rate_set(set_id, rating, notes):
        return _error("No saved set with id %d" % set_id, 404)
    return jsonify({"id": set_id, "rating": rating, "notes": notes})


@bp.delete("/sets/<int:set_id>")
def delete_set(set_id: int):
    if not store.delete_set(set_id):
        return _error("No saved set with id %d" % set_id, 404)
    return jsonify({"deleted": set_id})


@bp.get("/songs")
def list_songs():
    return jsonify({"songs": store.list_songs()})


@bp.post("/export")
def export_unsaved():
    data = request.get_json(silent=True) or {}
    brief = data.get("brief") or ""
    fmt = (data.get("format") or "markdown").lower()
    if fmt not in EXPORTERS:
        return _error("Unknown format %r. Use one of: %s" % (fmt, ", ".join(sorted(EXPORTERS))))
    try:
        result = analyze(brief)
    except BriefError as exc:
        return _error(str(exc))
    body = render(result, fmt)
    mimetype, extension = EXPORTERS[fmt]
    filename = "%s.%s" % (result["brief"].get("name", "setlist").lower().replace(" ", "-"), extension)
    return Response(body, mimetype=mimetype, headers={
        "Content-Disposition": "attachment; filename=%s" % filename,
    })


@bp.get("/sets/<int:set_id>/export/<fmt>")
def export_saved(set_id: int, fmt: str):
    fmt = fmt.lower()
    if fmt not in EXPORTERS:
        return _error("Unknown format %r. Use one of: %s" % (fmt, ", ".join(sorted(EXPORTERS))))
    record = store.get_set(set_id)
    if not record:
        return _error("No saved set with id %d" % set_id, 404)
    body = render(record["result"], fmt)
    mimetype, extension = EXPORTERS[fmt]
    filename = "setlist-%d.%s" % (set_id, extension)
    return Response(body, mimetype=mimetype, headers={
        "Content-Disposition": "attachment; filename=%s" % filename,
    })
