"""Setlist Forge - a local-first setlist, running-time and stage-run planner.

Paste a set brief, get an ordered setlist that fits the slot, a running
time with talk time included, a capo plan, the gear list, the vocal load,
a rehearsal plan and a scored review of what would go wrong on the night.

Everything runs locally.  No API keys, no network calls, no LLM.
"""

__version__ = "1.0.0"


def analyze(brief_text):
    """Analyze a brief (see setlistforge.engine.analyze)."""
    from .engine import analyze as _analyze
    return _analyze(brief_text)
