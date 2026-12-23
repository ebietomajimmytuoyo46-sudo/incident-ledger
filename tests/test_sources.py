import pytest

from incident_ledger.model import LedgerError, load
from incident_ledger.sources import Kind, timeline


def event(at="2026-03-02T10:02:00Z", type_="Warning", **changes):
    base = {
        "type": type_,
        "reason": "BackOff",
        "message": "restarting\n  container",
        "firstTimestamp": at,
        "involvedObject": {"kind": "Pod", "namespace": "shop", "name": "a"},
        "metadata": {"creationTimestamp": "2026-03-02T11:00:00Z"},
    }
    return base | changes


def read(write, name, content):
    entries = timeline(load(write(files={name: content})))
    return [e for e in entries if e.kind is not Kind.MILESTONE]


def test_only_kubernetes_warnings_are_kept(write):
    events = {"items": [event(), event(type_="Normal")]}
    (entry,) = read(write, "kubernetes-events.json", events)
    assert entry.text == "BackOff on Pod shop/a: restarting container"


def test_newer_kubernetes_events_have_other_time_fields(write):
    series = event(at=None, eventTime="2026-03-02T10:03:00.123456Z", series={"count": 9})
    bare = event(at=None)
    first, second = read(write, "kubernetes-events.json", {"items": [bare, series]})
    assert (first.at.minute, second.at.minute) == (3, 0)
    assert "seen 9 times" in first.text


def test_an_alarm_that_clears_is_not_a_signal(write):
    def item(summary):
        return {
            "AlarmName": "5xx",
            "Timestamp": "2026-03-02T10:05:00+00:00",
            "HistorySummary": summary,
        }

    history = [
        item("Alarm updated from OK to ALARM"),
        item("Alarm updated from ALARM to OK"),
    ]
    entries = read(write, "cloudwatch-alarms.json", {"AlarmHistoryItems": history})
    assert [e.kind for e in entries] == [Kind.SIGNAL, Kind.NOTE]


def test_notes_may_contain_commas(write):
    text = 'time,who,note\n2026-03-02T10:20:00Z,ana,"slow, then down"\n'
    (entry,) = read(write, "notes.csv", text)
    assert entry.text == "ana: slow, then down"


@pytest.mark.parametrize(
    ("name", "content"),
    [
        ("kubernetes-events.json", "not json"),
        ("kubernetes-events.json", {"events": []}),
        ("cloudwatch-alarms.json", []),
        ("github-deployments.json", {"message": "Not Found"}),
        ("notes.csv", "when,who,note\nx,y,z\n"),
        ("notes.csv", "time,who,note\n2026-03-02 10:00,ana,no zone\n"),
    ],
)
def test_evidence_that_cannot_be_read_is_never_skipped(write, name, content):
    with pytest.raises(LedgerError, match=name):
        read(write, name, content)
