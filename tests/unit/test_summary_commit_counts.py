"""
The processing summary counts the commits that were actually processed, whatever the reason
the others were left out.

Run with:
    pytest tests/unit/test_summary_commit_counts.py -v
"""

from pathlib import Path

import pytest

from scraplog.bots import load_bot_rules
from scraplog.core.models import ProcessingState
from scraplog.output import print_processing_summary
from scraplog.parsing import process_file_lines

# 2 processed commits, then one each: AI agent, bot, -fe e-mail, no files
LOG = [
    "==A;a@x.com;Mon Jan 1 10:00:00 2024 +0000==\n", "f.py\n",
    "==B;b@y.com;Tue Jan 2 10:00:00 2024 +0000==\n", "f.py\n",
    "==Claude;noreply@anthropic.com;Wed Jan 3 10:00:00 2024 +0000==\n", "f.py\n",
    "==dependabot[bot];dependabot[bot]@users.noreply.github.com;Thu Jan 4 10:00:00 2024 +0000==\n", "f.py\n",
    "==C;c@z.com;Fri Jan 5 10:00:00 2024 +0000==\n", "f.py\n",
    "==D;d@w.com;Sat Jan 6 10:00:00 2024 +0000==\n",
]


@pytest.mark.parametrize("exclude, processed", [(False, 5), (True, 2)])
def test_summary_counts_processed_commits(exclude, processed, capsys):
    state = ProcessingState()
    state.bot_rules = load_bot_rules(None)
    state.exclude_ai_agents = state.exclude_bots = state.email_filtering_mode = exclude
    state.emails_to_filter = {"c@z.com"} if exclude else set()
    process_file_lines(LOG, state)
    state.affiliations = {"a@x.com": "x", "b@y.com": "y"}  # the summary needs at least one
    capsys.readouterr()

    print_processing_summary(state, Path("t.IN"), Path("t.graphML"))
    out = capsys.readouterr().out

    assert f"Successfully processed blocks: {processed}\n" in out
    assert "Skipped/invalid blocks: 1\n" in out
    assert ("Commits excluded as AI agents (--exclude-ai-agents): 1\n" in out) is exclude
