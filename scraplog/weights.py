"""
The weight of a tie (--weight-by).

A co-edit is one developer pair at one commit time: the later developer's commit changes
files that the other changed before (the edge definition, see scraplog/networks/temporal.py).
Its weight is:

    commits       1 (the default): a pair's weight is its number of co-edits, however many
                  files they share in each
    file-commits  the number of files they share in that commit
    lines         the lines added + deleted in those shared files by the later commit (from
                  a --numstat log); a file change without countable lines (a binary file,
                  '-' in numstat, or a rename or mode change with 0 lines) counts as 1 line

The weight of a tie in the weighted network, and the weight column of the edge list, is
the sum of its co-edits' weights. With --co-authors, the author and co-authors of a commit
share its lines, so a tie between two of them weighs the commit's lines in their shared
(that is, all) files. --min-coedits and --max-coedits count co-edits, whatever the weight.

The input log for lines:

    git log --pretty=format:"==%an;%ae;%ad==" --numstat -M > <name>.IN
"""

from typing import Iterable, Optional

WEIGHT_BY = ("commits", "file-commits", "lines")


def file_weight_in_lines(lines: Optional[int]) -> int:
    """The weight of one file change in lines: lines added + deleted, at least 1 (None, for
    a binary file or a log without --numstat, counts as 1)."""
    return max(1, lines) if lines is not None else 1


def coedit_weight(weight_by: str, file_weights: Iterable[int]) -> int:
    """The weight of one co-edit, from the weights in lines of the files shared in it (one
    per distinct file)."""
    weights = list(file_weights)
    if weight_by == "commits":
        return 1
    if weight_by == "file-commits":
        return len(weights)
    if weight_by == "lines":
        return sum(weights)
    raise ValueError(f"Unknown weight: {weight_by!r} (one of {', '.join(WEIGHT_BY)})")
