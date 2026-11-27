"""
Named file filters (presets), applied to every commit before the networks are built, like -ff.

    --exclude-agent-files   files that only exist because a project uses AI coding agents
                            (AGENT_FILE): agent skills (SKILL.md, skills/), context and
                            instruction files (CLAUDE.md, AGENTS.md, GEMINI.md,
                            copilot-instructions.md, .cursorrules) and agent folders (.claude/,
                            .cursor/, .agents/, .codex/, .gemini/, .windsurf/, .opencode/).
                            Ties through them are a by-product of adopting agents, not of
                            working on the same code.
    --exclude-hub-files     project-wide files that many developers touch whatever they work on
                            (HUB_FILE): README, changelog, history, contributing, license and
                            authors files; lock and packaging files (*.lock, package-lock.json,
                            pyproject.toml, setup.py/cfg, requirements*.txt); .gitignore,
                            .pre-commit-config.yaml, Makefile, Dockerfile; everything under
                            .github/. A rule by name, unlike the hotspot options, which count
                            developers.
    --code-only             only source-code files: the extensions in CODE_EXTENSIONS
                            (programming languages; no documentation, data, configuration,
                            markup or style sheets, and no files without an extension such
                            as Makefile). Added to the -ie list if both are given.

Paths are matched as written in each commit, without regard to case; a pattern that starts
with '(^|/)' matches in any folder. The rules are deliberately
short and fixed, so that results can be reproduced. Use -ff, -ie or -xe for anything else.
"""

import re

AGENT_FILE = re.compile(
    r"(^|/)(skill\.md|claude\.md|agents\.md|gemini\.md|copilot-instructions\.md|\.cursorrules)$"
    r"|(^|/)\.(claude|cursor|agents|codex|gemini|windsurf|opencode)/"
    r"|(^|/)skills/",
    re.IGNORECASE,
)

HUB_FILE = re.compile(
    r"(^|/)(readme|changelog|changes|history|contributing|license|authors)(\.[a-z]+)?$"
    r"|\.lock$|(^|/)(package-lock\.json|pyproject\.toml|setup\.(py|cfg)|requirements[^/]*\.txt"
    r"|\.gitignore|\.pre-commit-config\.yaml|makefile|dockerfile)$|(^|/)\.github/",
    re.IGNORECASE,
)

CODE_EXTENSIONS = frozenset("""
.py .pyi .c .h .cc .cpp .cxx .hpp .hh .hxx .cu .cuh .m .mm .java .kt .kts .scala .groovy .go .rs
.js .jsx .mjs .cjs .ts .tsx .mts .cts .vue .svelte .astro .rb .php .cs .fs .vb .swift .dart .lua
.r .jl .ex .exs .erl .hrl .hs .ml .mli .clj .cljs .elm .zig .nim .pl .pm .sh .bash .zsh .fish
.ps1 .sql .sol .v .sv .vhd .f90 .f .asm .s .gd .cr
""".split())


def is_agent_file(path: str) -> bool:
    return bool(AGENT_FILE.search(path))


def is_hub_file(path: str) -> bool:
    return bool(HUB_FILE.search(path))
