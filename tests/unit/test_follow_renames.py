"""
--follow-renames (scraplog/renames.py): a file renamed without changes (R100) is one file
under its latest path. Logs come from a real git repository made by the tests.

Run with:
    pytest tests/unit/test_follow_renames.py -v
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.renames import FileLine, follow_renames, parse_file_line, path_events

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "", "COLUMNS": "200"}
PRETTY = "--pretty=format:==%an;%ae;%ad=="


@pytest.mark.parametrize("line, expected", [
    ("src/a.py\n", FileLine("", "src/a.py", None, None)),            # --name-only
    ("M\tsrc/a.py\n", FileLine("M", "src/a.py", None, None)),
    ("D\tsrc/a.py", FileLine("D", "src/a.py", None, None)),
    ("R100\told dir/a.py\tnew/b.py\n", FileLine("R", "new/b.py", "old dir/a.py", 100)),
    ("R087\ta.py\tb.py", FileLine("R", "b.py", "a.py", 87)),
    ("C075\ta.py\tb.py", FileLine("C", "b.py", "a.py", 75)),
    ("Makefile\n", FileLine("", "Makefile", None, None)),
])
def test_parse_file_line(line, expected):
    assert parse_file_line(line) == expected


def entries(*files_per_commit):
    return [(("dev@x.org", "x"), list(files), "t") for files in files_per_commit]


def names(result):
    return [files for _, files, _ in result]


def test_a_chain_of_pure_renames_is_one_file_under_its_latest_path():
    # newest first: commit 0 edits c, 1 renames b->c, 2 renames a->b, 3 edits a
    events = {1: path_events([parse_file_line("R100\tb\tc")]), 2: path_events([parse_file_line("R100\ta\tb")])}
    result = follow_renames(entries(["c"], ["c"], ["b"], ["a"]), [0, 1, 2, 3], events, 4, oldest_first=False)
    assert names(result) == [["c"], ["c"], ["c"], ["c"]]


def test_a_rename_in_a_commit_that_was_left_out_is_still_followed():
    # commit 1 (e.g. by an excluded bot) has no entry, but its rename a->b is followed
    events = {1: path_events([parse_file_line("R100\ta\tb")])}
    result = follow_renames(entries(["b"], ["a"]), [0, 2], events, 3, oldest_first=False)
    assert names(result) == [["b"], ["b"]]


def test_a_path_used_again_after_a_rename_is_a_new_file():
    # oldest first: a edited, a->b, a new file a
    events = {1: path_events([parse_file_line("R100\ta\tb")])}
    result = follow_renames(entries(["a"], ["b"], ["a"]), [0, 1, 2], events, 3, oldest_first=True)
    assert names(result) == [["b"], ["b"], ["a"]]


def test_renames_with_changes_and_copies_are_not_followed():
    lines = [parse_file_line("R099\ta\tb"), parse_file_line("C100\tx\ty")]
    result = follow_renames(entries(["a", "x"], ["b", "y"]), [0, 1], {1: path_events(lines)}, 2, oldest_first=True)
    assert names(result) == [["a", "x"], ["b", "y"]]


# --- a real repository ------------------------------------------------------------------------

# Alice creates a.py; Bob moves it to b.py unchanged (R100); Carol edits b.py; Dave renames it
# to c.py and edits it (R < 100, not followed); Eve edits c.py; Frank creates a new a.py.
HISTORY = [
    ("Alice", "10:00", "add a.py", None),
    ("Bob", "11:00", "mv a.py b.py", None),
    ("Carol", "12:00", "edit b.py", 0),
    ("Dave", "13:00", "mv b.py c.py", 1),
    ("Eve", "14:00", "edit c.py", 2),
    ("Frank", "15:00", "add a.py", None),
]


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    git = shutil.which("git")
    assert git, "git is needed (it is needed to make the input logs anyway)"
    path = tmp_path_factory.mktemp("repo")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def g(*args, **extra):
        subprocess.run([git, *args], cwd=path, check=True, capture_output=True, env={**env, **extra})

    g("init", "-q")
    content = [f"line {i}\n" for i in range(20)]
    for name, time, action, changed_line in HISTORY:
        verb, *files = action.split()
        if verb == "mv":
            g("mv", *files)
        if changed_line is not None:
            content[changed_line] = f"changed by {name}\n"
        if verb != "mv" or changed_line is not None:
            (path / files[-1]).write_text("".join(content) if files[-1] != "a.py" or name == "Alice"
                                          else "a new file\n")
        g("add", "-A")
        date = f"2024-01-01T{time}:00+0000"
        g("commit", "-q", "-m", action, GIT_AUTHOR_NAME=name, GIT_AUTHOR_EMAIL=f"{name.lower()}@x.org",
          GIT_AUTHOR_DATE=date, GIT_COMMITTER_NAME=name, GIT_COMMITTER_EMAIL=f"{name.lower()}@x.org",
          GIT_COMMITTER_DATE=date)

    def log(*options):
        return subprocess.run([git, "-c", "log.date=default", "log", PRETTY, *options], cwd=path, check=True,
                              capture_output=True, text=True, env=env).stdout + "\n"
    return log


def run(tmp_path, log, *args):
    (tmp_path / "t.IN").write_text(log)
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-r", "t.IN",
                             "-t", "inter_individual_graph_weighted", *args],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = [line for line in (tmp_path / "t.WeightedNetwork.edges.csv").read_text().splitlines()
            if not line.startswith("#")][1:]
    return [row.split(",")[:3] for row in rows], result.stdout


WITHOUT_FOLLOWING = [["alice@x.org", "frank@x.org", "1"],   # the old and the new a.py are one path
                     ["bob@x.org", "carol@x.org", "1"], ["dave@x.org", "eve@x.org", "1"]]


def test_the_log_has_the_renames(repo):
    log = repo("--name-status", "-M")
    assert "R100\ta.py\tb.py" in log
    assert "\tb.py\tc.py" in log and "R100\tb.py\tc.py" not in log


def test_without_the_option_name_status_gives_the_same_network_as_name_only(repo, tmp_path):
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    assert run(tmp_path / "a", repo("--name-only"))[0] == WITHOUT_FOLLOWING
    assert run(tmp_path / "b", repo("--name-status", "-M"))[0] == WITHOUT_FOLLOWING


@pytest.mark.parametrize("order", [(), ("--reverse",)])
def test_follow_renames(repo, tmp_path, order):
    pairs, stdout = run(tmp_path, repo("--name-status", "-M", *order), "--follow-renames")

    # a.py and b.py are one file (Alice, Bob, Carol); c.py is another (Dave, Eve); Frank's a.py
    # is a new file, edited by no one else
    assert pairs == [["alice@x.org", "bob@x.org", "1"], ["alice@x.org", "carol@x.org", "1"],
                     ["bob@x.org", "carol@x.org", "1"], ["dave@x.org", "eve@x.org", "1"]]
    assert "followed 1 of 2 renames" in stdout
    renames = [line for line in (tmp_path / "t.WeightedNetwork.renames.csv").read_text().splitlines()
               if not line.startswith("#")]
    assert renames[0] == "commit_time,old_path,new_path,similarity,followed"
    # in log order (newest first unless --reverse); Dave's rename changed the file: below 100%
    rows = [row.split(",")[1:] for row in renames[1:]]
    if order:
        rows.reverse()
    (dave_old, dave_new, dave_similarity, dave_followed), bob = rows
    assert (dave_old, dave_new, dave_followed) == ("b.py", "c.py", "no") and int(dave_similarity) < 100
    assert bob == ["a.py", "b.py", "100", "yes"]
    graphml = (tmp_path / "t.WeightedNetwork.graphML").read_text()
    assert '"follow_renames": true' in graphml.replace("&quot;", '"')


def test_follow_renames_in_the_temporal_network(repo, tmp_path):
    (tmp_path / "t.IN").write_text(repo("--name-status", "-M"))
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-r", "t.IN", "--follow-renames",
                             "-t", "inter_individual_graph_temporal"],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = [line.split(",")[:3] for line in (tmp_path / "t.temporal.edges.csv").read_text().splitlines()
            if not line.startswith("#")][1:]
    assert rows == [["alice@x.org", "bob@x.org", "1"], ["alice@x.org", "carol@x.org", "1"],
                    ["bob@x.org", "carol@x.org", "1"], ["dave@x.org", "eve@x.org", "1"]]


def test_follow_renames_on_a_name_only_log_warns_and_changes_nothing(repo, tmp_path):
    pairs, stdout = run(tmp_path, repo("--name-only"), "--follow-renames")
    assert pairs == WITHOUT_FOLLOWING
    assert "the log has no renames" in stdout



def test_a_path_used_again_after_a_deletion_is_the_same_file():
    # oldest first: a edited, a deleted, a new file a: named by its latest path, a, as
    # without --follow-renames (decided 2026-11-19)
    events = {1: path_events([parse_file_line("D\ta")])}
    result = follow_renames(entries(["a"], ["a"], ["a"]), [0, 1, 2], events, 3, oldest_first=True)
    assert names(result) == [["a"], ["a"], ["a"]]
