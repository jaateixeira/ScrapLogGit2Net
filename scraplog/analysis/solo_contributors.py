#!/usr/bin/env python3
"""
solo_contributors.py
────────────────────
For a ScrapLogGit2Net raw git log, counts per period how many developers
touched ONLY files that no one else touched in that period (i.e. they would
be invisible in a co-editing network).

Also lists every solo-edited file with its sole developer, and can export
results to CSV.

Periods: the whole log by default; or --period NAME=START..END (repeatable,
dates YYYY-MM-DD in UTC, both days included, either end may be left open);
or --preset NAME. A commit counts in every period that contains its date.

Developers are identified by lower-case e-mail, like the nodes of scrapLog's
networks (--by-name-and-email for 'Name <email>').

Input log format:
    ==Name;email;timestamp==
    path/to/file1
    path/to/file2
    ==Name2;email2;timestamp==
    ...

Usage:
    # summary counts for the whole log
    solo-contributors --log pytorch.log --project PyTorch

    # three periods, with the full Developer – File listing
    solo-contributors --log pytorch.log --project PyTorch --list-files \
        --period pre=2019-09-01..2022-08-31 --period washout=2022-09-01..2023-01-31 \
        --period post=2023-02-01..2026-01-31

    # the same three periods as a preset, and CSVs alongside the log file
    solo-contributors --log pytorch.log --preset pytorch-foundation --csv
"""

import argparse

from scraplog import version_text
import csv
import re
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

# ── Periods ───────────────────────────────────────────────────────────────────
# A period is (name, start, end): start and end are inclusive UTC datetimes, or
# None for an open end. A period with both ends open is the whole log.
Period = tuple[str, datetime | None, datetime | None]

UTC = timezone.utc
WHOLE_LOG: list[Period] = [("all", None, None)]

PRESETS: dict[str, list[Period]] = {
    # PyTorch moving to the PyTorch Foundation (Linux Foundation) in September 2022
    "pytorch-foundation": [
        ("pre",     datetime(2019,  9,  1, tzinfo=UTC), datetime(2022,  8, 31, 23, 59, 59, tzinfo=UTC)),
        ("washout", datetime(2022,  9,  1, tzinfo=UTC), datetime(2023,  1, 31, 23, 59, 59, tzinfo=UTC)),
        ("post",    datetime(2023,  2,  1, tzinfo=UTC), datetime(2026,  1, 31, 23, 59, 59, tzinfo=UTC)),
    ],
}

PERIOD_RE = re.compile(r'^([A-Za-z0-9_.-]+)=(\d{4}-\d{2}-\d{2})?\.\.(\d{4}-\d{2}-\d{2})?$')


def parse_period(spec: str) -> Period:
    """
    Parse NAME=START..END (dates YYYY-MM-DD, UTC, both days included).
    START or END may be left out for an open end: post=2023-02-01.. or pre=..2022-08-31.
    Raises ValueError with a message for the user.
    """
    m = PERIOD_RE.match(spec.strip())
    if not m:
        raise ValueError(f"--period {spec!r}: expected NAME=START..END with dates as YYYY-MM-DD, "
                         "e.g. pre=2019-09-01..2022-08-31 (START or END may be left out)")
    name, start_s, end_s = m.groups()
    try:
        start = datetime.strptime(start_s, "%Y-%m-%d").replace(tzinfo=UTC) if start_s else None
        end = (datetime.strptime(end_s, "%Y-%m-%d").replace(tzinfo=UTC)
               + timedelta(days=1) - timedelta(seconds=1)) if end_s else None
    except ValueError as e:
        raise ValueError(f"--period {spec!r}: {e}") from None
    if start and end and start > end:
        raise ValueError(f"--period {spec!r}: START is after END")
    return name, start, end


def resolve_periods(period_specs: list[str] | None, preset: str | None) -> list[Period]:
    """The periods to analyse, in the order given; the whole log when none are given."""
    if period_specs and preset:
        raise ValueError("use either --period or --preset, not both")
    if preset:
        return list(PRESETS[preset])
    if not period_specs:
        return list(WHOLE_LOG)
    periods = [parse_period(spec) for spec in period_specs]
    names = [name for name, _, _ in periods]
    duplicates = sorted({n for n in names if names.count(n) > 1})
    if duplicates:
        raise ValueError(f"--period names must be unique: {', '.join(duplicates)} given more than once")
    return periods


def in_period(dt: datetime | None, period: Period) -> bool:
    """Whether a commit time falls in a period. Unreadable times count only for the whole log."""
    _, start, end = period
    if start is None and end is None:
        return True
    if dt is None:
        return False
    return (start is None or start <= dt) and (end is None or dt <= end)


def describe(period: Period) -> str:
    _, start, end = period
    return f"{start.date() if start else 'start of log'} – {end.date() if end else 'end of log'}"


COMMIT_RE = re.compile(r'^==(.+?);(.+?);(.+?)==\s*$')


