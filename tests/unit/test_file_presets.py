"""
Named file filters (scraplog/file_presets.py): --exclude-agent-files, --exclude-hub-files and
--code-only. Each is checked on single paths and on a small log with a hand-computed network.

Run with:
    pytest tests/unit/test_file_presets.py -v
"""

import csv
import os
import subprocess
import sys
from pathlib import Path

import pytest

from scraplog.file_presets import CODE_EXTENSIONS, is_agent_file, is_hub_file

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "MPLBACKEND": "Agg", "PATH": os.environ.get("PATH", "")}


@pytest.mark.parametrize("path", [
    "SKILL.md", "docs/skills/review/SKILL.md", "skills/x.py", "CLAUDE.md", "sub/claude.md", "AGENTS.md",
    "GEMINI.md", ".github/copilot-instructions.md", ".cursorrules", ".claude/settings.json",
    ".cursor/rules/a.mdc", "pkg/.agents/x", ".codex/config.toml", ".gemini/a", ".windsurf/a", ".opencode/a",
])
def test_agent_files(path):
    assert is_agent_file(path)


@pytest.mark.parametrize("path", ["skill.py", "myskills/a.py", "src/agents.py", "claude.md.bak", "README.md"])
def test_not_agent_files(path):
    assert not is_agent_file(path)


@pytest.mark.parametrize("path", [
    "README.md", "docs/readme.rst", "CHANGELOG", "CHANGES.txt", "HISTORY.md", "CONTRIBUTING.md", "LICENSE",
    "AUTHORS", "Cargo.lock", "poetry.lock", "web/package-lock.json", "pyproject.toml", "setup.py",
    "setup.cfg", "requirements-dev.txt", ".gitignore", ".pre-commit-config.yaml", "Makefile",
    "docker/Dockerfile", ".github/workflows/ci.yml",
])
def test_hub_files(path):
    assert is_hub_file(path)


@pytest.mark.parametrize("path", ["src/readme_parser.py", "package.json", "src/main.py", "docs/guide.md",
                                  "requirements/base.in"])
def test_not_hub_files(path):
    assert not is_hub_file(path)


def test_code_extensions():
    assert {".py", ".ts", ".go", ".rs", ".java", ".c", ".sh", ".sql"} <= CODE_EXTENSIONS
    assert not {".md", ".json", ".yml", ".yaml", ".toml", ".html", ".css", ".txt", ""} & CODE_EXTENSIONS
    assert all(ext == ext.lower() and ext.startswith(".") for ext in CODE_EXTENSIONS)


# Alice and Bob share only CLAUDE.md, Bob and Carol only README.md, Carol and Dan only a.py,
# Dan and Erin only notes.md (neither code, agent nor hub file).
LOG = """==Alice A;alice@a.org;Mon Mar 2 10:00:00 2026 +0200==
CLAUDE.md

==Bob B;bob@b.org;Tue Mar 3 10:00:00 2026 +0200==
CLAUDE.md
README.md

==Carol C;carol@c.org;Wed Mar 4 10:00:00 2026 +0200==
README.md
src/a.py

==Dan D;dan@d.org;Thu Mar 5 10:00:00 2026 +0200==
src/A.PY
src/a.py
notes.md

==Erin E;erin@e.org;Fri Mar 6 10:00:00 2026 +0200==
notes.md
"""

ALL = [("alice@a.org", "bob@b.org"), ("bob@b.org", "carol@c.org"), ("carol@c.org", "dan@d.org"),
       ("dan@d.org", "erin@e.org")]


def edges(tmp_path, *options):
    (tmp_path / "in.IN").write_text(LOG)
    result = subprocess.run([sys.executable, "-m", "scraplog.scraplog", "-r", "in.IN", "-o", "out.graphML", *options],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=120)
    assert result.returncode == 0, result.stdout[-2000:]
    with open(tmp_path / "out.edges.csv") as f:
        return sorted((r["source"], r["target"]) for r in csv.DictReader(line for line in f if not line.startswith("#")))


@pytest.mark.parametrize("options, expected", [
    ((), ALL),
    (("--exclude-agent-files",), ALL[1:]),
    (("--exclude-hub-files",), [ALL[0], ALL[2], ALL[3]]),
    (("--exclude-agent-files", "--exclude-hub-files"), ALL[2:]),
    (("--code-only",), [ALL[2]]),
    (("--code-only", "-ie", ".md"), ALL),          # -ie and --code-only are combined
])
def test_presets_on_a_log(tmp_path, options, expected):
    assert edges(tmp_path, *options) == expected
