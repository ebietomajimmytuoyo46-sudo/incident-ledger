from datetime import timedelta

import pytest

from incident_ledger.model import LedgerError, load, load_all


def test_offsets_are_converted(write):
    folder = write(started="2026-03-02T05:00:00-05:00")
    assert load(folder).time_to_detect == timedelta(minutes=10)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"started": "2026-03-02T10:00:00"}, "no time zone"),
        ({"started": "2026-03-02"}, "needs a date and a time"),
        ({"started": "this morning"}, "is not a time"),
        ({"detected": "2026-03-02T09:00:00Z"}, "detected is before started"),
        ({"severity": 5}, "severity must be"),
        ({"cause": "gremlins"}, "is not one of"),
        ({"service": None}, "missing field service"),
        ({"imapct": "typo"}, "unknown field imapct"),
        ({"actions": [{"description": "x", "purpose": "hope"}]}, "is not one of"),
        ({"actions": [{"description": "x", "purpose": "detect", "due": "soon"}]}, "needs a date"),
    ],
)
def test_bad_records_are_refused(write, changes, message):
    with pytest.raises(LedgerError, match=message):
        load(write(**changes))


def test_incidents_are_ordered_by_time_not_by_name(write, tmp_path):
    write("b")
    write("a", started="2026-03-02T10:05:00Z")
    assert [i.id for i in load_all(tmp_path)] == ["b", "a"]


def test_an_empty_folder_is_an_error(tmp_path):
    with pytest.raises(LedgerError, match="no incidents"):
        load_all(tmp_path)
