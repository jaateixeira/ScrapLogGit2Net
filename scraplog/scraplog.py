#!/usr/bin/env python3
"""
Scrap date, authors, affiliations and file changes from a Git Changelog.
to build networks of who works with who in a
"""

import argparse

from scraplog import version_text
import atexit
import sys
import time
from pathlib import Path
from scraplog.core.models import ProcessingState
from rich.markup import escape
from scraplog.utils.unified_console import console, Table, print_info, print_tip, print_fatal_error, print_warning
from scraplog.identity import load_email_aggregation_config, load_email_filter_file
from scraplog.output import export_results
from scraplog.parsing import load_file_filter_file, process_changelog_file
from scraplog.pipeline import execute_data_processing_pipeline
from scraplog.networks.temporal import parse_duration
from scraplog.hotspots import MAX_TOP_HOTSPOT_FILES, apply_hotspot_filter
from scraplog.bots import load_bot_rules
from scraplog.mailmap import load_mailmap
from scraplog.renames import apply_rename_following
from scraplog.weights import WEIGHT_BY
from scraplog.file_presets import CODE_EXTENSIONS
from scraplog.ai_agents import identity_family
from scraplog.exit_codes import EXIT_NO_NETWORK, NO_NETWORK_MESSAGE


def print_exit_info(start_time: float) -> None:
    """console.print execution summary at exit."""
    execution_time = time.time() - start_time
    table = Table(title="Script Execution Summary")
    table.add_column("Metric", style="cyan")
    table.add_column("Value", style="magenta")
    table.add_row("Total execution time", f"{execution_time:.2f} seconds")
    table.add_row("Script arguments", escape(str(sys.argv[1:])))
    console.print(table)


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Scrap git changelog to create networks/graphs for research purposes'
    )
    parser.add_argument('-l', '--load', type=Path,
                        help='load a change log saved with -s. Not implemented yet: '
                             'stops with an error')
    parser.add_argument('-r', '--raw', type=Path, required=True,
                        help='processes from a raw git changelog')
    parser.add_argument('-s', '--save', type=Path,
                        help='also save the parsed change log to this file (Python pickle)')
    parser.add_argument('-fe', '--filter-emails', type=Path,
                        help='ignores the emails listed in a text file (one email per line)')
    parser.add_argument('-ff', '--filter-files', type=Path,
                        help='ignores the files listed in a text file (one file per line). '
                             'Lines can be exact paths (src/main.py) or wildcard patterns '
                             '(*.md, docs/*); blank lines and lines starting with # are ignored')
    # after the existing -ff / --filter-files argument:
    parser.add_argument(
        '-ie', '--include-only-with-file-extensions',
        nargs='+',
        metavar='EXT',
        help='only process files with these extensions (e.g. -ie .py .cpp .cu)'
    )
    parser.add_argument(
        '-xe', '--exclude-all-with-file-extensions',
        nargs='+',
        metavar='EXT',
        help='skip files with these extensions (e.g. -xe .json .html .php)'
    )
    parser.add_argument('--exclude-agent-files', action='store_true',
                        help='ignore files that exist because a project uses AI coding agents: SKILL.md, '
                             'CLAUDE.md, AGENTS.md, GEMINI.md, copilot-instructions.md, .cursorrules, and the '
                             'folders .claude/, .cursor/, .agents/, .codex/, .gemini/, .windsurf/, .opencode/ '
                             'and skills/ (scraplog/file_presets.py)')
    parser.add_argument('--exclude-hub-files', action='store_true',
                        help='ignore project-wide files: README, changelog, contributing, license and authors '
                             'files, lock and packaging files, .gitignore, Makefile, Dockerfile and .github/ '
                             '(scraplog/file_presets.py)')
    parser.add_argument('--code-only', action='store_true',
                        help='only process source-code files (the programming-language extensions in '
                             'scraplog/file_presets.py); added to the -ie list if both are given')
    parser.add_argument('-a', '--aggregate-email-prefixes', type=Path,
                        help='JSON file mapping the organization part of email domains to an organization name '
                             '(exact, case-insensitive match; e.g. {"gmail": "google", "googlemail": "google"})')
    parser.add_argument('-t', '--type-of-network',
                        choices=['inter_individual_graph_unweighted',
                                 'inter_individual_graph_weighted',
                                 'inter_individual_graph_temporal',
                                 'inter_individual_weighted_LOC_temporal',
                                 'inter_individual_graph_weighted_SUM_LOC'],
                        default='inter_individual_graph_unweighted',
                        help='Type of network to generate (default: inter_individual_graph_unweighted)')
    parser.add_argument('-tntr', '--temporal-network-time-resolution', type=int, default=1,
                        help='Temporal network time resolution in seconds. Only 1 (the default) is '
                             'implemented so far; other values stop with an error')
    parser.add_argument('--coedit-window', metavar='DURATION',
                        help='only link developers whose changes to a file are at most this far apart: '
                             'a number with s, m, h or d (e.g. 30d, 12h, 90m, 3600s; a number alone '
                             'means seconds). Default: no limit')
    parser.add_argument('--min-coedits', metavar='N', type=int, default=1,
                        help='only keep developer pairs with at least N time-stamped co-edits '
                             '(counted after --coedit-window). Default: 1 (every pair)')
    parser.add_argument('--max-coedits', metavar='N', type=int, default=None,
                        help='only keep developer pairs with at most N time-stamped co-edits '
                             '(counted after --coedit-window). Default: no limit')
    parser.add_argument('--weight-by', choices=WEIGHT_BY, default='commits',
                        help='the weight of a tie: commits (the default: one per co-edit, i.e. per developer '
                             'pair and commit time), file-commits (one per shared file of each co-edit) or '
                             'lines (lines added + deleted in the shared files by the later commit; at least 1 '
                             'per file; needs a log made with --numstat -M)')
    parser.add_argument('--ignore-top-hotspot-files', metavar='K', type=int, default=0,
                        help='ignore the K files (0-20) changed by the most developers (ties broken by '
                             'path), before building the networks. Listed in <output>.ignored-files.csv')
    parser.add_argument('--ignore-files-with-more-than-developers', metavar='N', type=int, default=None,
                        help='ignore files changed by more than N developers, before building the '
                             'networks. Listed in <output>.ignored-files.csv')
    parser.add_argument('--co-authors', action='store_true',
                        help="credit the co-authors of Co-authored-by trailers with every file of the commit, "
                             "like its author. Needs a log made with "
                             "--pretty=format:\"==%%an;%%ae;%%ad==%%n%%(trailers:key=Co-authored-by,unfold)\"")
    parser.add_argument('--follow-renames', action='store_true',
                        help='treat a file renamed or moved without changes (R100) as the same file under its '
                             'latest path. Needs a log made with --name-status -M. Renames are listed in '
                             '<output>.renames.csv')
    parser.add_argument('--exclude-bots', action='store_true',
                        help='leave out commits by bots (built-in rules plus --bots FILE) before building '
                             'the networks. Bots are always listed in the bot column of <output>.identities.csv')
    parser.add_argument('--bots', metavar='FILE', type=Path,
                        help='more bot accounts, one per line: an e-mail, or re:<regex> searched in '
                             "'Name <e-mail>'. Used for the bot column and --exclude-bots")
    parser.add_argument('--mailmap', metavar='FILE', type=Path,
                        help="merge identities with a mailmap file in Git's .mailmap format "
                             "(Proper Name <proper@e.mail> <commit@e.mail>). The mapped e-mail is the "
                             "developer's node. Merges and possible duplicates are listed in "
                             "<output>.identities.csv")
    parser.add_argument('--exclude-ai-agents', action='store_true',
                        help='leave out AI coding agents (Claude, Copilot, Cursor, Codex, Devin, ...; rules in '
                             'scraplog/ai_agents.py) as authors and, with --co-authors, as co-authors. AI agents '
                             'are always listed in the ai_agent column of <output>.identities.csv')
    parser.add_argument('--ai-agent-nodes', action='store_true',
                        help='count each AI agent family as one developer: all its identities become the node '
                             '<family>@ai-agent (e.g. claude@ai-agent). Agents are then kept with --exclude-bots')
    parser.add_argument('--keep-malformed-emails', action='store_true',
                        help="keep commits whose author e-mail cannot be parsed (no '@', or nothing before or "
                             "after it, e.g. 'name', '@name', 'name@'): the e-mail as written is the node, with "
                             "an unknown affiliation. Default: such commits are left out with a warning")
    parser.add_argument('-o', '--output-file', type=Path,
                        help='creates a network/graph graphml file with the given name')

    parser.add_argument(
        '-v', '--verbose',
        action='count',
        default=0,
        help='Increase verbosity level (use -v, -vv, or -vvv)'
    )
    parser.add_argument('-d', '--debug', action='store_true',
                        help='Interactive debug mode: after each step, ask on the terminal whether to inspect '
                             'the processing state and whether to continue (no ends the run). '
                             'Do not use it in scripts')
    parser.add_argument('-st', '--strict', action='store_true',
                        help="strict validation mode - fail on validation errors")

    parser.add_argument('--version', action='version', version=version_text(parser.prog))

    return parser.parse_args()


