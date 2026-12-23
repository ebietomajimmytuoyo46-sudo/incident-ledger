from pathlib import Path

import pytest

from incident_ledger import cli

ROOT = Path(__file__).parent.parent
EXAMPLES = ROOT / "examples"
CHECKOUT = str(EXAMPLES / "2026-01-19-checkout-errors")


def test_the_timeline_merges_sources_in_order_and_in_local_time(capsys):
    assert cli.main(["timeline", CHECKOUT, "--timezone", "America/Toronto"]) == cli.OK
    rows = capsys.readouterr().out.splitlines()[2:]
    assert rows[0].startswith("| 19 Jan 09:07:55 | change")
    # The alarm file uses -05:00 and the other files use Z.
    order = [r.split("|")[3].strip() for r in rows]
    assert order[:5] == ["github", "record", "kubernetes", "cloudwatch", "record"]


def test_a_date_is_shown_again_after_midnight(capsys):
    cli.main(["timeline", str(EXAMPLES / "2026-05-06-login-outage")])
    out = capsys.readouterr().out
    assert "06 May 22:50:00" in out
    assert "07 May 00:20:00" in out


def test_check_fails_while_a_review_is_unfinished(capsys):
    assert cli.main(["check", str(EXAMPLES)]) == cli.UNFINISHED
    assert "2 of 3 reviews are complete" in capsys.readouterr().out


def test_an_unfinished_review_says_so(capsys):
    cli.main(["review", str(EXAMPLES / "2026-02-11-slow-search")])
    assert "This review is not finished" in capsys.readouterr().out


def test_trends_warn_about_small_numbers(capsys):
    assert cli.main(["trends", str(EXAMPLES)]) == cli.OK
    out = capsys.readouterr().out
    assert "too few to compare" in out
    assert "days late: Run the load test" in out


def test_a_missing_incident_has_its_own_exit_code(tmp_path, capsys):
    assert cli.main(["review", str(tmp_path)]) == cli.UNREADABLE
    assert "incident.yaml" in capsys.readouterr().err


def test_an_unknown_time_zone_is_a_usage_error():
    with pytest.raises(SystemExit):
        cli.main(["timeline", CHECKOUT, "--timezone", "Mars/Base"])


def test_the_readme_example_is_real_output(capsys):
    cli.main(["review", CHECKOUT, "--timezone", "America/Toronto"])
    section = capsys.readouterr().out.split("## Questions from the evidence\n\n")[1]
    assert section.split("\n\n")[0] in (ROOT / "README.md").read_text(encoding="utf-8")
