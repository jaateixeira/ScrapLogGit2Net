from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from typing import Any, List, DefaultDict, Dict, Optional, Set

import networkx as nx
import networkx_temporal as tx

""" Import the more simple str based types"""
from scraplog.core.types import Email, Affiliation, Filename, Timestamp

""" Import more complex types """
from scraplog.core.types import  ChangeLogEntry # tuple[DeveloperInfo, list[Filename],Timestamp]
from scraplog.core.types import EmailAggregationConfig # dict[str, str]
from scraplog.core.types import ConnectionWithFile # tuple[Connection, Filename, Timestamp]
from scraplog.core.types import Connection # tuple[Email, Email, Timestamp]


@dataclass
class NetworkContainer:
    """Container for temporal and static network representations of developer collaboration."""

    # Temporal networks
    temporal_network_with_time_and_file_attributes: tx.TemporalMultiGraph = field(
        default_factory=tx.TemporalMultiGraph
    )
    """Temporal multi-graph capturing developer-file interactions over time.

    This network preserves the temporal dimension of developer collaborations on files.
    Each edge represents a co-editing event and includes:
    - Timestamp: When the collaboration occurred
    - File path: Which file was being edited

    Use for:
    - Analyzing how collaboration patterns evolve
    - Identifying temporal communities
    - Studying developer specialization over time
    """

    coauthorship_temporal_network_with_time_attributes: tx.TemporalMultiGraph = field(
        default_factory=tx.TemporalMultiGraph
    )
    """Temporal co-authorship network from commit history.

    Captures when developers commit together, creating temporal collaboration edges.
    Each edge includes timestamp attributes. 

    In this data structure. Developers commiting at the same time one or more files, does not matter. 
    At least one is enough to assume collaboration . 

    Use for:
    - Studying team formation dynamics
    - Analyzing collaboration bursts
    - Temporal community evolution
    """

    # Static network graphs
    dev_to_dev_weighted_network: nx.Graph = field(default_factory=nx.Graph)
    """Weighted static collaboration graph.

    Aggregates all collaboration events into edge weights.
    Edge weight = total collaboration frequency (e.g., number of shared commits).

    Use for:
    - Community detection algorithms
    - Weighted centrality measures
    - Identifying key collaborators
    - Strength of ties analysis

    Used by Cailean Osborne, Farbod Daneshyan, Runzhi He, Hengzhi Ye, Yuxia Zhang, and Minghui Zhou. 2025. Characterising Open Source Co-opetition in Company-hosted Open Source Software Projects: The Cases of PyTorch, TensorFlow, and Transformers. Proc. ACM Hum.-Comput. Interact. 9, 2, Article CSCW046 (May 2025), 30 pages. https://doi.org/10.1145/3710944

    """

    dev_to_dev_unweighted_network: nx.Graph = field(default_factory=nx.Graph)
    """Unweighted static collaboration graph.

    Binary version showing if any collaboration exists between developers.
    Typically derived by thresholding the weighted network (weight >= 1).

    Use for:
    - Connectivity analysis
    - Component detection
    - Algorithms requiring unweighted inputs
    - Basic network visualization

    Used by Teixeira, J., Robles, G. & González-Barahona, J.M. Lessons learned from applying social network analysis on an industrial Free/Libre/Open Source Software ecosystem. J Internet Serv Appl 6, 14 (2015). https://doi.org/10.1186/s13174-015-0028-2

    """


@dataclass
class TimeStampedFileContribution:
    """A single contribution to a file."""
    email: Email
    timestamp: Timestamp
    commit_index: int  # To preserve order if timestamps are identical


