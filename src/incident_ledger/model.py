"""An incident record, and strict parsing of the file that holds it."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from enum import StrEnum
from pathlib import Path
from typing import Any, TypeVar

import yaml

T = TypeVar("T", bound=StrEnum)


class LedgerError(Exception):
    """A record or a source that cannot be trusted."""


class Cause(StrEnum):
    CHANGE = "change"
    CAPACITY = "capacity"
    DEPENDENCY = "dependency"
    DEFECT = "defect"
    CONFIGURATION = "configuration"
    UNKNOWN = "unknown"


class Purpose(StrEnum):
    PREVENT = "prevent"
    DETECT = "detect"
    RECOVER = "recover"


@dataclass(frozen=True)
class Action:
    description: str
    purpose: Purpose
    owner: str
    due: date | None
    done: date | None

    def overdue(self, today: date) -> bool:
        return self.done is None and self.due is not None and self.due < today


@dataclass(frozen=True)
class Incident:
    folder: Path
    title: str
    service: str
    severity: int
    started: datetime
    detected: datetime
    mitigated: datetime
    resolved: datetime
    impact: str
    cause: Cause
    explanation: str
    went_well: tuple[str, ...]
    actions: tuple[Action, ...]

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def time_to_detect(self) -> timedelta:
        return self.detected - self.started

    @property
    def time_to_mitigate(self) -> timedelta:
        """How long users were affected. More useful than the time until the ticket closed."""
        return self.mitigated - self.started


def moment(value: Any, where: str) -> datetime:
    """Accept only times with an offset. A guess here would shift the whole timeline."""
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.strip())
        except ValueError as exc:
            raise LedgerError(f"{where}: {value!r} is not a time") from exc
    if not isinstance(value, datetime):
        raise LedgerError(f"{where}: needs a date and a time, such as 2026-01-31T14:05:00Z")
    if value.tzinfo is None:
        raise LedgerError(f"{where}: {value} has no time zone. Add Z or an offset such as -05:00")
    return value.astimezone(UTC)


def _day(value: Any, where: str) -> date | None:
    if value is None or type(value) is date:
        return value
    raise LedgerError(f"{where}: needs a date such as 2026-01-31")


def _choice(kind: type[T], value: Any, where: str) -> T:
    try:
        return kind(value)
    except ValueError as exc:
        raise LedgerError(f"{where}: {value!r} is not one of {', '.join(kind)}") from exc


FIELDS = {
    *("title", "service", "severity", "started", "detected", "mitigated", "resolved"),
    *("impact", "cause", "explanation", "went_well", "actions"),
}
ACTION_FIELDS = {"description", "purpose", "owner", "due", "done"}


def _keys(entry: Any, allowed: set[str], required: set[str], where: str) -> dict[str, Any]:
    if not isinstance(entry, dict):
        raise LedgerError(f"{where}: must be a mapping")
    # A misspelled key would otherwise look like a missing answer.
    if unknown := sorted(map(str, entry.keys() - allowed)):
        raise LedgerError(f"{where}: unknown field {', '.join(unknown)}")
    if missing := sorted(required - entry.keys()):
        raise LedgerError(f"{where}: missing field {', '.join(missing)}")
    return entry


def _action(entry: Any, where: str) -> Action:
    entry = _keys(entry, ACTION_FIELDS, {"description", "purpose"}, where)
    return Action(
        description=str(entry["description"]),
        purpose=_choice(Purpose, entry["purpose"], f"{where}: purpose"),
        owner=str(entry.get("owner") or ""),
        due=_day(entry.get("due"), f"{where}: due"),
        done=_day(entry.get("done"), f"{where}: done"),
    )


def load(folder: Path) -> Incident:
    path = folder / "incident.yaml"
    try:
        document = yaml.safe_load(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        raise LedgerError(f"{path}: {exc}") from exc
    where = str(path)
    optional = {"impact", "explanation", "went_well", "actions"}
    entry = _keys(document, FIELDS, FIELDS - optional, where)
    if entry["severity"] not in (1, 2, 3, 4):
        raise LedgerError(f"{where}: severity must be 1 (worst) to 4")

    times = ("started", "detected", "mitigated", "resolved")
    at = {name: moment(entry[name], f"{where}: {name}") for name in times}
    for earlier, later in zip(times, times[1:], strict=False):
        if at[later] < at[earlier]:
            raise LedgerError(f"{where}: {later} is before {earlier}")
    return Incident(
        folder=folder.resolve(),
        title=str(entry["title"]),
        service=str(entry["service"]),
        severity=entry["severity"],
        impact=str(entry.get("impact") or "").strip(),
        cause=_choice(Cause, entry["cause"], f"{where}: cause"),
        explanation=str(entry.get("explanation") or "").strip(),
        went_well=tuple(map(str, entry.get("went_well") or [])),
        actions=tuple(
            _action(a, f"{where}: action {n}") for n, a in enumerate(entry.get("actions") or [], 1)
        ),
        **at,
    )


def load_all(root: Path) -> list[Incident]:
    folders = sorted(p.parent for p in root.glob("*/incident.yaml"))
    if not folders:
        raise LedgerError(f"{root}: no incidents found")
    return sorted(map(load, folders), key=lambda i: i.started)
