"""
The identities report: <output>.identities.csv, written on every scrapLog run.

One row per identity found in the commit headers (after -fe; bots are listed even
with --exclude-bots), sorted by e-mail:

    original_name, original_email   as written in the log
    name, email                     after --mailmap (the same without a mapping);
                                    email is the developer's node
    commits                         number of commits with this original identity as author
    co_authored                     number of commits with it in a Co-authored-by trailer
                                    (counted with --co-authors only, else 0)
    possible_duplicate              why this person may be the same as another, for the
                                    researcher to check and add to the mailmap:
                                    'same_name' (the same name, ignoring case and spaces,
                                    is used with another e-mail), 'email_case' (another
                                    e-mail differs only in case), both joined by '+', or empty
    bot                             why the identity is a bot (scraplog/bots.py), or empty
    ai_agent                        the AI agent family of the identity (scraplog/ai_agents.py:
                                    claude, copilot, ...), or empty. With --ai-agent-nodes,
                                    name and email are the family's node (claude@ai-agent)

Nothing is merged automatically; the column only suggests.
"""

import csv
from collections import defaultdict
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple, Union

# (original name, original e-mail, name, e-mail) -> number of commits
Identity = Tuple[str, str, str, str]

COLUMNS = ("original_name", "original_email", "name", "email", "commits", "co_authored", "possible_duplicate", "bot",
           "ai_agent")

# (original name, original e-mail, name, e-mail) -> why it is a bot, or None
BotReason = Callable[[str, str, str, str], Optional[str]]


def _name_key(name: str) -> str:
    return " ".join(name.split()).casefold()


def possible_duplicates(identities: Iterable[Identity]) -> Dict[str, str]:
    """For each (mapped) e-mail that may belong to the same person as another e-mail, the reason."""
    identities = list(identities)
    emails_by_name = defaultdict(set)
    emails_by_casefold = defaultdict(set)
    for _, _, name, email in identities:
        if name.strip():
            emails_by_name[_name_key(name)].add(email)
        emails_by_casefold[email.casefold()].add(email)

    reasons = defaultdict(list)
    for emails in emails_by_name.values():
        if len(emails) > 1:
            for email in emails:
                reasons[email].append("same_name")
    for emails in emails_by_casefold.values():
        if len(emails) > 1:
            for email in emails:
                reasons[email].append("email_case")
    return {email: "+".join(dict.fromkeys(why)) for email, why in reasons.items()}


def identity_rows(identity_commits: Mapping[Identity, int], bot_reason: Optional[BotReason] = None,
                  co_author_commits: Optional[Mapping[Identity, int]] = None) -> List[tuple]:
    from scraplog.ai_agents import identity_family
    co_author_commits = co_author_commits or {}
    identities = list(dict.fromkeys([*identity_commits, *co_author_commits]))
    duplicates = possible_duplicates(identities)
    rows = [(on.strip(), oe, n.strip(), e, identity_commits.get((on, oe, n, e), 0),
             co_author_commits.get((on, oe, n, e), 0), duplicates.get(e, ""),
             (bot_reason(on, oe, n, e) or "") if bot_reason else "",
             identity_family(on, oe, n, e) or "")
            for (on, oe, n, e) in identities]
    return sorted(rows, key=lambda row: (row[3], row[1], row[2], row[0]))


def write_identities_csv(path: Union[str, Path], identity_commits: Mapping[Identity, int],
                         metadata: Optional[Mapping[str, str]] = None,
                         bot_reason: Optional[BotReason] = None,
                         co_author_commits: Optional[Mapping[Identity, int]] = None) -> None:
    """The report, after '# name: value' lines for the metadata, as in the edge list."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        for name, value in (metadata or {}).items():
            f.write(f"# {name}: {value}\n")
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(identity_rows(identity_commits, bot_reason, co_author_commits))
