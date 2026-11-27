"""
--co-authors (scraplog/coauthors.py): co-authors of Co-authored-by trailers are credited
with every file of the commit, like its author. A co-edit is one per developer pair and
commit time, also between the people of one commit.

Run with:
    pytest tests/unit/test_co_authors.py -v
"""

import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.coauthors import CoAuthor, parse_co_author_line, split_co_author_lines

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "", "COLUMNS": "200"}
TRAILER_FORMAT = "--pretty=format:==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)"


@pytest.mark.parametrize("line, expected", [
    ("Co-authored-by: Bob <bob@x.org>\n", CoAuthor("Bob", "bob@x.org")),
    ("co-authored-by:Bob Smith  < bob@x.org >", CoAuthor("Bob Smith", "bob@x.org")),
    ("CO-AUTHORED-BY: <bob@x.org>", CoAuthor("", "bob@x.org")),
    ("Co-authored-by: Bob", None),                 # no e-mail: malformed
    ("Co-authored-by: Bob <not an e-mail>", None),
])
def test_parse_co_author_line(line, expected):
    assert parse_co_author_line(line) == expected


def test_trailers_are_split_from_the_files():
    co_authors, files, malformed = split_co_author_lines(
        ["Co-authored-by: Bob <bob@x.org>\n", "Co-authored-by: oops\n", "src/a.py\n", "M\tb.py\n"])
    assert co_authors == [CoAuthor("Bob", "bob@x.org")]
    assert files == ["src/a.py\n", "M\tb.py\n"]
    assert malformed == ["Co-authored-by: oops"]


# --- scrapLog on a hand-written log -----------------------------------------------------------

# 10:00 Alice changes a.py and b.py with co-author Bob; 11:00 Carol changes a.py;
# 12:00 the Renovate bot changes b.py with co-author Dave.
LOG = """==Alice;alice@x.org;Mon Jan 1 10:00:00 2024 +0000==
Co-authored-by: Bob <bob@x.org>
Co-authored-by: Alice <alice@x.org>

a.py
b.py

==Carol;carol@x.org;Mon Jan 1 11:00:00 2024 +0000==
a.py

==Renovate Bot;bot@renovateapp.com;Mon Jan 1 12:00:00 2024 +0000==
Co-authored-by: Dave <dave@x.org>

b.py
"""


def run(tmp_path, *args, log=LOG, network="inter_individual_graph_weighted", suffix="WeightedNetwork"):
    (tmp_path / "t.IN").write_text(log)
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-r", "t.IN", "-t", network, *args],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)
    assert result.returncode == 0, result.stdout + result.stderr
    rows = [line for line in (tmp_path / f"t.{suffix}.edges.csv").read_text().splitlines() if not line.startswith("#")]
    return [row.split(",")[:3] for row in rows[1:]], result.stdout


def identities(tmp_path, suffix="WeightedNetwork"):
    return [line for line in (tmp_path / f"t.{suffix}.identities.csv").read_text().splitlines()
            if not line.startswith("#")]


def test_without_the_option_trailers_are_ignored(tmp_path):
    pairs, _ = run(tmp_path)
    assert pairs == [["alice@x.org", "bot@renovateapp.com", "1"], ["alice@x.org", "carol@x.org", "1"]]
    assert "Bob" not in "\n".join(identities(tmp_path))


CREDITED = [
    ["alice@x.org", "bob@x.org", "1"],            # in Alice's commit: one co-edit, as between commits
    ["alice@x.org", "bot@renovateapp.com", "1"], ["alice@x.org", "carol@x.org", "1"],
    ["alice@x.org", "dave@x.org", "1"],
    ["bob@x.org", "bot@renovateapp.com", "1"], ["bob@x.org", "carol@x.org", "1"], ["bob@x.org", "dave@x.org", "1"],
    ["bot@renovateapp.com", "dave@x.org", "1"],   # in the bot's commit (b.py)
]


@pytest.mark.parametrize("network, suffix", [("inter_individual_graph_weighted", "WeightedNetwork"),
                                             ("inter_individual_graph_temporal", "temporal")])
def test_co_authors_are_credited_with_every_file(tmp_path, network, suffix):
    pairs, stdout = run(tmp_path, "--co-authors", network=network, suffix=suffix)

    assert pairs == CREDITED   # Alice, listed as her own co-author, counts once: no self-loop
    assert "3 Co-authored-by trailers, 2 co-authors credited" in stdout
    assert identities(tmp_path, suffix) == [
        "original_name,original_email,name,email,commits,co_authored,possible_duplicate,bot,ai_agent",
        "Alice,alice@x.org,Alice,alice@x.org,1,1,,,", "Bob,bob@x.org,Bob,bob@x.org,0,1,,,",
        "Renovate Bot,bot@renovateapp.com,Renovate Bot,bot@renovateapp.com,1,0,,ends in bot,",
        "Carol,carol@x.org,Carol,carol@x.org,1,0,,,", "Dave,dave@x.org,Dave,dave@x.org,0,1,,,"]


