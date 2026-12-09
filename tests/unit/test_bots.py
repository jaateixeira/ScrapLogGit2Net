"""
Bot detection (scraplog/bots.py), the bot column of <output>.identities.csv and
--exclude-bots / --bots FILE.

Run with:
    pytest tests/unit/test_bots.py -v
"""

import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.bots import builtin_reason, load_bot_rules
from scraplog.mailmap import load_mailmap

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "", "COLUMNS": "200"}

BOT_EMAIL = "49699333+dependabot[bot]@users.noreply.github.com"


@pytest.mark.parametrize("name, email, reason", [
    ("dependabot[bot]", BOT_EMAIL, "[bot]"),
    ("github-actions", "41898282+github-actions[bot]@users.noreply.github.com", "[bot]"),
    ("A. Unique TensorFlower", "gardener@tensorflow.org", "account: gardener@tensorflow.org"),
    ("TensorFlower Gardener", "GARDENER@tensorflow.org", "account: gardener@tensorflow.org"),
    ("GitHub", "noreply@github.com", "account: noreply@github.com"),
    ("Renovate", "renovate@whitesourcesoftware.com", "name: renovate"),
    ("Someone", "12345+dependabot@users.noreply.github.com", "name: dependabot"),
    ("Renovate Bot", "bot@renovateapp.com", "ends in bot"),
    ("Kubernetes Prow Robot", "k8s-ci-robot@k8s.io", "ends in bot"),
    ("TF", "tensorflow-bot@x.org", "ends in bot"),
])
def test_builtin_rules_find_bots(name, email, reason):
    assert builtin_reason(name, email) == reason


@pytest.mark.parametrize("name, email", [
    ("Ann Talbot", "talbot@x.org"),                                   # ends in 'bot', no separator
    ("Botond Kiss", "botond@x.org"),
    ("Robotics Lab", "robotics@x.org"),
    ("Surya", "116063290+SuryanarayanaY@users.noreply.github.com"),  # a person's noreply address
    ("Bob", "bob@b.org"),
])
def test_builtin_rules_leave_people_alone(name, email):
    assert builtin_reason(name, email) is None


def test_bots_file_entries(tmp_path):
    (tmp_path / "bots").write_text("# our CI\nCI@example.org\nre:^build agent\n")
    rules = load_bot_rules(tmp_path / "bots")
    assert len(rules) == 2
    assert rules.reason("Anyone", "ci@EXAMPLE.org") == "file line 2"
    assert rules.reason("Build Agent 7", "agent7@example.org") == "file line 3"
    assert rules.reason("dependabot[bot]", BOT_EMAIL) == "[bot]"   # built-in rules still apply
    assert rules.reason("Bob", "bob@b.org") is None


@pytest.mark.parametrize("content, message", [
    ("ok@x.org\nnot an e-mail\n", "line 2"),
    ("re:(unclosed\n", "line 1: invalid regular expression"),
])
def test_invalid_bots_file(tmp_path, content, message):
    (tmp_path / "bots").write_text(content)
    with pytest.raises(ValueError, match=message):
        load_bot_rules(tmp_path / "bots")


def test_the_mapped_identity_is_checked_too(tmp_path):
    (tmp_path / "mailmap").write_text("Release Bot <release-bot@x.org> <deploy@x.org>\n")
    mailmap = load_mailmap(tmp_path / "mailmap")
    rules = load_bot_rules(None)
    name, email = mailmap.map("Deploy", "deploy@x.org")
    assert rules.identity_reason("Deploy", "deploy@x.org", name, email) == "ends in bot"
    assert rules.identity_reason("Deploy", "deploy@x.org", "Deploy", "deploy@x.org") is None


# --- scrapLog ---------------------------------------------------------------------------------

# Alice (10:00), dependabot (11:00) and Bob (12:00) change f.py, in this order.
LOG = f"""==Alice;alice@a.org;Mon Jan 1 10:00:00 2024 +0000==
f.py

==dependabot[bot];{BOT_EMAIL};Mon Jan 1 11:00:00 2024 +0000==
f.py

==Bob;bob@b.org;Mon Jan 1 12:00:00 2024 +0000==
f.py
"""


