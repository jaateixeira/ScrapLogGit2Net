"""
AI coding agents (scraplog/ai_agents.py): detection on every run (the ai_agent column of
<output>.identities.csv), --exclude-ai-agents and --ai-agent-nodes, on a small log with
hand-computed networks.

Run with:
    pytest tests/unit/test_ai_agents.py -v
"""

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.ai_agents import ai_agent_family

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "MPLBACKEND": "Agg", "PATH": os.environ.get("PATH", ""), "COLUMNS": "200"}

CLAUDE_BOT = "209825114+claude[bot]@users.noreply.github.com"
DEPENDABOT = "49699333+dependabot[bot]@users.noreply.github.com"


@pytest.mark.parametrize("name, email, family", [
    ("claude[bot]", CLAUDE_BOT, "claude"),
    ("Claude Opus 4.7", "noreply@anthropic.com", "claude"),
    ("Claude", "x@y.org", "claude"),
    ("Claude Code", "", "claude"),
    ("Copilot", "198982749+Copilot@users.noreply.github.com", "copilot"),
    ("copilot-swe-agent[bot]", "198982749+copilot-swe-agent[bot]@users.noreply.github.com", "copilot"),
    ("Cursor Agent", "cursoragent@cursor.com", "cursor"),
    ("Codex", "codex@openai.com", "codex"),
    ("chatgpt-codex-connector[bot]", "1+chatgpt-codex-connector[bot]@users.noreply.github.com", "codex"),
    ("devin-ai-integration[bot]", "158243242+devin-ai-integration[bot]@users.noreply.github.com", "devin"),
    ("google-labs-jules[bot]", "161369871+google-labs-jules[bot]@users.noreply.github.com", "jules"),
    ("gemini-code-assist[bot]", "1+gemini-code-assist[bot]@users.noreply.github.com", "gemini"),
    ("aider (anthropic/claude-sonnet-4)", "noreply@aider.chat", "aider"),
    ("openhands", "openhands@all-hands.dev", "openhands"),
    ("Amp", "amp@ampcode.com", "amp"),
    ("opencode", "noreply@opencode.ai", "opencode"),
    ("Windsurf", "windsurf@codeium.com", "windsurf"),
    ("Kiro", "kiro@amazon.com", "kiro"),
])
def test_agent_families(name, email, family):
    assert ai_agent_family(name, email) == family


@pytest.mark.parametrize("name, email", [
    ("Claudia Schmidt", "claudia@uni.de"), ("Claude Monet", "claude.monet@art.fr"),
    ("dependabot[bot]", DEPENDABOT), ("Devinder Singh", "devinder@x.org"), ("Ann", "ann@x.org"),
    ("Kirk", "kirk@x.org"), ("Amparo", "amparo@x.org"),
])
def test_not_agents(name, email):
    assert ai_agent_family(name, email) is None


# a.py: Alice, claude[bot], Bob (with Claude as co-author), dependabot; b.py: Carol (with
# Copilot as co-author), Dan.
LOG = f"""==Alice;alice@a.org;Mon Mar 2 10:00:00 2026 +0200==
a.py

==claude[bot];{CLAUDE_BOT};Tue Mar 3 10:00:00 2026 +0200==
a.py

==Bob;bob@b.org;Wed Mar 4 10:00:00 2026 +0200==
Co-authored-by: Claude Opus 4.7 <noreply@anthropic.com>
a.py

==dependabot[bot];{DEPENDABOT};Thu Mar 5 10:00:00 2026 +0200==
a.py

==Carol;carol@c.org;Fri Mar 6 10:00:00 2026 +0200==
Co-authored-by: Copilot <198982749+Copilot@users.noreply.github.com>
b.py

==Dan;dan@d.org;Sat Mar 7 10:00:00 2026 +0200==
b.py
"""


def clique(*people):
    return {tuple(sorted((a, b))) for i, a in enumerate(people) for b in people[i + 1:]}


def run(tmp_path, *options):
    (tmp_path / "in.IN").write_text(LOG)
    return subprocess.run([sys.executable, "-m", "scraplog.scraplog", "-r", "in.IN", "-o", "out.graphML",
                           "-t", "inter_individual_graph_weighted", *options],
                          cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=120)


def edges(tmp_path):
    with open(tmp_path / "out.edges.csv") as f:
        return {(r["source"], r["target"]) for r in csv.DictReader(line for line in f if not line.startswith("#"))}


def identities(tmp_path):
    with open(tmp_path / "out.identities.csv") as f:
        return {r["original_email"]: r for r in csv.DictReader(line for line in f if not line.startswith("#"))}


@pytest.mark.parametrize("options, expected", [
    ((), clique("alice@a.org", CLAUDE_BOT, "bob@b.org", DEPENDABOT) | clique("carol@c.org", "dan@d.org")),
    (("--exclude-bots",), clique("alice@a.org", "bob@b.org") | clique("carol@c.org", "dan@d.org")),
    (("--exclude-ai-agents",), clique("alice@a.org", "bob@b.org", DEPENDABOT) | clique("carol@c.org", "dan@d.org")),
    (("--exclude-ai-agents", "--co-authors"),
     clique("alice@a.org", "bob@b.org", DEPENDABOT) | clique("carol@c.org", "dan@d.org")),
    (("--ai-agent-nodes",), clique("alice@a.org", "claude@ai-agent", "bob@b.org", DEPENDABOT)
     | clique("carol@c.org", "dan@d.org")),
    # developers plus one node per agent: bots out, agent co-authors credited
    (("--ai-agent-nodes", "--exclude-bots", "--co-authors"),
     clique("alice@a.org", "claude@ai-agent", "bob@b.org") | clique("carol@c.org", "copilot@ai-agent", "dan@d.org")),
])
def test_networks(tmp_path, options, expected):
    result = run(tmp_path, *options)
    assert result.returncode == 0, result.stdout[-3000:]
    assert edges(tmp_path) == expected


def test_agents_are_reported(tmp_path):
    result = run(tmp_path, "--co-authors")
    assert result.returncode == 0, result.stdout[-3000:]
    rows = identities(tmp_path)
    assert {email: row["ai_agent"] for email, row in rows.items() if row["ai_agent"]} == {
        CLAUDE_BOT: "claude", "noreply@anthropic.com": "claude",
        "198982749+Copilot@users.noreply.github.com": "copilot"}
    assert rows[DEPENDABOT]["ai_agent"] == "" and rows[DEPENDABOT]["bot"] == "[bot]"
    assert "AI agents detected (2 agents, kept as they are" in result.stdout


def test_agent_nodes_in_the_identities_report(tmp_path):
    assert run(tmp_path, "--co-authors", "--ai-agent-nodes").returncode == 0
    rows = identities(tmp_path)
    assert (rows[CLAUDE_BOT]["name"], rows[CLAUDE_BOT]["email"]) == ("claude", "claude@ai-agent")
    assert rows["noreply@anthropic.com"]["email"] == "claude@ai-agent"


def test_the_two_options_cannot_be_combined(tmp_path):
    result = run(tmp_path, "--exclude-ai-agents", "--ai-agent-nodes")
    assert result.returncode == 1
    assert "cannot be used together" in result.stdout