@dataclass
class ProcessingStatistics:
    """Track processing statistics."""
    n_lines: int = 0
    n_blocks: int = 0
    n_blocks_changing_code: int = 0
    n_blocks_not_changing_code: int = 0
    n_changed_files: int = 0
    n_validation_errors: int = 0
    n_commits_processed: int = 0  # commit blocks accepted into the change log
    n_skipped_blocks: int = 0
    n_commits_excluded_by_email_filter: int = 0  # commits by -fe emails, dropped on purpose
    n_commits_excluded_as_bots: int = 0  # commits by bots, dropped with --exclude-bots
    n_commits_excluded_as_ai_agents: int = 0  # commits by AI agents, dropped with --exclude-ai-agents
    n_co_author_lines: int = 0  # valid Co-authored-by trailers read (with or without --co-authors)
    n_co_author_credits: int = 0  # co-authors credited with a commit (--co-authors)
    n_malformed_co_author_lines: int = 0  # Co-authored-by lines without '<e-mail>', ignored
    n_numstat_lines: int = 0  # --numstat file lines read (needed by --weight-by lines)
    n_agent_files_excluded: int = 0  # file changes left out by --exclude-agent-files
    n_hub_files_excluded: int = 0  # file changes left out by --exclude-hub-files
    n_malformed_emails: int = 0  # commit headers whose e-mail cannot be parsed ('name', '@name', 'name@')

    def increment_validation_errors(self) -> None:
        """Increment validation error count."""
        self.n_validation_errors += 1

    def increment_skipped_blocks(self) -> None:
        """Increment skipped blocks count."""
        self.n_skipped_blocks += 1


