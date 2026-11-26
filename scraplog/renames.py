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
moved away by a followed rename and then used again is a new file. A file is named by its
latest path, so a path that was deleted (or left by a rename that is not followed) and used
again is the same file as before, as without --follow-renames.

A --numstat log (needed by --weight-by lines) also works; make it with --summary -M:

    git log --pretty=format:"==%an;%ae;%ad==" --numstat --summary -M > <name>.IN

--numstat writes 'added<TAB>deleted<TAB>path' ('-' for a binary file), and for a rename or
copy 'old => new' or 'dir/{old => new}/file', without a similarity. --summary adds, after
the file lines, ' rename old => new (100%)', ' copy ...', ' delete mode 100644 path' and
other lines: they give each rename and copy git's similarity and mark deletions, so such a
log follows renames exactly as a --name-status log does. Summary lines are never file names.
Without --summary, a rename of a text file with 0 lines added and 0 deleted (same content)
is taken as a pure rename (similarity 100) and followed; other renames, binary ones included,
are not (their similarity is left empty); copies are taken as renames; and deletions are
not known.

The log is read oldest commit first: in git log's default order (newest first),
or in the order given if the first commit is older than the last (git log --reverse).
"""

import csv
import re
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, NamedTuple, Optional, Sequence, Tuple, Union

from scraplog.networks.timestamps import git_timestamp_to_unix

_STATUS_LINE = re.compile(r"^(?:([ADMTUXB])\t([^\t]+)|([RC])(\d{1,3})\t([^\t]+)\t([^\t]+))$")
_NUMSTAT_LINE = re.compile(r"^(\d+|-)\t(\d+|-)\t([^\t]+)$")
_NUMSTAT_BRACES = re.compile(r"^(.*)\{(.*) => (.*)\}(.*)$")
# --summary lines (a --numstat log): renames and copies with their similarity, deletions,
# and lines of no use here (create mode, mode change, rewrite)
_SUMMARY_COPY_OR_RENAME = re.compile(r"^ (rename|copy) (.+) \((\d{1,3})%\)$")
_SUMMARY_DELETE = re.compile(r"^ delete mode \d{6} (.+)$")
_SUMMARY_OTHER = re.compile(r"^ (create mode \d{6} .+|mode change \d{6} => \d{6} .+|rewrite .+ \(\d{1,3}%\))$")

# Similarity of a rename that changed nothing but the path
PURE_RENAME = 100


class FileLine(NamedTuple):
    status: str               # 'M', 'A', 'D', 'R', 'C', ... or '' for a --name-only line
    path: str                 # the path after the commit
    old_path: Optional[str]   # for R and C: the path before
    similarity: Optional[int]  # for R and C (numstat renames: 100 or None)
    lines: Optional[int] = None  # --numstat: lines added + deleted; None for a binary file
    numstat: bool = False        # True for a --numstat line


def _numstat_paths(text: str) -> Tuple[Optional[str], str]:
    """(old path or None, new path) of a numstat path: 'a', 'a => b' or 'd/{a => b}/f'."""
    braces = _NUMSTAT_BRACES.match(text)
    if braces:
        prefix, old, new, suffix = braces.groups()
        # an empty side gives 'd//f' (or '/f' at the start): git paths have neither
        def join(middle: str) -> str:
            return (prefix + middle + suffix).replace("//", "/").lstrip("/")
        return join(old), join(new)
    if " => " in text:
        old, new = text.split(" => ", 1)
        return old, new
    return None, text


def parse_file_line(line: str) -> FileLine:
    """A file line of the log: --name-status (with its status), --numstat (with its lines)
    or --name-only (just a path)."""
    line = line.rstrip("\n")
    numstat = _NUMSTAT_LINE.match(line)
    if numstat:
        added, deleted, text = numstat.groups()
        lines = None if "-" in (added, deleted) else int(added) + int(deleted)
        old_path, path = _numstat_paths(text)
        if old_path is None:
            return FileLine("", path, None, None, lines, True)
        return FileLine("R", path, old_path, PURE_RENAME if lines == 0 else None, lines, True)
    match = _STATUS_LINE.match(line)
    if match is None:
        return FileLine("", line, None, None)
    if match.group(1):
        return FileLine(match.group(1), match.group(2), None, None)
    return FileLine(match.group(3), match.group(6), match.group(5), int(match.group(4)))


def split_summary_lines(lines: Sequence[str]) -> Tuple[List[str], List[str]]:
    """(the other lines, the --summary lines) of a commit block's file lines."""
    others, summary = [], []
    for line in lines:
        text = line.rstrip("\n")
        if (_SUMMARY_COPY_OR_RENAME.match(text) or _SUMMARY_DELETE.match(text)
                or _SUMMARY_OTHER.match(text)):
            summary.append(text)
        else:
            others.append(line)
    return others, summary


