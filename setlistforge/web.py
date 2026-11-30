"""Flask app factory for Setlist Forge."""

from __future__ import annotations

import os

from flask import Flask, send_from_directory

from .api import bp as api_bp

STATIC_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")


def create_app() -> Flask:
    """Build the Flask application."""
    app = Flask(__name__, static_folder=STATIC_DIR, static_url_path="/static")
    app.config["JSON_SORT_KEYS"] = False
    app.register_blueprint(api_bp)

    @app.get("/")
    def index():
        return send_from_directory(STATIC_DIR, "index.html")

    @app.errorhandler(404)
    def not_found(error):
        return {"error": "Not found"}, 404

    @app.errorhandler(500)
    def server_error(error):  # pragma: no cover - defensive
        return {"error": "Server error"}, 500

    return app