# ── Parsing ───────────────────────────────────────────────────────────────────

def parse_timestamp(ts_str: str) -> datetime | None:
    try:
        return parsedate_to_datetime(ts_str.strip())
    except Exception:
        pass
    for fmt in ("%a %b %d %H:%M:%S %Y %z", "%Y-%m-%d %H:%M:%S %z"):
        try:
            return datetime.strptime(ts_str.strip(), fmt)
        except ValueError:
            pass
    return None


def parse_log(path: str, by_email: bool = True) -> list:
    """
    Returns list of (author_id, time, files) tuples; time is None if it cannot be read.
    author_id is the lower-case email (as in scrapLog's networks) if by_email,
    else 'Name <email>'.
    """
    commits = []
    current_author = None
    current_time = None
    current_files = []

    with open(path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.rstrip("\n")
            m = COMMIT_RE.match(line)
            if m:
                if current_author and current_files:
                    commits.append((current_author, current_time, current_files))
                name, email, ts_str = m.group(1), m.group(2), m.group(3)
                current_time = parse_timestamp(ts_str)
                current_author = (email.lower() if by_email
                                  else f"{name} <{email.lower()}>")
                current_files = []
            elif line.strip() and current_author is not None:
                current_files.append(line.strip())

        if current_author and current_files:
            commits.append((current_author, current_time, current_files))

    return commits


# ── Analysis ──────────────────────────────────────────────────────────────────

def build_period_data(commits: list, period: Period) -> dict:
    """
    Returns a dict with all derived data for one period:
      file_authors   : file  → set of authors
      author_files   : author → set of files
      co_edited      : set of files touched by >1 author
      solo_files     : set of files touched by exactly 1 author
      solo_only_devs : set of authors whose files are ALL solo-edited
      solo_file_dev  : list of (author, file) sorted by author then file
    """
    period_commits = [(a, fs) for a, t, fs in commits if in_period(t, period)]

    file_authors: dict[str, set] = defaultdict(set)
    author_files: dict[str, set] = defaultdict(set)

    for author, files in period_commits:
        for f in files:
            file_authors[f].add(author)
            author_files[author].add(f)

    co_edited   = {f for f, devs in file_authors.items() if len(devs) > 1}
    solo_files  = {f for f, devs in file_authors.items() if len(devs) == 1}

    solo_only_devs = {a for a, files in author_files.items()
                      if files.isdisjoint(co_edited)}

    # (author, file) pairs where file is solo-edited
    solo_file_dev = sorted(
        ((next(iter(file_authors[f])), f) for f in solo_files),
        key=lambda x: (x[0].lower(), x[1])
    )

    return {
        "file_authors":   file_authors,
        "author_files":   author_files,
        "co_edited":      co_edited,
        "solo_files":     solo_files,
        "solo_only_devs": solo_only_devs,
        "solo_file_dev":  solo_file_dev,
    }


def print_summary(project: str, results: dict, periods: list[Period]) -> None:
    print(f"\n{'='*62}")
    print(f"  Project: {project}")
    print(f"{'='*62}")

    for period, start, end in periods:
        d = results[period]
        if d is None:
            print(f"\n  [{period:8s}]  no commits in window")
            continue

        n_total  = len(d["author_files"])
        n_solo   = len(d["solo_only_devs"])
        n_collab = n_total - n_solo
        pct_solo = 100 * n_solo  / n_total if n_total else 0
        pct_co   = 100 * n_collab / n_total if n_total else 0

        n_files_total = len(d["file_authors"])
        n_files_co    = len(d["co_edited"])
        n_files_solo  = len(d["solo_files"])
        pct_fc = 100 * n_files_co   / n_files_total if n_files_total else 0
        pct_fs = 100 * n_files_solo / n_files_total if n_files_total else 0

        print(f"\n  [{period:8s}]  {describe((period, start, end))}")
        print(f"  {'─'*52}")
        print(f"  Developers total           : {n_total:>6}")
        print(f"  ├─ collaborative (visible) : {n_collab:>6}  ({pct_co:5.1f}%)")
        print(f"  └─ solo-only  (invisible)  : {n_solo:>6}  ({pct_solo:5.1f}%)")
        print(f"  Files total                : {n_files_total:>6}")
        print(f"  ├─ co-edited               : {n_files_co:>6}  ({pct_fc:5.1f}%)")
        print(f"  └─ solo-edited             : {n_files_solo:>6}  ({pct_fs:5.1f}%)")
    print()


def print_developer_listing(results: dict, periods: list[Period]) -> None:
    for period, start, end in periods:
        d = results[period]
        if d is None or not d["solo_only_devs"]:
            continue
        devs = sorted(d["solo_only_devs"], key=str.lower)
        print(f"\n  Solo-only developers [{period}]  "
              f"{describe((period, start, end))}  ({len(devs)} developers)")
        print(f"  {chr(8212)*52}")
        for dev in devs:
            print(f"  {dev}")
    print()


def print_file_listing(results: dict, periods: list[Period]) -> None:
    for period, start, end in periods:
        d = results[period]
        if d is None or not d["solo_file_dev"]:
            continue

        print(f"\n  Solo-edited files [{period}]  "
              f"{describe((period, start, end))}")
        print(f"  {'─'*70}")
        print(f"  {'Developer':<45}  File")
        print(f"  {'─'*70}")

        current_dev = None
        for dev, filepath in d["solo_file_dev"]:
            if dev != current_dev:
                # blank line between developers for readability
                if current_dev is not None:
                    print()
                current_dev = dev
            # truncate long developer names
            dev_display = dev if len(dev) <= 44 else dev[:41] + "..."
            print(f"  {dev_display:<45}  {filepath}")
    print()


# ── CSV export ────────────────────────────────────────────────────────────────

def write_csv(log_path: str, project: str, results: dict, periods: list[Period]) -> None:
    base = Path(log_path).stem
    summary_path = Path(log_path).parent / f"{base}_solo_summary.csv"
    detail_path  = Path(log_path).parent / f"{base}_solo_files.csv"

    # summary CSV
    with open(summary_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["project", "period", "period_start", "period_end",
                    "n_developers", "n_collaborative", "n_solo_only",
                    "pct_solo_only", "n_files", "n_co_edited", "n_solo_edited",
                    "pct_solo_files"])
        for period, start, end in periods:
            d = results[period]
            bounds = [start.date() if start else "", end.date() if end else ""]
            if d is None:
                w.writerow([project, period, *bounds] + [""] * 8)
                continue
            n_total  = len(d["author_files"])
            n_solo   = len(d["solo_only_devs"])
            n_collab = n_total - n_solo
            n_ft     = len(d["file_authors"])
            n_fc     = len(d["co_edited"])
            n_fs     = len(d["solo_files"])
            w.writerow([
                project, period, *bounds,
                n_total, n_collab, n_solo,
                round(100 * n_solo / n_total, 2) if n_total else 0,
                n_ft, n_fc, n_fs,
                round(100 * n_fs / n_ft, 2) if n_ft else 0,
            ])
    print(f"  Summary CSV  → {summary_path}")

    # detail CSV: developer – file for all solo-edited files
    with open(detail_path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["project", "period", "developer", "file"])
        for period, start, end in periods:
            d = results[period]
            if d is None:
                continue
            for dev, filepath in d["solo_file_dev"]:
                w.writerow([project, period, dev, filepath])
    print(f"  Detail CSV   → {detail_path}")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--log",        required=True,
                        help="Path to ScrapLogGit2Net raw log file")
    parser.add_argument("--project",    default="",
                        help="Project label (e.g. PyTorch)")
    parser.add_argument("--period",     action="append", metavar="NAME=START..END",
                        help="A period to analyse, e.g. pre=2019-09-01..2022-08-31 (UTC days, both included; "
                             "START or END may be left out). Repeat for several periods; a commit counts in "
                             "every period that contains it. Default: the whole log, as period 'all'")
    parser.add_argument("--preset",     choices=sorted(PRESETS),
                        help="Named set of periods: pytorch-foundation = pre 2019-09-01..2022-08-31, "
                             "washout 2022-09-01..2023-01-31, post 2023-02-01..2026-01-31")
    identity = parser.add_mutually_exclusive_group()
    identity.add_argument("--by-email",  action="store_true",
                          help="Identify developers by lower-case e-mail, like scrapLog's network nodes (default)")
    identity.add_argument("--by-name-and-email", action="store_true",
                          help="Identify developers as 'Name <email>' (the default up to v1.3-Dão)")
    parser.add_argument("--list-developers", action="store_true",
                        help="Print the solo-only developers of each period")
    parser.add_argument("--list-files", action="store_true",
                        help="Print full Developer – File listing")
    parser.add_argument("--csv",        action="store_true",
                        help="Write summary and detail CSVs alongside the log")
    parser.add_argument('--version', action='version', version=version_text(parser.prog))

    args = parser.parse_args()

    try:
        periods = resolve_periods(args.period, args.preset)
    except ValueError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(1)

    commits = parse_log(args.log, by_email=not args.by_name_and_email)
    if not commits:
        print(f"ERROR: no commits parsed from {args.log}", file=sys.stderr)
        sys.exit(1)

    project = args.project or Path(args.log).stem

    results = {}
    for period in periods:
        has_data = any(in_period(t, period) for _, t, _ in commits)
        results[period[0]] = build_period_data(commits, period) if has_data else None

    print_summary(project, results, periods)

    if args.list_developers:
        print_developer_listing(results, periods)

    if args.list_files:
        print_file_listing(results, periods)

    if args.csv:
        write_csv(args.log, project, results, periods)


if __name__ == "__main__":
    main()