def apply_summary(file_lines: Sequence[FileLine], summary: Sequence[str]) -> List[FileLine]:
    """The numstat file lines of a commit with what its --summary lines tell: git's similarity
    for each rename, copies marked 'C', and deleted files marked 'D'."""
    similarity: Dict[Tuple[str, str], Tuple[str, int]] = {}
    deleted = set()
    for text in summary:
        match = _SUMMARY_COPY_OR_RENAME.match(text)
        if match:
            old_path, path = _numstat_paths(match.group(2))
            similarity[(old_path, path)] = ("C" if match.group(1) == "copy" else "R", int(match.group(3)))
            continue
        match = _SUMMARY_DELETE.match(text)
        if match:
            deleted.add(match.group(1))
    result = []
    for line in file_lines:
        if line.numstat and line.status == "R" and (line.old_path, line.path) in similarity:
            status, percent = similarity[(line.old_path, line.path)]
            line = line._replace(status=status, similarity=percent)
        elif line.numstat and line.status == "" and line.path in deleted:
            line = line._replace(status="D")
        result.append(line)
    return result


class Rename(NamedTuple):
    commit_index: int
    commit_time: str
    old_path: str
    new_path: str
    similarity: Optional[int]   # None for a numstat rename with changed lines or a binary file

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
    result = []
    for (developer, _, timestamp), paths in zip(entries, latest_paths(
            entries, entry_commit_indexes, events_by_commit, n_commits, oldest_first)):
        result.append((developer, list(dict.fromkeys(paths)), timestamp))
    return result


def latest_paths(entries: Sequence[tuple], entry_commit_indexes: Sequence[int],
                 events_by_commit: Mapping[int, List[PathEvent]], n_commits: int,
                 oldest_first: bool) -> List[List[str]]:
    """For each entry, the latest path of each of its files, in the order of its files
    (see follow_renames)."""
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

    return [[latest[file_id] for file_id in occurrences[commit]] for commit in entry_commit_indexes]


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
    entries = state.parsed_change_log_entries
    paths = latest_paths(entries, state.entry_commit_indexes, state.path_events_by_commit,
                         state.statistics.n_blocks, log_is_oldest_first(state.first_and_last_commit_time))
    state.parsed_change_log_entries = [(developer, list(dict.fromkeys(new)), timestamp)
                                       for (developer, _, timestamp), new in zip(entries, paths)]
    if state.entry_file_lines:
        # --weight-by lines: the lines of a file go with it to its latest path (summed if two
        # paths of one commit are one file)
        renamed_lines = []
        for (_, files, _), new, lines in zip(entries, paths, state.entry_file_lines):
            by_path: Dict[str, int] = {}
            for old_path, new_path in zip(files, new):
                by_path[new_path] = by_path.get(new_path, 0) + lines[old_path]
            renamed_lines.append(by_path)
        state.entry_file_lines = renamed_lines
    return sum(1 for r in state.renames if r.followed)
