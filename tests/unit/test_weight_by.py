"""
--weight-by (scraplog/weights.py): the weight of a tie is its number of co-edits (commits,
the default), the files shared in them (file-commits) or the later commit's lines added +
deleted in the shared files (lines, from a --numstat log). Weights are hand-computed.

Run with:
    pytest tests/unit/test_weight_by.py -v
"""

import io
import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

import networkx as nx
import pytest

from scraplog.renames import FileLine, apply_summary, parse_file_line, split_summary_lines
from scraplog.weights import coedit_weight, file_weight_in_lines

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "", "COLUMNS": "200"}


@pytest.mark.parametrize("line, expected", [
    ("10\t2\tsrc/a.py\n", FileLine("", "src/a.py", None, None, 12, True)),
    ("-\t-\timg.png", FileLine("", "img.png", None, None, None, True)),
    ("0\t0\ta.py => c.py", FileLine("R", "c.py", "a.py", 100, 0, True)),     # pure rename
    ("1\t0\tsp ace => sp ace2", FileLine("R", "sp ace2", "sp ace", None, 1, True)),
    ("0\t0\td/{s => }/h", FileLine("R", "d/h", "d/s/h", 100, 0, True)),
    ("0\t0\td/{ => n}/f", FileLine("R", "d/n/f", "d/f", 100, 0, True)),
    ("0\t0\t{a => b}/f", FileLine("R", "b/f", "a/f", 100, 0, True)),
    ("-\t-\tbin => bin2", FileLine("R", "bin2", "bin", None, None, True)),  # binary: not known to be pure
    ("src/a.py\n", FileLine("", "src/a.py", None, None)),                  # --name-only
    ("M\tsrc/a.py", FileLine("M", "src/a.py", None, None)),                # --name-status
])
def test_parse_numstat_lines(line, expected):
    assert parse_file_line(line) == expected


def test_summary_lines_complete_the_numstat_lines():
    block = ["-\t-\tbin => bin2\n", "0\t9\tgone\n", "1\t0\tt => t2\n", "0\t0\ta => b\n", "3\t0\tnew\n",
             " rename bin => bin2 (100%)\n", " delete mode 100644 gone\n", " rename t => t2 (83%)\n",
             " copy a => b (100%)\n", " create mode 100644 new\n", " mode change 100644 => 100755 t2\n"]
    files, summary = split_summary_lines(block)
    assert files == block[:5] and len(summary) == 6
    assert apply_summary([parse_file_line(line) for line in files], summary) == [
        FileLine("R", "bin2", "bin", 100, None, True),   # a binary pure rename: known from --summary
        FileLine("D", "gone", None, None, 9, True),
        FileLine("R", "t2", "t", 83, 1, True),
        FileLine("C", "b", "a", 100, 0, True),          # a copy, not a rename
        FileLine("", "new", None, None, 3, True)]


def test_weight_of_a_coedit():
    assert [file_weight_in_lines(n) for n in (12, 0, None)] == [12, 1, 1]
    assert [coedit_weight(w, [12, 1, 3]) for w in ("commits", "file-commits", "lines")] == [1, 3, 16]
    with pytest.raises(ValueError):
        coedit_weight("loc", [1])


# --- scrapLog on a hand-written --numstat -M log (newest first, as git writes it) -------------
#
# 10:00 Alice: a.py (+10 -2), b.py (+3), img.png (binary)
# 11:00 Carol: a.py (+5 -5), b.py (+1 -1)
# 12:00 Carol: a.py (+4)
# 13:00 Carol: a.py (+7), img.png (binary)
# 14:00 Bob renames a.py to c.py unchanged (0 0: a pure rename)
# 15:00 Dave: c.py (+2 -1)
#
# Alice-Carol co-edit at 11:00 (a.py 10 + b.py 2 lines), 12:00 (a.py 4) and 13:00 (a.py 7 +
# img.png, binary: 1): commits 3, file-commits 2+1+2 = 5, lines 12+4+8 = 24.
# Bob-Dave co-edit c.py at 15:00: 1, 1, 3.
LOG = """==Dave;dave@x.org;Mon Jan 1 15:00:00 2024 +0000==
2\t1\tc.py

==Bob;bob@x.org;Mon Jan 1 14:00:00 2024 +0000==
0\t0\ta.py => c.py

==Carol;carol@x.org;Mon Jan 1 13:00:00 2024 +0000==
7\t0\ta.py
-\t-\timg.png

==Carol;carol@x.org;Mon Jan 1 12:00:00 2024 +0000==
4\t0\ta.py

==Carol;carol@x.org;Mon Jan 1 11:00:00 2024 +0000==
5\t5\ta.py
1\t1\tb.py

==Alice;alice@x.org;Mon Jan 1 10:00:00 2024 +0000==
10\t2\ta.py
3\t0\tb.py
-\t-\timg.png
"""

