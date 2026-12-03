"""
Commit dates not in git's default format stop scrapLog with a clear message; errors while
building the temporal network or processing a commit are not hidden.

Run with:
    pytest tests/unit/test_commit_date_format.py -v
"""

import pytest

from scraplog.core.models import ProcessingState
from scraplog.networks.temporal import extract_temporal_network_from_parsed_change_log_entries
from scraplog.parsing import process_commit_block


@pytest.mark.parametrize("date", [
    "2024-01-01 10:00:00 +0000",        # --date=iso
    "2024-01-01T10:00:00+00:00",        # --date=iso-strict
    "2024-01-01T10:00:00Z",             # --date=iso-strict, UTC
    "Mon, 1 Jan 2024 10:00:00 +0000",   # --date=rfc
    "not a date +0000",
])
def test_unsupported_date_stops(date, capsys):
    with pytest.raises(SystemExit) as exit_info:
        process_commit_block([f"==A;a@x.com;{date}==", "f.py"], ProcessingState(), 0)
    assert exit_info.value.code == 1
    assert "Unsupported commit date" in capsys.readouterr().out


def test_default_date_is_accepted():
    state = ProcessingState()
    assert process_commit_block(["==A;a@x.com;Mon Jan 1 10:00:00 2024 +0000==", "f.py"], state, 0) is True


def test_temporal_extraction_raises_instead_of_returning_none():
    state = ProcessingState()
    state.parsed_change_log_entries = [(("a@x.com", "x"), ["f.py"], "not a date +0000")]
    with pytest.raises(ValueError):
        extract_temporal_network_from_parsed_change_log_entries(state)


@pytest.mark.parametrize("function", ["resolve_person", "extract_affiliation_from_email", "extract_files_from_block"])
def test_unexpected_error_stops_instead_of_skipping(function, monkeypatch, capsys):
    def fail(*args, **kwargs):
        raise RuntimeError("boom [x]")

    monkeypatch.setattr(f"scraplog.parsing.{function}", fail)
    state = ProcessingState()
    with pytest.raises(SystemExit) as exit_info:
        process_commit_block(["==A;a@x.com;Mon Jan 1 10:00:00 2024 +0000==", "f.py"], state, 4)
    assert exit_info.value.code == 1
    out = capsys.readouterr().out
    assert "Error processing commit 5" in out and "boom" in out
    assert state.statistics.n_skipped_blocks == 0