def setup_processing_state(state: ProcessingState, args: argparse.Namespace) -> None:
    """Configure the processing state based on arguments."""
    # Set modes
    state.verbose_mode = True if args.verbose == 1 else False
    state.very_verbose_mode = True if args.verbose == 2 else False
    state.debug_mode = True if args.debug else False
    state.strict_validation = args.strict

    state.network_type = args.type_of_network

    # Loading a saved change log is not implemented: stop instead of silently
    # parsing the raw log given with -r.
    if args.load:
        print_fatal_error(
            "Loading a saved change log (-l) is not implemented yet",
            "Leave out -l; scrapLog parses the raw git log given with -r.")
        sys.exit(1)

    # Only a 1-second temporal resolution is implemented. Stop instead of silently
    # ignoring another value, which would give a network the user did not ask for.
    if args.temporal_network_time_resolution != 1:
        print_fatal_error(
            f"Temporal network time resolution {args.temporal_network_time_resolution} is not implemented yet",
            "Only -tntr 1 (one second, the default) is supported. Leave out -tntr.")
        sys.exit(1)

    if args.mailmap is not None:
        try:
            state.mailmap = load_mailmap(args.mailmap)
        except (OSError, ValueError) as error:
            print_fatal_error(f"Cannot read --mailmap {args.mailmap}: {error}",
                              "Give a file in Git's .mailmap format, e.g. 'Proper Name <proper@e.mail> <commit@e.mail>'.")
            sys.exit(1)
        print_info(f"Mailmap {args.mailmap}: {len(state.mailmap)} entries")

    try:
        state.bot_rules = load_bot_rules(args.bots)
    except (OSError, ValueError) as error:
        print_fatal_error(f"Cannot read --bots {args.bots}: {error}",
                          "Give one e-mail or re:<regex> per line; lines starting with # are comments.")
        sys.exit(1)
    if args.bots is not None:
        print_info(f"Bot list {args.bots}: {len(state.bot_rules)} entries")
    state.exclude_bots = args.exclude_bots
    state.keep_malformed_emails = args.keep_malformed_emails
    if args.exclude_ai_agents and args.ai_agent_nodes:
        print_fatal_error("--exclude-ai-agents and --ai-agent-nodes cannot be used together",
                          "Leave AI agents out (--exclude-ai-agents) or keep them as one node per agent (--ai-agent-nodes).")
        sys.exit(1)
    state.exclude_ai_agents = args.exclude_ai_agents
    state.ai_agent_nodes = args.ai_agent_nodes
    state.follow_renames = args.follow_renames
    state.credit_co_authors = args.co_authors
    state.weight_by = args.weight_by

    if args.coedit_window is not None:
        try:
            state.coedit_window = parse_duration(args.coedit_window)
        except ValueError as error:
            print_fatal_error(f"Invalid --coedit-window: {error}",
                              "Give a positive number with s, m, h or d, e.g. 30d, 12h, 90m or 3600s.")
            sys.exit(1)

    if args.min_coedits < 1:
        print_fatal_error(f"Invalid --min-coedits: {args.min_coedits}", "Give a whole number of at least 1.")
        sys.exit(1)
    state.min_coedits = args.min_coedits

    if args.max_coedits is not None and args.max_coedits < args.min_coedits:
        print_fatal_error(f"Invalid --max-coedits: {args.max_coedits}",
                          f"Give a whole number of at least --min-coedits ({args.min_coedits}).")
        sys.exit(1)
    state.max_coedits = args.max_coedits

    if not 0 <= args.ignore_top_hotspot_files <= MAX_TOP_HOTSPOT_FILES:
        print_fatal_error(f"Invalid --ignore-top-hotspot-files: {args.ignore_top_hotspot_files}",
                          f"Give a whole number from 0 to {MAX_TOP_HOTSPOT_FILES}.")
        sys.exit(1)
    state.ignore_top_hotspot_files = args.ignore_top_hotspot_files

    if args.ignore_files_with_more_than_developers is not None and args.ignore_files_with_more_than_developers < 1:
        print_fatal_error(f"Invalid --ignore-files-with-more-than-developers: {args.ignore_files_with_more_than_developers}",
                          "Give a whole number of at least 1.")
        sys.exit(1)
    state.max_developers_per_file = args.ignore_files_with_more_than_developers

    if state.verbose_mode:
        print_info('Verbose mode')

    if state.very_verbose_mode:
        print_info('Very verbose mode')

    if state.debug_mode:
        print_info('Debug mode')
        print_info('You will be called to continue step after step')
        print_info('You will be invited to ask for processing state')

    # Load email aggregation config
    if args.aggregate_email_prefixes:
        state.email_aggregation_config = load_email_aggregation_config(
            args.aggregate_email_prefixes
        )

    # Set filtering modes
    if args.filter_emails:
        state.email_filtering_mode = True
        print_info("Email filtering turned on.")
        print_tip("The filtering based on  only happen when creating the graphml network output file.")

    if args.filter_files:
        state.file_filtering_mode = True
        console.print("\nFile filtering turned on")
        load_file_filter_file(state, args.filter_files)

    # Load specific filter files
    if state.email_filtering_mode and args.filter_emails:
        load_email_filter_file(state, args.filter_emails)


    # Lot file extensions to be filtered
    if args.include_only_with_file_extensions:
        state.include_extensions = {
            ext if ext.startswith('.') else f'.{ext}'
            for ext in args.include_only_with_file_extensions
        }
        print_info(f"Include-extensions filter active: {sorted(state.include_extensions)}")

    state.exclude_agent_files = args.exclude_agent_files
    state.exclude_hub_files = args.exclude_hub_files
    if args.code_only:
        state.include_extensions = set(state.include_extensions) | CODE_EXTENSIONS
        print_info(f"--code-only: {len(CODE_EXTENSIONS)} source-code extensions")

    if args.exclude_all_with_file_extensions:
        state.exclude_extensions = {
            ext if ext.startswith('.') else f'.{ext}'
            for ext in args.exclude_all_with_file_extensions
        }
        print_info(f"Exclude-extensions filter active: {sorted(state.exclude_extensions)}")

    if state.include_extensions and state.exclude_extensions:
        overlap = state.include_extensions & state.exclude_extensions
        if overlap:
            print_fatal_error(
                f"Conflicting extension filters: {sorted(overlap)} appear in both "
                f"-ie and -xe. Remove them from one of the two arguments."
            )
            sys.exit(1)


