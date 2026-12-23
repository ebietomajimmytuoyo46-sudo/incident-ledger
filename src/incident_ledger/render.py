"""Markdown output."""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date, datetime, timedelta, tzinfo

from incident_ledger.analysis import ENOUGH, Clues, Trends, clues, gaps
from incident_ledger.model import Incident
from incident_ledger.sources import Entry, Kind


def duration(value: timedelta) -> str:
    minutes = round(value.total_seconds() / 60)
    hours, rest = divmod(minutes, 60)
    if not hours:
        return f"{rest} min"
    return f"{hours} h {rest} min" if rest else f"{hours} h"


def _cell(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def _table(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    lines = [f"| {' | '.join(header)} |", f"|{' --- |' * len(header)}"]
    return lines + [f"| {' | '.join(map(_cell, row))} |" for row in rows]


def timeline(entries: Sequence[Entry], zone: tzinfo) -> str:
    rows = []
    previous: date | None = None
    for entry in entries:
        local = entry.at.astimezone(zone)
        # The date is shown only when it changes, which makes midnight hard to miss.
        clock = f"{local:%H:%M:%S}" if local.date() == previous else f"{local:%d %b %H:%M:%S}"
        previous = local.date()
        text = f"**{entry.text}**" if entry.kind is Kind.MILESTONE else entry.text
        rows.append((clock, entry.kind, entry.source, text))
    return "\n".join(_table(("Time", "Kind", "Source", "What happened"), rows))


def _clues(incident: Incident, found: Clues, zone: tzinfo) -> list[str]:
    def clock(at: datetime) -> str:
        return f"{at.astimezone(zone):%H:%M}"

    lines = []
    if found.first_signal:
        early = incident.detected - found.first_signal.at
        lines.append(
            f"- **Earliest signal:** {found.first_signal.text} at {clock(found.first_signal.at)}, "
            f"{duration(early)} before anyone noticed. Should it have raised an alert?"
        )
    if found.last_change:
        before = incident.started - found.last_change.at
        lines.append(
            f"- **Last change before it started:** {found.last_change.text} at "
            f"{clock(found.last_change.at)}, {duration(before)} earlier. "
            "This is a lead, not proof."
        )
    return lines


def review(incident: Incident, entries: Sequence[Entry], zone: tzinfo) -> str:
    started = incident.started.astimezone(zone)
    lines = [
        f"# {incident.title}",
        "",
        f"**Service:** {incident.service} | **Severity:** {incident.severity} | "
        f"**Started:** {started:%d %B %Y, %H:%M} ({zone})",
        "",
        *_table(
            ("Time to detect", "Time to mitigate", "Time to resolve"),
            [
                (
                    duration(incident.time_to_detect),
                    duration(incident.time_to_mitigate),
                    duration(incident.resolved - incident.started),
                )
            ],
        ),
    ]
    if missing := gaps(incident):
        lines += ["", "> **This review is not finished:**", *(f"> - {m}" for m in missing)]
    lines += ["", "## Impact", "", incident.impact or "_To do._"]
    lines += ["", f"## Cause: {incident.cause}", "", incident.explanation or "_To do._"]
    if hints := _clues(incident, clues(incident, entries), zone):
        lines += ["", "## Questions from the evidence", "", *hints]
    if incident.went_well:
        lines += ["", "## What went well", "", *(f"- {w}" for w in incident.went_well)]
    if incident.actions:
        rows = [
            (
                a.description,
                a.purpose,
                a.owner or "nobody",
                f"done {a.done}" if a.done else str(a.due or "no date"),
            )
            for a in incident.actions
        ]
        lines += ["", "## Actions", "", *_table(("Action", "Purpose", "Owner", "Due"), rows)]
    return "\n".join([*lines, "", "## Timeline", "", timeline(entries, zone)])


def trends(result: Trends, today: date) -> str:
    rows = [
        (
            q.name,
            str(q.incidents),
            duration(q.detect),
            duration(q.mitigate),
            "" if q.enough else "too few to compare",
        )
        for q in result.quarters
    ]
    lines = [
        "# Incident trends",
        "",
        *_table(("Quarter", "Incidents", "Median detect", "Median mitigate", ""), rows),
    ]
    if any(not q.enough for q in result.quarters):
        lines += ["", f"Quarters with fewer than {ENOUGH} incidents can change by chance alone."]
    if result.repeats:
        lines += ["", "## Same service, same kind of cause", ""]
        lines += [
            f"- {service}: {cause}, {count} times" for service, cause, count in result.repeats
        ]
    if result.overdue:
        lines += ["", "## Overdue actions", ""]
        lines += [
            f"- {(today - a.due).days} days late: {a.description} ({a.owner or 'nobody'}, "
            f"from {incident})"
            for incident, a in result.overdue
            if a.due
        ]
    return "\n".join(lines)