def run(tmp_path, *args, network="inter_individual_graph_weighted", suffix="WeightedNetwork", log=LOG):
    (tmp_path / "t.IN").write_text(log)
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-r", "t.IN", "-t", network, *args],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)
    return result, tmp_path / f"t.{suffix}"


def data_lines(path):
    return [line for line in path.read_text().splitlines() if not line.startswith("#")]


def pairs(base):
    return [row.split(",")[:3] for row in data_lines(Path(f"{base}.edges.csv"))[1:]]


def test_by_default_bots_are_kept_and_reported(tmp_path):
    result, base = run(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert pairs(base) == [[BOT_EMAIL, "alice@a.org", "1"], [BOT_EMAIL, "bob@b.org", "1"],
                           ["alice@a.org", "bob@b.org", "1"]]
    assert data_lines(Path(f"{base}.identities.csv")) == [
        "original_name,original_email,name,email,commits,co_authored,possible_duplicate,bot,ai_agent",
        f"dependabot[bot],{BOT_EMAIL},dependabot[bot],{BOT_EMAIL},1,0,,[bot],",
        "Alice,alice@a.org,Alice,alice@a.org,1,0,,,", "Bob,bob@b.org,Bob,bob@b.org,1,0,,,"]
    assert "Bots detected (1, kept; use --exclude-bots" in result.stdout


@pytest.mark.parametrize("network, suffix", [("inter_individual_graph_weighted", "WeightedNetwork"),
                                             ("inter_individual_graph_temporal", "temporal")])
def test_exclude_bots_drops_their_commits(tmp_path, network, suffix):
    result, base = run(tmp_path, "--exclude-bots", network=network, suffix=suffix)

    assert result.returncode == 0, result.stdout + result.stderr
    # Bob follows Alice once the bot's commit is gone
    assert pairs(base) == [["alice@a.org", "bob@b.org", "1"]]
    # still listed, so reviewers can check what was left out
    assert f"{BOT_EMAIL},1,0,,[bot]" in data_lines(Path(f"{base}.identities.csv"))[1]
    assert "Commits excluded as bots (--exclude-bots): 1" in result.stdout
    graphml = Path(f"{base}.graphML" if suffix != "temporal" else f"{base}.edges.csv").read_text()
    assert '"exclude_bots": true' in graphml.replace("&quot;", '"')


def test_bots_file_with_exclude_bots(tmp_path):
    (tmp_path / "bots").write_text("# accounts we treat as bots\nre:^bob \n")
    # Carol changes f.py at 13:00, after Bob
    log = LOG + "\n==Carol;carol@c.org;Mon Jan 1 13:00:00 2024 +0000==\nf.py\n"

    result, base = run(tmp_path, "--exclude-bots", "--bots", "bots", log=log)

    assert result.returncode == 0, result.stdout + result.stderr
    assert pairs(base) == [["alice@a.org", "carol@c.org", "1"]]   # Bob and dependabot are left out
    assert "Bob,bob@b.org,Bob,bob@b.org,1,0,,file line 2," in data_lines(Path(f"{base}.identities.csv"))
    assert '"bots": {"path": "bots"' in Path(f"{base}.graphML").read_text().replace("&quot;", '"')


def test_invalid_bots_file_stops(tmp_path):
    (tmp_path / "bots").write_text("not an e-mail\n")

    result, base = run(tmp_path, "--bots", "bots")

    assert result.returncode == 1
    assert "Cannot read --bots" in result.stdout + result.stderr
    assert not Path(f"{base}.graphML").exists()


def test_bot_table_shows_the_full_address_and_reason(tmp_path):
    # Rich reads "[bot]" as markup unless it is escaped; the table must show it as written.
    result, _ = run(tmp_path)

    assert result.returncode == 0, result.stdout + result.stderr
    assert BOT_EMAIL in result.stdout
    bot_rows = [line for line in result.stdout.splitlines() if BOT_EMAIL in line and "│" in line]
    assert bot_rows and "[bot]" in bot_rows[0].split(BOT_EMAIL, 1)[1]