SUFFIX = {"inter_individual_graph_weighted": "WeightedNetwork", "inter_individual_graph_temporal": "temporal",
          "inter_individual_graph_unweighted": "NetworkFile"}


def run(tmp_path, *args, log=LOG, network="inter_individual_graph_weighted", check=True):
    (tmp_path / "t.IN").write_text(log)
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-r", "t.IN", "-t", network, *args],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)
    if check:
        assert result.returncode == 0, result.stdout + result.stderr
    return result


def edge_list(tmp_path, network="inter_individual_graph_weighted"):
    """(source, target, weight, coedits) of each row."""
    lines = [line for line in (tmp_path / f"t.{SUFFIX[network]}.edges.csv").read_text().splitlines()
             if not line.startswith("#")]
    assert lines[0].split(",")[-1] == "coedits"
    return [(r[0], r[1], int(r[2]), int(r[7])) for r in (line.split(",") for line in lines[1:])]


def graphml_weights(tmp_path):
    g = nx.read_graphml(tmp_path / "t.WeightedNetwork.graphML")
    email = nx.get_node_attributes(g, "e-mail")
    return sorted((*sorted((email[u], email[v])), w) for u, v, w in g.edges(data="weight"))


@pytest.mark.parametrize("weight_by, alice_carol, bob_dave", [
    (None, 3, 1), ("commits", 3, 1), ("file-commits", 5, 1), ("lines", 24, 3)])
def test_weighted_network(tmp_path, weight_by, alice_carol, bob_dave):
    run(tmp_path, *(["--weight-by", weight_by] if weight_by else []))

    assert edge_list(tmp_path) == [("alice@x.org", "carol@x.org", alice_carol, 3),
                                   ("bob@x.org", "dave@x.org", bob_dave, 1)]
    assert graphml_weights(tmp_path) == [("alice@x.org", "carol@x.org", alice_carol),
                                         ("bob@x.org", "dave@x.org", bob_dave)]
    parameters = next(line for line in (tmp_path / "t.WeightedNetwork.edges.csv").read_text().splitlines()
                      if line.startswith("# scraplog_parameters"))
    assert f'"weight_by": "{weight_by or "commits"}"' in parameters


def temporal_edges(tmp_path):
    with zipfile.ZipFile(tmp_path / "t.temporal.graphml.zip") as archive:
        g = nx.read_graphml(io.BytesIO(archive.read(archive.namelist()[0])))
    email = nx.get_node_attributes(g, "e-mail")
    return sorted((*sorted((email[u], email[v])), data["time"][11:16], data.get("weight"))
                  for u, v, data in g.edges(data=True))


def test_temporal_network_has_a_weight_per_coedit(tmp_path):
    run(tmp_path, "--weight-by", "lines", network="inter_individual_graph_temporal")

    assert temporal_edges(tmp_path) == [("alice@x.org", "carol@x.org", "11:00", 12),
                                        ("alice@x.org", "carol@x.org", "12:00", 4),
                                        ("alice@x.org", "carol@x.org", "13:00", 8),
                                        ("bob@x.org", "dave@x.org", "15:00", 3)]
    assert edge_list(tmp_path, "inter_individual_graph_temporal") == [("alice@x.org", "carol@x.org", 24, 3),
                                                                      ("bob@x.org", "dave@x.org", 3, 1)]


def test_without_the_option_the_temporal_network_has_no_weight(tmp_path):
    run(tmp_path, network="inter_individual_graph_temporal")
    assert {weight for *_, weight in temporal_edges(tmp_path)} == {None}


