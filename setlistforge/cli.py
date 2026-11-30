"""Command line interface for Setlist Forge.

    python -m setlistforge analyze brief.txt
    python -m setlistforge analyze brief.txt --format markdown --out setlist.md
    python -m setlistforge samples --write samples/
    python -m setlistforge serve --port 5055
    python -m setlistforge list
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from typing import List, Optional

from . import store
from .brief import BriefError
from .engine import analyze as analyze_brief
from .exporters import EXPORTERS, render
from .samples import SAMPLES


def _read_brief(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8") as handle:
        return handle.read()


def _print_text(result) -> None:
    summary = result["summary"]
    score = result["score"]
    print("%s" % result["brief"].get("name", "Setlist"))
    if result["brief"].get("venue"):
        print("  venue: %s" % result["brief"]["venue"])
    if result["brief"].get("date"):
        print("  date:  %s" % result["brief"]["date"])
    print("  score: %d/100 (%s)" % (score["overall"], score["band"]["label"]))
    print("")
    for plan in result["sets"]:
        runtime = plan["runtime"]
        print("%s - %d songs, %s%s" % (
            plan["name"], plan["song_count"], runtime["total_text"],
            " of %s" % runtime["target_text"] if runtime.get("target_text") else ""))
        for entry in plan["songs"]:
            move = ""
            if entry.get("capo"):
                move = " capo %d" % entry["capo"]
            elif entry.get("transpose_down"):
                move = " down %d st" % entry["transpose_down"]
            print("  %2d. %-34s %-5s %-6s%s" % (
                entry["position"],
                entry["title"][:34],
                entry.get("key") or "",
                entry.get("length_text") or "",
                move,
            ))
        if plan["trim"]["needed"]:
            print("     trim: over by %s - drop %s -> %s" % (
                plan["trim"]["over_text"], ", ".join(plan["trim"]["drop"]),
                plan["trim"]["result_text"]))
        print("")
    if result["findings"]:
        print("What to fix")
        for finding in result["findings"][:8]:
            print("  [%s] %s" % (finding["severity"].upper(), finding["title"]))
            print("      %s" % finding["fix"])
        print("")
    print(summary["headline"])


def _write_samples(folder: str) -> List[str]:
    if not os.path.isdir(folder):
        os.makedirs(folder, exist_ok=True)
    written = []
    for key, sample in SAMPLES.items():
        path = os.path.join(folder, "%s.txt" % key)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(sample["brief"])
        written.append(path)
    return written


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="setlistforge",
        description="Setlist Forge - plan a set that fits the slot and survives the night.",
    )
    commands = parser.add_subparsers(dest="command")

    analyze_parser = commands.add_parser("analyze", help="analyse a brief file")
    analyze_parser.add_argument("brief", nargs="?", default="-", help="brief file, or - for stdin")
    analyze_parser.add_argument(
        "--format", default="text",
        choices=["text"] + sorted(EXPORTERS.keys()),
        help="text, markdown, csv, json or ics",
    )
    analyze_parser.add_argument("--out", help="write the output to a file")

    samples_parser = commands.add_parser("samples", help="show or write the built-in samples")
    samples_parser.add_argument("--write", metavar="DIR", help="write the samples to this folder")

    serve_parser = commands.add_parser("serve", help="run the web app")
    serve_parser.add_argument("--host", default="127.0.0.1")
    serve_parser.add_argument("--port", type=int, default=5055)
    serve_parser.add_argument("--debug", action="store_true")

    commands.add_parser("list", help="list saved setlists")

    export_parser = commands.add_parser("export", help="export a saved setlist")
    export_parser.add_argument("id", type=int)
    export_parser.add_argument("--format", default="markdown", choices=sorted(EXPORTERS.keys()))
    export_parser.add_argument("--out")

    args = parser.parse_args(argv)

    if not args.command:
        parser.print_help()
        return 1

    if args.command == "samples":
        if args.write:
            for path in _write_samples(args.write):
                print(path)
        else:
            for key, sample in SAMPLES.items():
                print("%-20s %s" % (key, sample["label"]))
        return 0

    if args.command == "serve":
        from .web import create_app
        application = create_app()
        application.run(host=args.host, port=args.port, debug=args.debug)
        return 0

    if args.command == "list":
        records = store.list_sets()
        if not records:
            print("No saved setlists yet.")
            return 0
        for record in records:
            print("%3d  %-34s %-10s score %-4s %s" % (
                record["id"], record["name"][:34], record["show_date"] or "-",
                record["score"] if record["score"] is not None else "-",
                record["band_label"] or "",
            ))
        return 0

    if args.command == "export":
        record = store.get_set(args.id)
        if not record:
            print("No saved set with id %d" % args.id, file=sys.stderr)
            return 1
        body = render(record["result"], args.format)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(body)
            print(args.out)
        else:
            sys.stdout.write(body)
        return 0

    if args.command == "analyze":
        try:
            brief_text = _read_brief(args.brief)
        except OSError as exc:
            print("Could not read the brief: %s" % exc, file=sys.stderr)
            return 1
        try:
            result = analyze_brief(brief_text)
        except BriefError as exc:
            print(str(exc), file=sys.stderr)
            return 1
        if args.format == "text":
            body = None
        else:
            body = render(result, args.format)
        if args.out:
            with open(args.out, "w", encoding="utf-8") as handle:
                handle.write(body if body is not None else json.dumps(result, indent=2))
            print(args.out)
        elif body is not None:
            sys.stdout.write(body)
        else:
            _print_text(result)
        return 0

    parser.print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
