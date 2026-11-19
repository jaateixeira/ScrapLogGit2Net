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

## 6. Weighting options and lines-of-code weights

**Decided (2026-11-18).** One option for the weight of a tie, e.g. `--weight-by`, with three values:
1. `commits` (the default, today's rule): one per developer pair and commit time, however many files they share.
2. `file-commits`: one per shared file per co-editing commit. Example: Alice changes `a.py` and `b.py` at 10:00, Carol changes `a.py` and `b.py` at 11:00, then `a.py` at 12:00 and at 13:00: `commits` gives Alice–Carol 3, `file-commits` 4.
3. `lines`: lines added + deleted, in the shared files, by the commit that creates the co-edit (the later developer's).

Values 1 and 2 need no new input; value 3 needs the `--numstat` log below.

**What.** Weight ties by lines changed (from `git log --numstat`) instead of the number of co-edits. The network types `inter_individual_weighted_LOC_temporal` and `inter_individual_graph_weighted_SUM_LOC` exist as options but are not exported.

**Why.** A one-line fix and a 2,000-line rewrite count the same now.

**Design questions.**
- The input format must include `--numstat`, as for item 3. Binary files (`-` in numstat) and renames must be handled deliberately.
- Which lines count for a tie: decided, the later developer's (see above).
- Added and deleted lines together or separately.

## Also planned

The developer–file (bipartite), file-dependency and "developer_sequential" networks: see [planned-network-definitions.md](planned-network-definitions.md).