def report_ignored_hotspot_files(ignored) -> None:
    """Print the hotspot files left out (see scraplog/hotspots.py)."""
    table = Table(title=f"Ignored hotspot files ({len(ignored)})")
    table.add_column("File")
    table.add_column("Developers", justify="right")
    table.add_column("Reason")
    for file, developers, reason in ignored:
        table.add_row(escape(file), str(developers), escape(reason))
    console.print(table)


def report_co_authors(state: ProcessingState) -> None:
    """Say how many co-authors --co-authors credited (see scraplog/coauthors.py)."""
    if not state.statistics.n_co_author_lines:
        print_warning("--co-authors: the log has no Co-authored-by trailers. Make it with: git log "
                      '--pretty=format:"==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)" --name-only > <name>.IN')
    else:
        print_info(f"--co-authors: {state.statistics.n_co_author_lines} Co-authored-by trailers, "
                   f"{state.statistics.n_co_author_credits} co-authors credited")
    if state.statistics.n_malformed_co_author_lines:
        print_warning(f"{state.statistics.n_malformed_co_author_lines} Co-authored-by lines without "
                      "'Name <e-mail>' were ignored (-v shows them)")


def check_weight_by_lines(state: ProcessingState) -> None:
    """--weight-by lines needs a --numstat log: stop if the log has no numstat lines (each file
    would weigh 1 line, which is file-commits under another name)."""
    if state.weight_by == "lines" and not state.statistics.n_numstat_lines:
        print_fatal_error("--weight-by lines: the log has no --numstat lines",
                          'Make it with: git log --pretty=format:"==%an;%ae;%ad==" --numstat -M > <name>.IN')
        sys.exit(1)