def test_the_unweighted_network_has_the_same_pairs(tmp_path):
    pairs, _ = run(tmp_path, "--co-authors", network="inter_individual_graph_unweighted", suffix="NetworkFile")
    assert [pair[:2] for pair in pairs] == [pair[:2] for pair in CREDITED]


def test_a_co_author_keeps_the_commit_of_an_excluded_author(tmp_path):
    pairs, stdout = run(tmp_path, "--co-authors", "--exclude-bots")

    # Dave still changed b.py at 12:00, after Alice and Bob
    assert pairs == [["alice@x.org", "bob@x.org", "1"], ["alice@x.org", "carol@x.org", "1"],
                     ["alice@x.org", "dave@x.org", "1"], ["bob@x.org", "carol@x.org", "1"],
                     ["bob@x.org", "dave@x.org", "1"]]
    assert "Commits excluded as bots (--exclude-bots): 0" in stdout


def test_mailmap_and_filter_apply_to_co_authors(tmp_path):
    log = LOG.replace("Co-authored-by: Bob <bob@x.org>", "Co-authored-by: Robert <bob@old.org>")
    (tmp_path / "mailmap").write_text("Bob <bob@x.org> <bob@old.org>\n")
    (tmp_path / "filter.txt").write_text("dave@x.org\n")

    pairs, _ = run(tmp_path, "--co-authors", "--mailmap", "mailmap", "-fe", "filter.txt", log=log)

    assert pairs == [pair for pair in CREDITED if "dave@x.org" not in pair]
    assert "Robert,bob@old.org,Bob,bob@x.org,0,1,,," in identities(tmp_path)


def test_co_authors_on_a_log_without_trailers_warns(tmp_path):
    log = "\n".join(line for line in LOG.splitlines() if not line.startswith("Co-authored-by")) + "\n"
    pairs, stdout = run(tmp_path, "--co-authors", log=log)
    assert pairs == [["alice@x.org", "bot@renovateapp.com", "1"], ["alice@x.org", "carol@x.org", "1"]]
    assert "the log has no Co-authored-by trailers" in stdout


# --- a real repository ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    git = shutil.which("git")
    assert git, "git is needed (it is needed to make the input logs anyway)"
    path = tmp_path_factory.mktemp("repo")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def commit(name, time, files, message):
        for file in files:
            (path / file).write_text(f"{name}\n")
        subprocess.run([git, "add", "-A"], cwd=path, check=True, env=env)
        date = f"2024-01-01T{time}:00+0000"
        subprocess.run([git, "commit", "-q", "-m", message], cwd=path, check=True, env={
            **env, "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": f"{name.lower()}@x.org", "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": f"{name.lower()}@x.org", "GIT_COMMITTER_DATE": date})

    subprocess.run([git, "init", "-q"], cwd=path, check=True, env=env)
    commit("Alice", "10:00", ["a.py", "b.py"], "pair work\n\nCo-authored-by: Bob <bob@x.org>\n"
                                              "Signed-off-by: Alice <alice@x.org>")
    commit("Carol", "11:00", ["a.py"], "solo work\n\nSigned-off-by: Carol <carol@x.org>")

    def log(*options):
        return subprocess.run([git, "-c", "log.date=default", "log", *options], cwd=path, check=True,
                              capture_output=True, text=True, env=env).stdout + "\n"
    return log


def test_git_writes_only_the_co_author_trailers(repo):
    log = repo(TRAILER_FORMAT, "--name-only")
    assert "Co-authored-by: Bob <bob@x.org>" in log
    assert "Signed-off-by" not in log


@pytest.mark.parametrize("files", ["--name-only", "--name-status"])
def test_a_real_log_with_trailers(repo, tmp_path, files):
    (tmp_path / "plain").mkdir()
    (tmp_path / "trailers").mkdir()
    (tmp_path / "credited").mkdir()
    plain, _ = run(tmp_path / "plain", log=repo("--pretty=format:==%an;%ae;%ad==", "--name-only"))
    ignored, _ = run(tmp_path / "trailers", log=repo(TRAILER_FORMAT, files))
    credited, _ = run(tmp_path / "credited", "--co-authors", log=repo(TRAILER_FORMAT, files))

    assert plain == ignored == [["alice@x.org", "carol@x.org", "1"]]
    assert credited == [["alice@x.org", "bob@x.org", "1"], ["alice@x.org", "carol@x.org", "1"],
                        ["bob@x.org", "carol@x.org", "1"]]
