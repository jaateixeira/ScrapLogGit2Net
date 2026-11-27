"""
AI coding agents: detection (always on, reported) and two options, both off by default.

An identity (the author of a commit, or with --co-authors a co-author from a
'Co-authored-by' trailer) is an AI agent if its name or e-mail matches a rule below. The
rules give the agent's family, so that the many identities of one tool (claude[bot],
'Claude Opus 4.7 <noreply@anthropic.com>', ...) can be counted as one. Names and e-mails
are compared without regard to case. With --mailmap, the original and the mapped identity
are both checked.

    claude     e-mail @anthropic.com; 'claude[bot]'; name 'claude', 'claude code', or
               'claude ' followed by code/opus/sonnet/haiku/fable/mythos or a digit
    copilot    'copilot' in the name or e-mail (copilot-swe-agent[bot], GitHub Copilot)
    cursor     'cursoragent' in the e-mail; e-mail @cursor.com; name 'cursor', 'cursor agent'
    codex      e-mail @openai.com; 'codex' in the e-mail with 'openai' or '[bot]';
               name 'codex', 'openai codex', or 'codex' with '[bot]'
    devin      'devin-ai-integration' in the name or e-mail; name 'devin'
    jules      'google-labs-jules' in the name or e-mail
    gemini     'gemini-code-assist' or 'gemini-cli' in the name or e-mail; a name starting
               with 'gemini'
    aider      a name starting with 'aider'
    openhands  'openhands' in the name or e-mail
    amp        e-mail @ampcode.com; name 'amp'
    opencode   'opencode' in the name or e-mail
    windsurf   'windsurf' in the name or e-mail
    kiro       a name starting with 'kiro'

The family is written to the 'ai_agent' column of <output>.identities.csv and listed on
the console. Then:

    --exclude-ai-agents   leave out AI agents (their commits as authors, their credit as
                          co-authors) before the networks are built, as -fe does
    --ai-agent-nodes      count each family as ONE developer: every identity of the family
                          becomes the node '<family>@ai-agent' (affiliation 'ai-agent').
                          AI agents are then kept even with --exclude-bots, which still
                          drops the other bots (some agents are also GitHub Apps, e.g.
                          claude[bot], and match the bot rules)

AI tools named only in Co-authored-by trailers are credited with --co-authors only.
The rules list the agents seen in GitHub repositories in 2025-2026 and will miss new
ones. Use --bots or -fe for others.
"""

import re
from typing import Optional

AI_AGENT_DOMAIN = "ai-agent"
_CLAUDE_NAME = re.compile(r"^claude (code|opus|sonnet|haiku|fable|mythos|\d)")


def ai_agent_family(name: str, email: str) -> Optional[str]:
    """The AI agent family of (name, e-mail), or None for anyone else."""
    n = " ".join((name or "").split()).casefold()
    e = (email or "").strip().casefold()
    both = f"{n} {e}"
    if (e.endswith("@anthropic.com") or "claude[bot]" in both or n in ("claude", "claude code")
            or _CLAUDE_NAME.match(n)):
        return "claude"
    if "copilot" in both:
        return "copilot"
    if "cursoragent" in e or e.endswith("@cursor.com") or n in ("cursor", "cursor agent"):
        return "cursor"
    if (e.endswith("@openai.com") or ("codex" in e and ("openai" in e or "[bot]" in e))
            or n in ("codex", "openai codex") or ("codex" in n and "[bot]" in n)):
        return "codex"
    if "devin-ai-integration" in both or n == "devin":
        return "devin"
    if "google-labs-jules" in both:
        return "jules"
    if "gemini-code-assist" in both or "gemini-cli" in both or n.startswith("gemini"):
        return "gemini"
    if n.startswith("aider"):
        return "aider"
    if "openhands" in both:
        return "openhands"
    if e.endswith("@ampcode.com") or n == "amp":
        return "amp"
    if "opencode" in both:
        return "opencode"
    if "windsurf" in both:
        return "windsurf"
    if n.startswith("kiro"):
        return "kiro"
    return None


def identity_family(original_name: str, original_email: str, name: str, email: str) -> Optional[str]:
    """The AI agent family of a commit identity, checking the original and the mapped identity."""
    return ai_agent_family(original_name, original_email) or ai_agent_family(name, email)


def agent_node_email(family: str) -> str:
    """The node of a family with --ai-agent-nodes, e.g. 'claude@ai-agent'."""
    return f"{family}@{AI_AGENT_DOMAIN}"
