"""
Bot detection (always on, reported) and exclusion (--exclude-bots, off by default).

An account is a bot if its name or e-mail matches one of the built-in rules below,
or an entry of a --bots FILE. With --mailmap, the original and the mapped identity
are both checked. Names and e-mails are compared without regard to case. The
e-mail's local part is checked without a GitHub id prefix ('12345+name@...').

Built-in rules (the reason written to the 'bot' column of <output>.identities.csv):

    [bot]               '[bot]' in the name or e-mail (GitHub Apps: dependabot[bot],
                        github-actions[bot], ...)
    name: <name>        the name or e-mail local part is a known bot account
                        (KNOWN_BOT_NAMES), e.g. dependabot, renovate, github-actions
    ends in bot         the name or e-mail local part ends in 'bot' or 'robot' after a
                        space, '-', '_' or '.' (tensorflow-bot, 'Renovate Bot',
                        k8s-ci-robot, bot@renovateapp.com); 'Talbot' is not matched
    account: <e-mail>   a known automated or shared account (KNOWN_BOT_EMAILS), e.g.
                        gardener@tensorflow.org, which imports Google's internal
                        commits: many people are behind it, but it is treated as a bot

--bots FILE adds entries, one per line ('#' starts a comment line):

    someone@example.org     an exact e-mail (reason 'file line N')
    re:<regex>              a Python regular expression searched in 'Name <e-mail>',
                            case-insensitive, e.g. re:^ci-runner

A plain e-mail address that is a GitHub 'noreply' address is NOT a bot by itself:
people commit with those addresses.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Pattern, Tuple, Union

KNOWN_BOT_NAMES = frozenset({
    "allcontributors", "all-contributors", "codecov", "copybara-service", "dependabot",
    "dependabot-preview", "github-actions", "greenkeeper", "imgbot", "mergify",
    "pre-commit-ci", "renovate", "semantic-release-bot", "snyk-bot",
})

# Automated or shared accounts, and why they are listed
KNOWN_BOT_EMAILS = {
    "gardener@tensorflow.org": "TensorFlow's import account for Google-internal commits",
    "noreply@github.com": "GitHub's own account (web-flow)",
}

_ENDS_IN_BOT = re.compile(r"(^|[\s._-])(ro)?bot$")
_GITHUB_ID_PREFIX = re.compile(r"^\d+\+")


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _local_part(email: str) -> str:
    return _GITHUB_ID_PREFIX.sub("", _norm(email).split("@", 1)[0])


def builtin_reason(name: str, email: str) -> Optional[str]:
    """The built-in rule that makes (name, e-mail) a bot, or None."""
    name, email = _norm(name), _norm(email)
    if "[bot]" in name or "[bot]" in email:
        return "[bot]"
    if email in KNOWN_BOT_EMAILS:
        return f"account: {email}"
    local = _local_part(email)
    for text in (name, local):
        if text in KNOWN_BOT_NAMES:
            return f"name: {text}"
    if _ENDS_IN_BOT.search(name) or _ENDS_IN_BOT.search(local):
        return "ends in bot"
    return None


@dataclass
class BotRules:
    # From --bots FILE: (e-mail, line number) and (pattern, line number)
    emails: dict = field(default_factory=dict)
    patterns: List[Tuple[Pattern, int]] = field(default_factory=list)

    def reason(self, name: str, email: str) -> Optional[str]:
        """Why (name, e-mail) is a bot, or None. The --bots file is checked first."""
        line = self.emails.get(_norm(email))
        if line is not None:
            return f"file line {line}"
        identity = f"{name.strip()} <{email}>"
        for pattern, line in self.patterns:
            if pattern.search(identity):
                return f"file line {line}"
        return builtin_reason(name, email)

    def identity_reason(self, original_name: str, original_email: str, name: str, email: str) -> Optional[str]:
        """Why a commit identity is a bot, checking the original and the mapped identity."""
        return self.reason(original_name, original_email) or (
            self.reason(name, email) if (name, email) != (original_name, original_email) else None)

    def __len__(self) -> int:
        return len(self.emails) + len(self.patterns)


def load_bot_rules(path: Union[str, Path, None]) -> BotRules:
    """The built-in rules plus those of a --bots file (None: built-in only).
    Raises ValueError with the line number for an invalid line."""
    rules = BotRules()
    if path is None:
        return rules
    for number, line in enumerate(Path(path).read_text(encoding="utf-8").splitlines(), 1):
        entry = line.strip()
        if not entry or entry.startswith("#"):
            continue
        if entry.startswith("re:"):
            try:
                rules.patterns.append((re.compile(entry[3:], re.IGNORECASE), number))
            except re.error as error:
                raise ValueError(f"line {number}: invalid regular expression: {error}") from None
        elif "@" in entry and " " not in entry:
            rules.emails[_norm(entry)] = number
        else:
            raise ValueError(f"line {number}: expected an e-mail or re:<regex>: {entry!r}")
    return rules
