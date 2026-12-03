"""
The log is parsed in one pass over its lines, without loading it whole.

Run with:
    pytest tests/unit/test_streaming_log.py -v
"""

import argparse
import builtins

from scraplog.core.models import ProcessingState
from scraplog.parsing import process_changelog_file

LOG = ("==A;a@x.com;Mon Jan 1 10:00:00 2024 +0000==\nf.py\n\n"
       "==B;b@y.com;Tue Jan 2 10:00:00 2024 +0000==\nf.py\ng.py\n")


class OnePassOnly:
    """A file that can only be iterated: read() and readlines() are not available."""

    def __init__(self, text):
        self.lines = iter(text.splitlines(keepends=True))

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def __iter__(self):
        return self.lines


def test_log_is_read_line_by_line(monkeypatch, tmp_path):
    log = tmp_path / "t.IN"
    real_open = builtins.open
    monkeypatch.setattr(builtins, "open",
                        lambda file, *a, **kw: OnePassOnly(LOG) if file == log else real_open(file, *a, **kw))
    state = ProcessingState()

    process_changelog_file(state, argparse.Namespace(raw=log, save=None))

    assert [(dev[0], files) for dev, files, _ in state.parsed_change_log_entries] == [
        ("a@x.com", ["f.py"]), ("b@y.com", ["f.py", "g.py"])]