@dataclass
class ProcessingState:
    network_type = None

    """Container for all processing state."""
    statistics: ProcessingStatistics = field(default_factory=ProcessingStatistics)

    parsed_change_log_entries: List[ChangeLogEntry] = field(default_factory=list)

    """Parsed changelog entries from git log

    Each ChangeLogEntry contains:
    - author_email: Email - Email of the commit author
    - author_date: DateTime - When the commit was made  
    - files_changed: List[Filename] - Files modified in this commit
    - commit_message: str - Description of changes

    This is the raw input data that drives all subsequent processing.
    """

    map_files_to_their_contributors: DefaultDict[Filename, List[Email]] = field(
        default_factory=lambda: defaultdict(list)
    )

    """Inverted index mapping files to their contributors.

        Key: Filename - Path to the file within the repository
        Value: List[Email] - All contributors who have modified this file

        Built by aggregating parsed_change_log_entries . Used for:
        - Identifying files with multiple contributors (collaboration points)
        - Generating per-file contribution statistics
        - Filtering files based on contributor criteria
        """

    file_coediting_collaborative_relationships: List[ConnectionWithFile] = field(default_factory=list)

    """File coediting collaborative relationships between contributor pairs.

        Each ConnectionWithFile represents a collaboration event on a specific file:
        - email1: Email - First contributor
        - email2: Email - Second contributor  
        - filename: Filename - The file where they collaborated
        - collaboration_count: int - Number of times they worked on this file
        - first_collaboration: DateTime - Earliest collaboration on this file
        - last_collaboration: DateTime - Most recent collaboration on this file

        This preserves file context before aggregation into pair-level connections.
        """

    aggregated_file_coediting_collaborative_relationships: List[Connection] = field(default_factory=list)

    """Aggregated collaboration relationships between contributor pairs.

        Each Connection represents a unique contributor pair across all files:
        - email1: Email - First contributor
        - email2: Email - Second contributor
        - total_collaborations: int - Total collaborations across all files
        - files_shared: List[Filename] - Files they've both worked on
        - first_interaction: DateTime - When they first collaborated
        - last_interaction: DateTime - Most recent collaboration

        This is the deduplicated view used for network graph construction.
        Populated by aggregating connections_with_files.
        """


    container_of_extracted_networks: NetworkContainer = field(default_factory=NetworkContainer)

    # Track unique contributors per file (automatically handles duplicates)
    accumulated_history_of_contributors_by_file = defaultdict(set)
    # Track unique files per contributor (automatically handles duplicates)
    accumulated_history_of_files_by_contributor = defaultdict(set)


    # Add to ProcessingState:
    file_history: DefaultDict[Filename, List[TimeStampedFileContribution]] = field(
        default_factory=lambda: defaultdict(list)
    )

    affiliations: Dict[Email, Affiliation] = field(default_factory=dict)
    emails_to_filter: Set[Email] = field(default_factory=set)
    excluded_emails: Set[Email] = field(default_factory=set)  # -fe emails that had commits

    email_aggregation_config: EmailAggregationConfig = field(default_factory=dict)

    # Operational modes
    verbose_mode: bool = False
    very_verbose_mode: bool = False
    debug_mode: bool = False
    save_mode: bool = False
    load_mode: bool = False
    raw_mode: bool = False
    email_filtering_mode: bool = False
    # existing fields for reference
    file_filtering_mode: bool = False
    files_to_filter: set[str] = field(default_factory=set)  # exact paths, e.g. 'src/main.py'
    file_filter_patterns: list[str] = field(default_factory=list)  # wildcard patterns, e.g. '*.md'

    # NEW
    include_extensions: set[str] = field(default_factory=set)  # e.g. {'.py', '.cpp'}
    exclude_extensions: set[str] = field(default_factory=set)  # e.g. {'.json', '.html'}
    strict_validation: bool = False  # Whether to fail on validation errors
    # Edge definition: link only to developers whose latest change to the file is at most this
    # much earlier (--coedit-window). None: no limit (see extract_temporal_network_from_parsed_change_log_entries)
    coedit_window: Optional[timedelta] = None
    # Edge definition: keep only developer pairs with at least this many time-stamped co-edits
    # (--min-coedits; counted after coedit_window). 1: every pair (see keep_pairs_by_coedit_count)
    min_coedits: int = 1
    # ... and at most this many (--max-coedits). None: no upper limit
    max_coedits: Optional[int] = None
    # Weight of a tie (--weight-by, scraplog/weights.py): 'commits' (one per co-edit, i.e.
    # per developer pair and commit time), 'file-commits' (per shared file of each co-edit)
    # or 'lines' (lines added + deleted in the shared files by the later commit)
    weight_by: str = "commits"
    # With weight_by 'lines': for each parsed entry, its files' weights in lines (path -> lines
    # added + deleted, at least 1), aligned with parsed_change_log_entries
    entry_file_lines: list = field(default_factory=list)
    # Hotspot files left out before building networks (see scraplog/hotspots.py):
    # the top N files by number of developers (--ignore-top-hotspot-files) and files with more
    # developers than this (--ignore-files-with-more-than-developers; None: no limit)
    ignore_top_hotspot_files: int = 0
    max_developers_per_file: Optional[int] = None
    # (file, developers, reason) of the files left out, most developers first
    ignored_hotspot_files: list = field(default_factory=list)
    # --mailmap: maps commit identities to people (scraplog/mailmap.py). None: no merging
    mailmap: Optional[Any] = None
    # Bot rules (scraplog/bots.py): built-in plus --bots FILE. Detection is always on; commits
    # by bots are dropped only with --exclude-bots
    bot_rules: Optional[Any] = None
    exclude_bots: bool = False
    # --keep-malformed-emails: keep authors whose e-mail cannot be parsed (no '@', or nothing
    # before or after it) as written, with an unknown affiliation, instead of leaving them out
    keep_malformed_emails: bool = False
    # Named file filters (scraplog/file_presets.py): --exclude-agent-files, --exclude-hub-files
    # (--code-only fills include_extensions)
    exclude_agent_files: bool = False
    exclude_hub_files: bool = False
    # AI coding agents (scraplog/ai_agents.py): detection is always on; --exclude-ai-agents
    # leaves them out, --ai-agent-nodes makes each agent family one node
    exclude_ai_agents: bool = False
    ai_agent_nodes: bool = False
    # --follow-renames (scraplog/renames.py): every rename in the log (renames.Rename), the
    # renames and deletions of each commit (by commit index, from every commit, also those
    # left out), the commit index of each parsed entry, and the times of the first and last commit
    follow_renames: bool = False
    # --co-authors (scraplog/coauthors.py): credit Co-authored-by trailers. co_author_commits
    # counts each co-author identity's commits, as identity_commits does for authors
    credit_co_authors: bool = False
    co_author_commits: Counter = field(default_factory=Counter)
    renames: list = field(default_factory=list)
    path_events_by_commit: dict = field(default_factory=dict)
    entry_commit_indexes: List[int] = field(default_factory=list)
    first_and_last_commit_time: List[str] = field(default_factory=list)
    # (original name, original e-mail, name, e-mail) -> commits, for <output>.identities.csv
    identity_commits: Counter = field(default_factory=Counter)

    # Network graph
    dev_to_dev_network: nx.Graph = field(default_factory=nx.Graph)
    # TODO deprecate

