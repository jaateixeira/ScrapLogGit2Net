"""
Following renamed files (--follow-renames).

The input log must be made with rename detection and file statuses:

    git log --pretty=format:"==%an;%ae;%ad==" --name-status -M > <name>.IN

which writes one line per file: 'M<TAB>path' (also A, D, T, ...), and for a rename
'R<similarity><TAB>old path<TAB>new path' (copies: 'C<similarity>...'). The
--name-only format keeps working; it has no rename information.

Without --follow-renames, a file line counts as a change to the path it has after
the commit (the new path of a rename or copy), as in a --name-only log, so a
--name-status log gives the same networks as a --name-only log of the same history.

With --follow-renames, a pure rename (R100: content unchanged) links the old and the
new path into one file, so developers who changed it before and after the move
co-edit it. Renames with any change to the content (R099 and below) and copies are
not followed: the new path is a new file. The file is known by its latest path. Renames
and deletions are taken from every commit, including commits left out by -fe or
--exclude-bots, so a chain of renames is not broken by who made it. A path that is
used again after the file at it was deleted or moved away is a new file.

The log is read oldest commit first: in git log's default order (newest first),
or in the order given if the first commit is older than the last (git log --reverse).
"""

import csv
import re
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

from scraplog.networks.timestamps import git_timestamp_to_unix

_STATUS_LINE = re.compile(r"^(?:([ADMTUXB])\t([^\t]+)|([RC])(\d{1,3})\t([^\t]+)\t([^\t]+))$")

# Similarity of a rename that changed nothing but the path
PURE_RENAME = 100


class FileLine(NamedTuple):
    status: str               # 'M', 'A', 'D', 'R', 'C', ... or '' for a --name-only line
    path: str                 # the path after the commit
    old_path: Optional[str]   # for R and C: the path before
    similarity: Optional[int]  # for R and C


def parse_file_line(line: str) -> FileLine:
    """A file line of the log: --name-status (with its status) or --name-only (just a path)."""
    line = line.rstrip("\n")
    match = _STATUS_LINE.match(line)
    if match is None:
        return FileLine("", line, None, None)
    if match.group(1):
        return FileLine(match.group(1), match.group(2), None, None)
    return FileLine(match.group(3), match.group(6), match.group(5), int(match.group(4)))


class Rename(NamedTuple):
    commit_index: int
    commit_time: str
    old_path: str
    new_path: str
    similarity: int

    @property
    def followed(self) -> bool:
        return self.similarity == PURE_RENAME


# A path event of one commit: ('R', old, new) for a followed rename, ('D', path, None) for
# a deletion or a path left by a rename that is not followed
PathEvent = Tuple[str, str, Optional[str]]


def path_events(file_lines: Iterable[FileLine]) -> List[PathEvent]:
    events = []
    for line in file_lines:
        if line.status == "R" and line.similarity == PURE_RENAME:
            events.append(("R", line.old_path, line.path))
        elif line.status == "R" or line.status == "D":
            # an unfollowed rename ends the old path's file, as a deletion does
            events.append(("D", line.old_path if line.status == "R" else line.path, None))
    return events


def follow_renames(entries: Sequence[tuple], entry_commit_indexes: Sequence[int],
                   events_by_commit: Mapping[int, List[PathEvent]], n_commits: int,
                   oldest_first: bool) -> List[tuple]:
    """The entries (developer, files, time) with each file named by the latest path of the
    file it belongs to, following pure renames. entry_commit_indexes gives each entry's
    commit; events_by_commit the renames and deletions of every commit (also those
    without an entry)."""
    files_by_commit: Dict[int, List[str]] = {i: files for i, (_, files, _) in zip(entry_commit_indexes, entries)}
    order = range(n_commits) if oldest_first else range(n_commits - 1, -1, -1)

    current: Dict[str, int] = {}   # path -> file id, as of the commit being read
    latest: List[str] = []         # file id -> latest path
    occurrences: Dict[int, List[int]] = {}   # commit index -> file id of each file of its entry

    def file_at(path: str) -> int:
        if path not in current:
            current[path] = len(latest)
            latest.append(path)
        return current[path]

    for commit in order:
        events = events_by_commit.get(commit, [])
        for kind, old, new in events:
            if kind == "R":
                file_id = current.pop(old, None)
                if file_id is None:     # the file was created before the log starts
                    file_id = len(latest)
                    latest.append(new)
                current[new] = file_id
                latest[file_id] = new
        if commit in files_by_commit:
            occurrences[commit] = [file_at(path) for path in files_by_commit[commit]]
        for kind, old, _ in events:
            if kind == "D":
                current.pop(old, None)

    result = []
    for commit, (developer, files, timestamp) in zip(entry_commit_indexes, entries):
        names = list(dict.fromkeys(latest[file_id] for file_id in occurrences[commit]))
        result.append((developer, names, timestamp))
    return result


def is_oldest_first(times: Sequence) -> bool:
    """True if the log is in chronological order (git log --reverse): its first commit is
    older than its last. git log's default order is newest first."""
    return len(times) > 1 and times[0] < times[-1]


RENAMES_COLUMNS = ("commit_time", "old_path", "new_path", "similarity", "followed")


def write_renames_csv(path: Union[str, Path], renames: Iterable[Rename],
                      metadata: Optional[Mapping[str, str]] = None) -> None:
    """Every rename in the log, in log order, and whether it was followed (R100 only);
    after '# name: value' lines for the metadata, as in the edge list."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        for name, value in (metadata or {}).items():
            f.write(f"# {name}: {value}\n")
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(RENAMES_COLUMNS)
        for r in renames:
            writer.writerow((r.commit_time, r.old_path, r.new_path, r.similarity, "yes" if r.followed else "no"))


def log_is_oldest_first(first_and_last_commit_time: Sequence[str]) -> bool:
    """True if the log's first commit is older than its last (git log --reverse)."""
    try:
        times = [git_timestamp_to_unix(t) for t in first_and_last_commit_time]
    except ValueError:
        return False
    return is_oldest_first(times)


def apply_rename_following(state) -> int:
    """--follow-renames: rename the files of state.parsed_change_log_entries to the latest
    path of the file they belong to. Returns the number of pure renames followed."""
    state.parsed_change_log_entries = follow_renames(
        state.parsed_change_log_entries, state.entry_commit_indexes, state.path_events_by_commit,
        state.statistics.n_blocks, log_is_oldest_first(state.first_and_last_commit_time))
    return sum(1 for r in state.renames if r.followed)
