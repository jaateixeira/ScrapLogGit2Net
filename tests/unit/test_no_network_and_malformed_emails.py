"""
Two failures seen when running scrapLog on tens of thousands of small logs:

1. A log that leaves no commit with files after parsing and filtering (an empty log, a log
   whose files are all removed by -ie, or whose authors are all left out) crashed with
   "TypeError: object of type 'NoneType' has no len()". It now stops with the usual
   no-network message and EXIT_NO_NETWORK (3), like a log without co-edits.
2. An author e-mail with nothing before or after the '@' ('@name', 'name@') got no
   affiliation, and the export of the whole network failed. Such commits are now left out
   with a warning, like e-mails without '@'; --keep-malformed-emails keeps all of them, the
   e-mail as written being the node, with the affiliation 'unknown_by_ScrapLog'.

Run with:
    pytest tests/unit/test_no_network_and_malformed_emails.py -v
"""

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.core.models import ProcessingState
from scraplog.exit_codes import EXIT_NO_NETWORK
from scraplog.identity import UNKNOWN_AFFILIATION, node_affiliation

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "MPLBACKEND": "Agg", "PATH": os.environ.get("PATH", "")}

DOCS_ONLY = """==Alice A;alice@uni.edu;Mon Mar 2 10:00:00 2026 +0200==
README.md

==Bob B;bob@corp.com;Tue Mar 3 10:00:00 2026 +0200==
README.md
"""

# alice, then three authors with e-mails that cannot be parsed, all on a.py
MALFORMED = """==Alice A;alice@uni.edu;Mon Mar 2 10:00:00 2026 +0200==
a.py

==Carol C;carol;Tue Mar 3 10:00:00 2026 +0200==
a.py

==Erin E;@erin;Wed Mar 4 10:00:00 2026 +0200==
a.py

==Fred F;fred@;Thu Mar 5 10:00:00 2026 +0200==
a.py

==Dan D;dan@localhost;Fri Mar 6 10:00:00 2026 +0200==
a.py
"""


def scraplog(tmp_path, log, *options, network_type=None):
    (tmp_path / "in.IN").write_text(log)
    args = ["-r", "in.IN", "-o", "out.graphML", *options]
    if network_type:
        args += ["-t", network_type]
    return subprocess.run([sys.executable, "-m", "scraplog.scraplog", *args], cwd=tmp_path,
                          capture_output=True, text=True, env=ENV, timeout=120)


def edges(tmp_path):
    with open(tmp_path / "out.edges.csv") as f:
        return sorted((r["source"], r["target"]) for r in csv.DictReader(line for line in f if not line.startswith("#")))


@pytest.mark.parametrize("log, options", [
    ("", ()),                                         # empty log
    (DOCS_ONLY, ("-ie", ".py")),                      # every file filtered out
    (DOCS_ONLY, ("-xe", ".md")),
    (DOCS_ONLY, ("-fe", "emails.txt")),               # every author left out
])
def test_no_commit_left_exits_with_no_network(tmp_path, log, options):
    (tmp_path / "emails.txt").write_text("alice@uni.edu\nbob@corp.com\n")
    result = scraplog(tmp_path, log, *options)

    assert "NoneType" not in result.stdout + result.stderr
    assert "input did not led to the creation of a valid network" in result.stdout
    assert result.returncode == EXIT_NO_NETWORK


def test_malformed_emails_are_left_out_and_the_rest_is_exported(tmp_path):
    result = scraplog(tmp_path, MALFORMED)

    assert result.returncode == 0, result.stdout[-2000:]
    assert edges(tmp_path) == [("alice@uni.edu", "dan@localhost")]
    for email in ("'carol'", "'@erin'", "'fred@'"):
        assert f"Invalid email format: {email}" in result.stdout


@pytest.mark.parametrize("network_type", [None, "inter_individual_graph_weighted", "inter_individual_graph_temporal"])
def test_keep_malformed_emails_keeps_them_as_nodes(tmp_path, network_type):
    result = scraplog(tmp_path, MALFORMED, "--keep-malformed-emails", network_type=network_type)

    assert result.returncode == 0, result.stdout[-2000:]
    people = ["@erin", "alice@uni.edu", "carol", "dan@localhost", "fred@"]
    assert edges(tmp_path) == sorted((a, b) for i, a in enumerate(people) for b in people[i + 1:])


def test_node_affiliation_is_never_none():
    state = ProcessingState()
    assert node_affiliation("alice@uni.edu", state) == "uni"
    for email in ("carol", "@erin", "fred@"):
        assert node_affiliation(email, state) == UNKNOWN_AFFILIATION
