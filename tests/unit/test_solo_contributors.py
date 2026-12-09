"""
solo_contributors.py used to crash after printing its summary: main() read
args.list_developers, but there was no --list-developers option, so
--list-files and --csv never ran.

Run with:
    pytest tests/unit/test_solo_contributors.py -v
"""

import csv
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
LOG = PROJECT_ROOT / "test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN"
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "", "COLUMNS": "200"}


def run_solo(tmp_path, *extra_args):
    log = tmp_path / "tf.IN"  # a copy: --csv writes next to the log file
    shutil.copy(LOG, log)
    result = subprocess.run(
        [sys.executable, "-m", "scraplog.analysis.solo_contributors", "--log", str(log), *extra_args],
        cwd=tmp_path, capture_output=True, text=True, env=ENV,
    )
    return result, log


def test_runs_without_options(tmp_path):
    result, _ = run_solo(tmp_path)

    assert result.returncode == 0, result.stderr
    assert "AttributeError" not in result.stderr


def test_all_listings_and_csv(tmp_path):
    result, log = run_solo(tmp_path, "--project", "TensorFlow", "--list-developers", "--list-files", "--csv")

    assert result.returncode == 0, result.stderr
    assert "Solo-only developers [" in result.stdout

    summary = tmp_path / "tf_solo_summary.csv"
    files = tmp_path / "tf_solo_files.csv"
    assert summary.exists() and files.exists()
    with open(summary, newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert rows and all(row["project"] == "TensorFlow" for row in rows)


# ── Periods and identity ──────────────────────────────────────────────────────
from datetime import datetime, timezone  # noqa: E402

import pytest  # noqa: E402

from scraplog.analysis.solo_contributors import (  # noqa: E402
    PRESETS, WHOLE_LOG, build_period_data, in_period, parse_log, parse_period, resolve_periods)

UTC = timezone.utc

# Hand-computed fixture. Cy's commit is 23:30 on 31 January at -0100, i.e. 1 February 00:30 UTC.
# One commit has a date that cannot be read. Ann commits under two names with one address.
FIXTURE = """\
==Ann;ann@a.org;Mon Jan 5 10:00:00 2026 +0000==
shared.py
ann.py

==Bob;bob@b.org;Tue Jan 20 10:00:00 2026 +0000==
shared.py

==Ann Smith;ANN@a.org;Mon Feb 2 10:00:00 2026 +0000==
ann2.py

==Cy;cy@c.org;Sat Jan 31 23:30:00 2026 -0100==
cy.py

==Bob;bob@b.org;not a date==
bob.py
"""


@pytest.fixture
def fixture_log(tmp_path):
    log = tmp_path / "fixture.IN"
    log.write_text(FIXTURE, encoding="utf-8")
    return log


def counts(commits, period):
    d = build_period_data(commits, period)
    return len(d["author_files"]), len(d["solo_only_devs"]), len(d["file_authors"]), len(d["co_edited"])


def test_parse_period_includes_the_whole_end_day():
    assert parse_period("pre=2019-09-01..2022-08-31") == (
        "pre", datetime(2019, 9, 1, tzinfo=UTC), datetime(2022, 8, 31, 23, 59, 59, tzinfo=UTC))


def test_parse_period_open_ends():
    assert parse_period("post=2023-02-01..") == ("post", datetime(2023, 2, 1, tzinfo=UTC), None)
    assert parse_period("early=..2020-01-31")[1] is None


@pytest.mark.parametrize("spec", ["pre", "pre=2019-09-01", "pre=2019/09/01..2020-01-01", "=2019-09-01..2020-01-01",
                                  "x=2026-02-30..2026-03-01", "x=2026-03-01..2026-02-01"])
def test_parse_period_rejects(spec):
    with pytest.raises(ValueError):
        parse_period(spec)


def test_default_is_the_whole_log():
    assert resolve_periods(None, None) == WHOLE_LOG == [("all", None, None)]


def test_preset_keeps_the_former_built_in_windows():
    assert resolve_periods(None, "pytorch-foundation") == PRESETS["pytorch-foundation"] == [
        parse_period("pre=2019-09-01..2022-08-31"),
        parse_period("washout=2022-09-01..2023-01-31"),
        parse_period("post=2023-02-01..2026-01-31"),
    ]


def test_period_and_preset_together_or_duplicate_names_are_refused():
    with pytest.raises(ValueError, match="not both"):
        resolve_periods(["a=2020-01-01.."], "pytorch-foundation")
    with pytest.raises(ValueError, match="unique"):
        resolve_periods(["a=2020-01-01..", "a=..2019-12-31"], None)


def test_unreadable_dates_count_only_for_the_whole_log():
    assert in_period(None, WHOLE_LOG[0])
    assert not in_period(None, parse_period("p=2020-01-01.."))


def test_whole_log_by_email(fixture_log):
    commits = parse_log(str(fixture_log))
    # ann, bob, cy; only cy is solo; 5 files, shared.py co-edited
    assert counts(commits, WHOLE_LOG[0]) == (3, 1, 5, 1)


def test_by_name_and_email_splits_one_address(fixture_log):
    commits = parse_log(str(fixture_log), by_email=False)
    # "Ann Smith <ann@a.org>" only touched ann2.py, so is solo too
    assert counts(commits, WHOLE_LOG[0]) == (4, 2, 5, 1)


def test_periods_use_utc_and_a_commit_counts_in_every_period_that_contains_it(fixture_log):
    commits = parse_log(str(fixture_log))
    jan = parse_period("jan=2026-01-01..2026-01-31")
    feb = parse_period("feb=2026-02-01..2026-02-28")
    overlap = parse_period("q=2026-01-20..2026-02-01")
    assert counts(commits, jan) == (2, 0, 2, 1)       # ann, bob share shared.py; Cy is already February in UTC
    assert counts(commits, feb) == (2, 2, 2, 0)       # ann (ann2.py), cy
    assert counts(commits, overlap) == (2, 2, 2, 0)   # bob (also in jan), cy (also in feb)
    assert counts(commits, parse_period("on=2026-02-01..")) == (2, 2, 2, 0)


def run_cli(tmp_path, log, *args):
    return subprocess.run([sys.executable, "-m", "scraplog.analysis.solo_contributors", "--log", str(log), *args],
                          cwd=tmp_path, capture_output=True, text=True, env=ENV)


def test_cli_periods_in_order_and_csv_bounds(tmp_path, fixture_log):
    result = run_cli(tmp_path, fixture_log, "--period", "q=2026-01-20..2026-02-01", "--period", "from-feb=2026-02-01..",
                     "--csv")
    assert result.returncode == 0, result.stderr
    assert result.stdout.index("[q ") < result.stdout.index("[from-feb")
    assert "2026-02-01 – end of log" in result.stdout
    with open(tmp_path / "fixture_solo_summary.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    assert [(r["period"], r["period_start"], r["period_end"], r["n_developers"], r["n_solo_only"]) for r in rows] == [
        ("q", "2026-01-20", "2026-02-01", "2", "2"), ("from-feb", "2026-02-01", "", "2", "2")]


def test_cli_default_reports_the_whole_log(tmp_path, fixture_log):
    result = run_cli(tmp_path, fixture_log)
    assert result.returncode == 0, result.stderr
    assert "[all     ]  start of log – end of log" in result.stdout


@pytest.mark.parametrize("args", [["--period", "bad"], ["--period", "a=2026-01-01..", "--preset", "pytorch-foundation"]])
def test_cli_bad_periods_exit_1(tmp_path, fixture_log, args):
    result = run_cli(tmp_path, fixture_log, *args)
    assert result.returncode == 1
    assert result.stderr.startswith("ERROR: ")


def test_preset_and_former_identity_reproduce_the_documented_tensorflow_numbers(tmp_path):
    # docs/tools/solo_contributors.md: in the post period 279 developers, 23 solo-only; 8466 files, 5151 solo-edited
    result, log = run_solo(tmp_path, "--preset", "pytorch-foundation", "--by-name-and-email", "--csv")
    assert result.returncode == 0, result.stderr
    with open(tmp_path / "tf_solo_summary.csv", newline="", encoding="utf-8") as fh:
        post = next(r for r in csv.DictReader(fh) if r["period"] == "post")
    assert (post["n_developers"], post["n_solo_only"], post["n_files"], post["n_solo_edited"]) == ("279", "23", "8466", "5151")