def test_the_unweighted_network_has_the_same_pairs(tmp_path):
    run(tmp_path, "--weight-by", "lines", network="inter_individual_graph_unweighted")
    assert [row[:2] for row in edge_list(tmp_path, "inter_individual_graph_unweighted")] == [
        ("alice@x.org", "carol@x.org"), ("bob@x.org", "dave@x.org")]


def test_a_numstat_log_without_the_option_gives_the_same_network_as_name_only(tmp_path):
    name_only = "\n".join(line.split("\t")[-1].split(" => ")[-1] for line in LOG.splitlines()) + "\n"
    (tmp_path / "numstat").mkdir()
    (tmp_path / "name-only").mkdir()
    run(tmp_path / "numstat")
    run(tmp_path / "name-only", log=name_only)
    assert edge_list(tmp_path / "numstat") == edge_list(tmp_path / "name-only")


def test_lines_on_a_log_without_numstat_stops(tmp_path):
    name_only = "\n".join(line.split("\t")[-1].split(" => ")[-1] for line in LOG.splitlines()) + "\n"
    result = run(tmp_path, "--weight-by", "lines", log=name_only, check=False)
    assert result.returncode != 0
    assert "the log has no --numstat lines" in result.stdout + result.stderr


def test_min_coedits_counts_coedits_not_lines(tmp_path):
    run(tmp_path, "--weight-by", "lines", "--min-coedits", "2")
    assert edge_list(tmp_path) == [("alice@x.org", "carol@x.org", 24, 3)]   # Bob-Dave: 3 lines, 1 co-edit


def test_lines_with_follow_renames(tmp_path):
    run(tmp_path, "--weight-by", "lines", "--follow-renames")

    # a.py and c.py are one file: Bob's pure rename (0 lines: weight 1) at 14:00 and Dave's
    # 3 lines at 15:00 link them to everyone who changed a.py before
    assert edge_list(tmp_path) == [("alice@x.org", "bob@x.org", 1, 1), ("alice@x.org", "carol@x.org", 24, 3),
                                   ("alice@x.org", "dave@x.org", 3, 1), ("bob@x.org", "carol@x.org", 1, 1),
                                   ("bob@x.org", "dave@x.org", 3, 1), ("carol@x.org", "dave@x.org", 3, 1)]
    renames = (tmp_path / "t.WeightedNetwork.renames.csv").read_text()
    assert ",a.py,c.py,100,yes" in renames


def test_co_authors_share_the_lines_of_the_commit(tmp_path):
    log = LOG.replace("==Dave;dave@x.org;Mon Jan 1 15:00:00 2024 +0000==\n",
                      "==Dave;dave@x.org;Mon Jan 1 15:00:00 2024 +0000==\nCo-authored-by: Eve <eve@x.org>\n\n")
    run(tmp_path, "--weight-by", "lines", "--co-authors", log=log)
    assert edge_list(tmp_path) == [("alice@x.org", "carol@x.org", 24, 3), ("bob@x.org", "dave@x.org", 3, 1),
                                   ("bob@x.org", "eve@x.org", 3, 1), ("dave@x.org", "eve@x.org", 3, 1)]


def test_output_is_byte_identical(tmp_path):
    run(tmp_path, "--weight-by", "lines", network="inter_individual_graph_temporal")
    first = [(tmp_path / f).read_bytes() for f in ("t.temporal.graphml.zip", "t.temporal.edges.csv")]
    run(tmp_path, "--weight-by", "lines", network="inter_individual_graph_temporal")
    assert [(tmp_path / f).read_bytes() for f in ("t.temporal.graphml.zip", "t.temporal.edges.csv")] == first


# --- a real repository ------------------------------------------------------------------------

