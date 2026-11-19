"""
Co-authors from 'Co-authored-by:' trailers (--co-authors).

The input log must carry the trailers under each commit header (git 2.22 or later):

    git log --pretty=format:"==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)" --name-only > <name>.IN

(--name-status -M instead of --name-only also works, see scraplog/renames.py). Each
trailer is a line 'Co-authored-by: Name <e-mail>' between the header and the files;
the key is matched without regard to case, as git does.

Trailer lines are never taken as file names. Without --co-authors they are ignored,
so a log with trailers gives the same networks as one without.

With --co-authors, each co-author counts as having changed every file of the commit,
at the commit time, like the author: they are linked to the earlier and later editors
of those files, and to the author and the other co-authors of the commit. As between
commits, a pair gets one co-edit per commit time, however many files they share.
--mailmap, -fe and --exclude-bots apply to each person: if the author is left out, the
co-authors keep the commit. A person named twice in one commit (e.g. the author also listed as a
co-author, after --mailmap) counts once.
"""

import re
from typing import List, NamedTuple, Optional, Sequence, Tuple

_CO_AUTHOR_KEY = re.compile(r"^co-authored-by:", re.IGNORECASE)
_CO_AUTHOR = re.compile(r"^co-authored-by:\s*(.*?)\s*<([^<>]*)>\s*$", re.IGNORECASE)


class CoAuthor(NamedTuple):
    name: str
    email: str


def split_co_author_lines(lines: Sequence[str]) -> Tuple[List[CoAuthor], List[str], List[str]]:
    """(co-authors, the other lines (the files), malformed trailer lines) of a commit block
    without its header."""
    co_authors, others, malformed = [], [], []
    for line in lines:
        text = line.rstrip("\n")
        if not _CO_AUTHOR_KEY.match(text):
            others.append(line)
            continue
        match = _CO_AUTHOR.match(text)
        if match and "@" in match.group(2):
            co_authors.append(CoAuthor(match.group(1), match.group(2).strip()))
        else:
            malformed.append(text)
    return co_authors, others, malformed


def parse_co_author_line(line: str) -> Optional[CoAuthor]:
    """The co-author of one trailer line, or None if the line is not a valid trailer."""
    co_authors, _, _ = split_co_author_lines([line])
    return co_authors[0] if co_authors else None
