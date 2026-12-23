from datetime import date, timedelta

import pytest

from incident_ledger.analysis import clues, gaps, trends
from incident_ledger.model import Cause, load, load_all
from incident_ledger.sources import timeline

TODAY = date(2026, 6, 1)


def deployment(at, ref):
    return {"ref": ref, "sha": "0" * 40, "environment": "prod", "created_at": at}


def test_the_nearest_change_before_the_start_is_the_lead(write):
    changes = [
        deployment("2026-03-02T09:20:00Z", "older"),
        deployment("2026-03-02T09:55:00Z", "nearest"),
        deployment("2026-03-02T10:30:00Z", "rollback"),
        deployment("2026-03-01T10:00:00Z", "yesterday"),
    ]
    incident = load(write(files={"github-deployments.json": changes}))
    found = clues(incident, timeline(incident))
    assert "nearest" in found.last_change.text
    assert found.first_signal is None


def test_a_signal_after_detection_is_not_an_early_warning(write):
    alarm = {
        "AlarmName": "5xx",
        "Timestamp": "2026-03-02T10:15:00Z",
        "HistorySummary": "Alarm updated from OK to ALARM",
    }
    incident = load(write(files={"cloudwatch-alarms.json": {"AlarmHistoryItems": [alarm]}}))
    assert clues(incident, timeline(incident)).first_signal is None


def test_a_complete_review_has_no_gaps(write):
    assert gaps(load(write())) == []


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"impact": None}, "impact is empty"),
        ({"explanation": None}, "explanation is empty"),
        ({"explanation": "Caused by human error."}, "blames a person"),
        ({"cause": "unknown"}, "cause is unknown"),
        ({"actions": None}, "no actions"),
        (
            {"actions": [{"description": "x", "purpose": "recover", "done": "2026-03-03"}]},
            "nothing prevents or detects",
        ),
        ({"actions": [{"description": "x", "purpose": "prevent"}]}, "no owner or due date"),
    ],
)
def test_gaps(write, changes, message):
    (gap,) = gaps(load(write(**changes)))
    assert message in gap


def test_an_unknown_cause_is_acceptable_for_a_minor_incident(write):
    assert gaps(load(write(cause="unknown", severity=4))) == []


def test_one_very_long_incident_does_not_hide_the_rest(write, tmp_path):
    for n in range(4):
        write(f"short-{n}")
    write("long", mitigated="2026-03-04T10:00:00Z", resolved="2026-03-04T10:00:00Z")
    (quarter,) = trends(load_all(tmp_path), TODAY).quarters
    assert quarter.mitigate == timedelta(minutes=40)
    assert quarter.enough


def test_repeats_and_overdue_actions(write, tmp_path):
    write("one")
    write("two", actions=None)
    write("other", service="search", cause="unknown", actions=None)
    result = trends(load_all(tmp_path), TODAY)
    assert result.repeats == (("checkout", Cause.DEFECT, 2),)
    assert [name for name, _ in result.overdue] == ["one"]


def test_finished_actions_are_never_overdue(write, tmp_path):
    done = {"description": "x", "purpose": "prevent", "due": "2026-04-01", "done": "2026-05-01"}
    write(actions=[done])
    assert trends(load_all(tmp_path), TODAY).overdue == ()
