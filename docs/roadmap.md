# Roadmap: planned next

Features planned next, in this order. Each one changes who the nodes are or how ties are counted, so each starts with its design questions, which are answered before any code is written. Each ships as an option with the current behaviour as the default, is recorded in the output metadata (`scraplog_parameters`), and is tested against a hand-computed network.

The first two change who the nodes are and affect every analysis, which is why they came first.

## 1. Identity merging — done

Implemented as `--mailmap FILE` (README, Q10; [scrapLog page](tools/scrapLog.md)). Decisions:
- Git's `.mailmap` format and matching rules (checked against `git check-mailmap`).
- No automatic merging: `<output>.identities.csv` lists every identity, its mapping and possible duplicates (same name with other e-mails; e-mails differing only in case).
- The mapped e-mail is the node and gives the affiliation.
- `-fe` removes a commit if its original or its mapped e-mail is listed.

## 2. Bot detection and exclusion — done

Implemented as `--exclude-bots` and `--bots FILE` (README, Q11; [scrapLog page](tools/scrapLog.md)). Decisions:
- Built-in, documented rules (`[bot]`, known bot names, names ending in `bot`/`robot`, known automated accounts) plus an optional `--bots FILE` of e-mails and regular expressions.
- Detected on every run, excluded only with `--exclude-bots`: default networks are unchanged.
- Reported in a `bot` column of `<output>.identities.csv` (with commit counts; bots stay listed when excluded) and in a console table.
- Shared import accounts such as `gardener@tensorflow.org` are treated as bots.

## 3. `Co-authored-by` trailers — done

Implemented as `--co-authors` (README, Q13; [scrapLog page](tools/scrapLog.md)). Decisions:
- Input: `git log --pretty=format:"==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)" --name-only` (or `--name-status -M`); the old formats keep working, and trailer lines are ignored without the option.
- A co-author counts as having changed every file of the commit, like the author, and is linked to the author: one co-edit per pair and commit time, the rule used between commits.
- `--mailmap`, `-fe` and `--exclude-bots` apply to each person; co-authors keep the commit of an excluded author.
- `<output>.identities.csv` has a `co_authored` column.

## 4. Relational-event export (REM / DyNAM)

**What.** A CSV with one row per time-stamped co-edit (`sender, receiver, time, file`), ready for relational event models (`rem`, `goldfish` in R).

**Why.** These are the models the tool's output is meant for. The data already exists in the temporal network, before the files are dropped.

**Design questions.**
- Undirected ties as two rows or one; which developer is the sender (the one who commits later?).
- One row per file, or per commit (files as a list or a count).
- Time format (the log's offset, UTC, or seconds since the epoch).

## 5. Time-sliced snapshots

**What.** One network per period (month, quarter, year or release tag), for longitudinal SNA (ERGM over time, SAOM/RSiena).

**Why.** Longitudinal models need a series of networks over the same set of actors.

**Design questions.**
- Period boundaries: calendar periods (in UTC?) or release tags.
- The same node set in every slice (as RSiena needs), or only active developers.
- Ties per slice only, or cumulative.
- File names and format (one GraphML per slice, or one file with all slices).

## 6. Weighting options and lines-of-code weights — done

Implemented as `--weight-by {commits,file-commits,lines}` (README, Q14; [scrapLog page](tools/scrapLog.md); `scraplog/weights.py`). Decisions (2026-11-18 and 2026-11-19):
- `commits` (the default, today's rule): one per developer pair and commit time, however many files they share. `file-commits`: one per shared file per co-edit (Alice changes `a.py` and `b.py`, Carol changes both, then `a.py` twice: `commits` 3, `file-commits` 4). `lines`: lines added + deleted in the shared files by the commit that creates the co-edit (the later developer's).
- Input for `lines`: `git log --pretty=format:"==%an;%ae;%ad==" --numstat --summary -M`. `--summary` gives renames git's similarity, so `--follow-renames` follows the same renames as with `--name-status -M`; without it, a 0-line text rename counts as pure.
- A file change with no countable lines (binary file, pure rename, mode change) counts as 1 line, so every value gives the same pairs and all weights are at least 1.
- `--min-coedits` and `--max-coedits` count co-edits, whatever the weight.
- The temporal network's edges get a `weight` attribute (not with `commits`); the edge list's `weight` is the sum, and a `coedits` column is added.
- The network types `inter_individual_weighted_LOC_temporal` and `inter_individual_graph_weighted_SUM_LOC` are still accepted but not exported.

## Also planned

The developer–file (bipartite), file-dependency and "developer_sequential" networks: see [planned-network-definitions.md](planned-network-definitions.md).
