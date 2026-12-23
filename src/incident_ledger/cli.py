"""Command line entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from incident_ledger import __version__, analysis, model, render, sources

OK, UNFINISHED, UNREADABLE = 0, 1, 2


def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise argparse.ArgumentTypeError(f"unknown time zone {name!r}") from exc


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="incident-ledger",
        description="Build incident timelines and reviews, and track whether things improve.",
        epilog="Exit codes: 0 fine, 1 a review is unfinished, 2 a file could not be read.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, text in (
        ("timeline", "merge the evidence of one incident into one timeline"),
        ("review", "write the review of one incident as Markdown"),
    ):
        command = commands.add_parser(name, help=text)
        command.add_argument("folder", type=Path)
        command.add_argument("--timezone", type=_zone, default="UTC", help="such as Europe/London")
    for name, text in (
        ("check", "list what is missing from every review"),
        ("trends", "compare quarters and list repeats and overdue actions"),
    ):
        commands.add_parser(name, help=text).add_argument("root", type=Path)
    return parser


def _run(args: argparse.Namespace) -> int:
    if args.command in ("timeline", "review"):
        incident = model.load(args.folder)
        entries = sources.timeline(incident)
        if args.command == "timeline":
            print(render.timeline(entries, args.timezone))
        else:
            print(render.review(incident, entries, args.timezone))
        return OK

    incidents = model.load_all(args.root)
    if args.command == "trends":
        today = datetime.now(UTC).date()
        print(render.trends(analysis.trends(incidents, today), today))
        return OK

    unfinished = {i.id: found for i in incidents if (found := analysis.gaps(i))}
    for name, found in unfinished.items():
        print(name, *(f"  - {gap}" for gap in found), sep="\n")
    print(f"{len(incidents) - len(unfinished)} of {len(incidents)} reviews are complete")
    return UNFINISHED if unfinished else OK


def main(argv: Sequence[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    try:
        return _run(_parser().parse_args(argv))
    except model.LedgerError as exc:
        print(f"incident-ledger: {exc}", file=sys.stderr)
        return UNREADABLE