def report_followed_renames(state: ProcessingState, n_followed: int) -> None:
    """Say how many renames --follow-renames followed (see scraplog/renames.py)."""
    if not state.renames:
        print_warning("--follow-renames: the log has no renames. Make it with --name-status -M: "
                      'git log --pretty=format:"==%an;%ae;%ad==" --name-status -M > <name>.IN')
        return
    print_info(f"--follow-renames: followed {n_followed} of {len(state.renames)} renames "
               f"(only renames without changes, R100, are followed)")


def report_bots(state: ProcessingState) -> None:
    """Print the accounts detected as bots and their commits (see scraplog/bots.py)."""
    commits_by_bot = {}
    for identity, commits in (state.identity_commits + state.co_author_commits).items():
        reason = state.bot_rules.identity_reason(*identity)
        if reason:
            key = (identity[3], reason)
            commits_by_bot[key] = commits_by_bot.get(key, 0) + commits
    if not commits_by_bot:
        return
    action = "excluded" if state.exclude_bots else "kept; use --exclude-bots to leave them out"
    table = Table(title=f"Bots detected ({len(commits_by_bot)}, {action})")
    table.add_column("E-mail")
    table.add_column("Commits", justify="right")
    table.add_column("Reason")
    for (email, reason), commits in sorted(commits_by_bot.items()):
        table.add_row(escape(email), str(commits), escape(reason))
    console.print(table)


