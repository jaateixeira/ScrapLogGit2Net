"""-d is documented as interactive; scrap-repo-repositories-logs stops cleanly without remote branches."""
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "/usr/bin:/bin", "COLUMNS": "200"}


def test_debug_help_says_it_is_interactive():
    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrapLog.py"), "-h"],
                            capture_output=True, text=True, env=ENV, timeout=120)
    assert result.returncode == 0
    help_text = " ".join(result.stdout.split())
    assert "-d, --debug Interactive debug mode" in help_text
    assert "Do not use it in scripts" in help_text


def test_repo_logs_without_remote_branches_stops_with_a_message(tmp_path):
    repo = tmp_path / "repo"
    git = ["git", "-C", str(repo), "-c", "user.name=A", "-c", "user.email=a@a.org"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env=ENV)
    (repo / "f.py").write_text("x = 1\n")
    subprocess.run([*git, "add", "f.py"], check=True, env=ENV)
    subprocess.run([*git, "commit", "-q", "-m", "one"], check=True, env=ENV)

    result = subprocess.run([sys.executable, str(PROJECT_ROOT / "scrap_repo_repositories_logs.py"), str(repo)],
                            capture_output=True, text=True, env=ENV, timeout=120)

    output = " ".join((result.stdout + result.stderr).split())
    assert result.returncode == 1, output
    assert "no remote branches found" in output
    assert "IndexError" not in output and "Traceback" not in output
