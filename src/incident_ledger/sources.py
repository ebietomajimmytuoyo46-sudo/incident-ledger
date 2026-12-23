"""Read evidence in the formats that common tools already export.

Every file is optional. A file that exists but cannot be read is an error, because a timeline
with a silent gap is misleading.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any

from incident_ledger.model import Incident, LedgerError, moment


class Kind(StrEnum):
    SIGNAL = "signal"
    CHANGE = "change"
    NOTE = "note"
    MILESTONE = "milestone"


@dataclass(frozen=True)
class Entry:
    at: datetime
    kind: Kind
    source: str
    text: str


def _kubernetes(path: Path) -> Iterator[Entry]:
    """kubectl get events -A -o json"""
    for item in json.loads(path.read_text(encoding="utf-8-sig"))["items"]:
        if item.get("type") != "Warning":
            continue
        series = item.get("series") or {}
        # Repeats are folded into one event. The first occurrence is what matters here.
        first = (
            item.get("firstTimestamp")
            or item.get("eventTime")
            or item["metadata"]["creationTimestamp"]
        )
        count = series.get("count") or item.get("count") or 1
        about = item["involvedObject"]
        name = f"{about['kind']} {about.get('namespace', '')}/{about['name']}".replace(" /", " ")
        text = f"{item['reason']} on {name}: {' '.join(item['message'].split())}"
        if count > 1:
            text += f" (seen {count} times)"
        yield Entry(moment(first, str(path)), Kind.SIGNAL, "kubernetes", text)


def _cloudwatch(path: Path) -> Iterator[Entry]:
    """aws cloudwatch describe-alarm-history --history-item-type StateUpdate"""
    for item in json.loads(path.read_text(encoding="utf-8-sig"))["AlarmHistoryItems"]:
        summary = item["HistorySummary"]
        kind = Kind.SIGNAL if summary.endswith("to ALARM") else Kind.NOTE
        text = f"{item['AlarmName']}: {summary}"
        yield Entry(moment(item["Timestamp"], str(path)), kind, "cloudwatch", text)


def _github(path: Path) -> Iterator[Entry]:
    """gh api repos/OWNER/REPO/deployments"""
    for item in json.loads(path.read_text(encoding="utf-8-sig")):
        text = f"deployed {item['ref']} ({item['sha'][:7]}) to {item['environment']}"
        yield Entry(moment(item["created_at"], str(path)), Kind.CHANGE, "github", text)


def _notes(path: Path) -> Iterator[Entry]:
    """A CSV with the columns time, who and note"""
    with path.open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            text = f"{row['who']}: {row['note']}"
            yield Entry(moment(row["time"], str(path)), Kind.NOTE, "notes", text)


READERS: dict[str, Callable[[Path], Iterator[Entry]]] = {
    "kubernetes-events.json": _kubernetes,
    "cloudwatch-alarms.json": _cloudwatch,
    "github-deployments.json": _github,
    "notes.csv": _notes,
}


def timeline(incident: Incident) -> list[Entry]:
    entries = [
        Entry(getattr(incident, name), Kind.MILESTONE, "record", f"Incident {name}")
        for name in ("started", "detected", "mitigated", "resolved")
    ]
    for name, read in READERS.items():
        path = incident.folder / name
        if not path.exists():
            continue
        try:
            entries += read(path)
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
            detail: Any = f"missing {exc}" if isinstance(exc, KeyError) else exc
            raise LedgerError(f"{path}: unexpected format: {detail}") from exc
    # Milestones come first when times are equal, so that they frame what follows.
    return sorted(entries, key=lambda e: (e.at, e.kind is not Kind.MILESTONE))