def report_ai_agents(state: ProcessingState) -> None:
    """Print the identities detected as AI agents and their commits (see scraplog/ai_agents.py)."""
    rows = {}
    for counter, role in ((state.identity_commits, "author"), (state.co_author_commits, "co-author")):
        for identity, commits in counter.items():
            family = identity_family(*identity)
            if family:
                key = (family, identity[1], role)
                rows[key] = rows.get(key, 0) + commits
    if not rows:
        return
    if state.exclude_ai_agents:
        action = "excluded"
    elif state.ai_agent_nodes:
        action = "one node per agent"
    else:
        action = "kept as they are; see --exclude-ai-agents and --ai-agent-nodes"
    table = Table(title=f"AI agents detected ({len({k[0] for k in rows})} agents, {action})")
    table.add_column("Agent")
    table.add_column("E-mail")
    table.add_column("As")
    table.add_column("Commits", justify="right")
    for (family, email, role), commits in sorted(rows.items()):
        table.add_row(escape(family), escape(email), role, str(commits))
    console.print(table)


def report_file_presets(state: ProcessingState) -> None:
    """Say how many file changes --exclude-agent-files and --exclude-hub-files left out."""
    if state.exclude_agent_files:
        print_info(f"--exclude-agent-files: {state.statistics.n_agent_files_excluded} file changes left out")
    if state.exclude_hub_files:
        print_info(f"--exclude-hub-files: {state.statistics.n_hub_files_excluded} file changes left out")


def stop_if_no_commits(state: ProcessingState) -> None:
    """Stop with EXIT_NO_NETWORK when no commit with files is left after parsing and filtering
    (an empty log, every file filtered out, every author left out). The pipeline would
    otherwise fail later with "object of type 'NoneType' has no len()"."""
    if not state.parsed_change_log_entries:
        print_fatal_error(NO_NETWORK_MESSAGE,
                          "No commit with files is left after parsing and filtering "
                          f"({state.statistics.n_blocks} commits read).")
        sys.exit(EXIT_NO_NETWORK)


def main() -> None:
    start_time = time.time()
    atexit.register(print_exit_info, start_time)
    console.print(f"[blue]▶ Executing: {' '.join(sys.argv)}[/blue]")

    """Main execution function."""
    state = ProcessingState()
    args = parse_arguments()
    setup_processing_state(state, args)
    process_changelog_file(state, args)
    check_weight_by_lines(state)
    report_file_presets(state)
    report_bots(state)
    report_ai_agents(state)
    if state.credit_co_authors:
        report_co_authors(state)
    if state.follow_renames:
        report_followed_renames(state, apply_rename_following(state))
    if state.ignore_top_hotspot_files or state.max_developers_per_file is not None:
        report_ignored_hotspot_files(apply_hotspot_filter(state))
    stop_if_no_commits(state)
    execute_data_processing_pipeline(state)
    export_results(state, args)


if __name__ == "__main__":
    main()
