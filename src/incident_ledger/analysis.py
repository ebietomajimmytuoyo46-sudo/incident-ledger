"""What the evidence suggests, whether a review is complete, and how incidents trend."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from statistics import median

from incident_ledger.model import Action, Cause, Incident, Purpose
from incident_ledger.sources import Entry, Kind

BEFORE_START = timedelta(hours=1)
# Medians of fewer incidents than this move too much to mean anything.
ENOUGH = 5
BLAME = re.compile(r"\b(human|user|operator|engineer)('s)? (error|mistake)|careless|negligen", re.I)


@dataclass(frozen=True)
class Clues:
    """Leads for a person to follow. None of them proves a cause."""

    first_signal: Entry | None
    last_change: Entry | None


def clues(incident: Incident, entries: Sequence[Entry]) -> Clues:
    earliest = incident.started - BEFORE_START
    signals = [e for e in entries if e.kind is Kind.SIGNAL and earliest <= e.at < incident.detected]
    changes = [e for e in entries if e.kind is Kind.CHANGE and earliest <= e.at <= incident.started]
    return Clues(signals[0] if signals else None, changes[-1] if changes else None)


def gaps(incident: Incident) -> list[str]:
    """What still stands between this record and a review people can learn from."""
    found = []
    if not incident.impact:
        found.append("impact is empty: say who was affected and how")
    if not incident.explanation:
        found.append("explanation is empty: describe how the failure happened")
    elif BLAME.search(incident.explanation):
        found.append("explanation blames a person: ask what let one mistake reach production")
    if incident.cause is Cause.UNKNOWN and incident.severity <= 2:
        found.append("cause is unknown for a serious incident: keep investigating")
    if not incident.actions:
        found.append("there are no actions")
    elif all(a.purpose is Purpose.RECOVER for a in incident.actions):
        found.append("every action is about recovery: nothing prevents or detects a repeat")
    for number, action in enumerate(incident.actions, 1):
        missing = [n for n, v in (("owner", action.owner), ("due date", action.due)) if not v]
        if missing and action.done is None:
            found.append(f"action {number} has no {' or '.join(missing)}")
    return found


@dataclass(frozen=True)
class Quarter:
    name: str
    incidents: int
    detect: timedelta
    mitigate: timedelta

    @property
    def enough(self) -> bool:
        return self.incidents >= ENOUGH


@dataclass(frozen=True)
class Trends:
    quarters: tuple[Quarter, ...]
    repeats: tuple[tuple[str, Cause, int], ...]
    overdue: tuple[tuple[str, Action], ...]


def _middle(values: Sequence[timedelta]) -> timedelta:
    return timedelta(seconds=median(v.total_seconds() for v in values))


def trends(incidents: Sequence[Incident], today: date) -> Trends:
    grouped: dict[str, list[Incident]] = {}
    for incident in sorted(incidents, key=lambda i: i.started):
        name = f"{incident.started.year} Q{(incident.started.month + 2) // 3}"
        grouped.setdefault(name, []).append(incident)
    # Medians, because one very long incident would hide an improvement in all the others.
    quarters = tuple(
        Quarter(
            name,
            len(group),
            _middle([i.time_to_detect for i in group]),
            _middle([i.time_to_mitigate for i in group]),
        )
        for name, group in grouped.items()
    )
    pairs = Counter((i.service, i.cause) for i in incidents if i.cause is not Cause.UNKNOWN)
    repeats = tuple((s, c, n) for (s, c), n in pairs.most_common() if n > 1)
    overdue = sorted(
        ((i.id, a) for i in incidents for a in i.actions if a.overdue(today)),
        key=lambda pair: pair[1].due or today,
    )
    return Trends(quarters, repeats, tuple(overdue))