@pytest.fixture(scope="module")
def repo_log(tmp_path_factory):
    git = shutil.which("git")
    assert git, "git is needed (it is needed to make the input logs anyway)"
    path = tmp_path_factory.mktemp("repo")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def commit(name, time, write):
        write()
        subprocess.run([git, "add", "-A"], cwd=path, check=True, env=env)
        date = f"2024-01-01T{time}:00+0000"
        subprocess.run([git, "commit", "-q", "-m", "work"], cwd=path, check=True, env={
            **env, "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": f"{name.lower()}@x.org", "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": f"{name.lower()}@x.org", "GIT_COMMITTER_DATE": date})

    subprocess.run([git, "init", "-q"], cwd=path, check=True, env=env)
    lines = [f"line {i}\n" for i in range(10)]
    commit("Alice", "10:00", lambda: (path / "a.py").write_text("".join(lines)))          # +10
    commit("Carol", "11:00", lambda: (path / "a.py").write_text("".join(lines[:7])))      # -3
    commit("Bob", "12:00", lambda: (path / "a.py").write_text("".join(lines[:7]) + "new\nnew\n"))  # +2
    return subprocess.run([git, "-c", "log.date=default", "log", "--pretty=format:==%an;%ae;%ad==",
                           "--numstat", "-M"], cwd=path, check=True, capture_output=True, text=True,
                          env=env).stdout + "\n"


def test_a_real_numstat_log(repo_log, tmp_path):
    assert "3\t0\ta.py" not in repo_log and "0\t3\ta.py" in repo_log
    run(tmp_path, "--weight-by", "lines", log=repo_log)
    # Carol (3 lines) after Alice; Bob (2 lines) after Alice and Carol
    assert edge_list(tmp_path) == [("alice@x.org", "bob@x.org", 2, 1), ("alice@x.org", "carol@x.org", 3, 1),
                                   ("bob@x.org", "carol@x.org", 2, 1)]


def test_a_real_numstat_summary_log_follows_renames_as_name_status(tmp_path_factory, tmp_path):
    git = shutil.which("git")
    path = tmp_path_factory.mktemp("renames")
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

    def g(*args, name=None, time=None):
        extra = {} if name is None else {
            "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": f"{name.lower()}@x.org", "GIT_AUTHOR_DATE": time,
            "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": f"{name.lower()}@x.org", "GIT_COMMITTER_DATE": time}
        return subprocess.run([git, *args], cwd=path, check=True, capture_output=True, text=True,
                              env={**env, **extra}).stdout

    # Alice adds a binary file and a.txt; Bob renames the binary unchanged and deletes a.txt;
    # Carol changes the renamed binary; Dave adds a.txt again
    g("init", "-q")
    (path / "img.bin").write_bytes(b"x\0y")
    (path / "a.txt").write_text("a\n")
    g("add", "-A")
    g("commit", "-qm", "1", name="Alice", time="2024-01-01T10:00:00+0000")
    g("mv", "img.bin", "pic.bin")
    g("rm", "-q", "a.txt")
    g("commit", "-qm", "2", name="Bob", time="2024-01-01T11:00:00+0000")
    (path / "pic.bin").write_bytes(b"z\0y")
    g("commit", "-qam", "3", name="Carol", time="2024-01-01T12:00:00+0000")
    (path / "a.txt").write_text("new\n")
    g("add", "-A")
    g("commit", "-qm", "4", name="Dave", time="2024-01-01T13:00:00+0000")

    def log(*options):
        return g("-c", "log.date=default", "log", "--pretty=format:==%an;%ae;%ad==", *options) + "\n"

    results = {}
    for name, options in {"name-status": ("--name-status", "-M"),
                          "summary": ("--numstat", "--summary", "-M"), "numstat": ("--numstat", "-M")}.items():
        (tmp_path / name).mkdir()
        run(tmp_path / name, "--follow-renames", log=log(*options))
        results[name] = edge_list(tmp_path / name)

    # the binary is one file (Alice, Bob, Carol); Bob's deletion of a.txt co-edits it with
    # Alice, and Dave's new a.txt is the same file (named by its path, as without the option)
    assert results["summary"] == results["name-status"] == [
        ("alice@x.org", "bob@x.org", 1, 1), ("alice@x.org", "carol@x.org", 1, 1), ("alice@x.org", "dave@x.org", 1, 1),
        ("bob@x.org", "carol@x.org", 1, 1), ("bob@x.org", "dave@x.org", 1, 1)]
    # without --summary the binary rename is not followed: Carol's pic.bin is not Alice's img.bin
    assert results["numstat"] == [("alice@x.org", "bob@x.org", 1, 1), ("alice@x.org", "dave@x.org", 1, 1),
                                  ("bob@x.org", "carol@x.org", 1, 1), ("bob@x.org", "dave@x.org", 1, 1)]
