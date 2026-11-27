# scrapLog.py

`scrapLog.py` is the core tool of ScrapLogGit2Net. It reads a raw Git log and builds a network of developers who co-edited the same files. Developers are identified by their commit email, and their affiliation is inferred from the email domain. Use it as the first step: the other tools work on the GraphML files it writes.

## Run it

From the repository root:

```
./scrapLog.py -r <raw git log> [options]
```

After `pip install -e .` the same tool is available as the console command `scrapLog`:

```
scrapLog -r <raw git log> [options]
```

## Input

A raw Git log made with:

```
git log --pretty=format:"==%an;%ae;%ad==" --name-only > myproject.IN
```

Each commit is a header line followed by the changed files, one per line:

```
==Thai Nguyen;thaink@google.com;Thu Mar 28 04:29:52 2024 -0700==
tensorflow/compiler/mlir/quantization/tensorflow/python/quantize_model.py
```

Details from the parser (`scraplog/parsing.py`):

- The header must match `==name;email;date timezone==`, where the timezone is like `-0700`. Three other header forms are also accepted: `==Name email;;date timezone==`, `==email;;date timezone==`, and a Launchpad bot header `==Launchpad;;date timezone==` (email `launchpad@bot.bot`, affiliation `bot`).
- A header that cannot be parsed is skipped and counted as a skipped block. An e-mail that cannot be parsed (no `@`, or nothing before or after it: `name`, `@name`, `name@`) counts as a validation error and its commit is left out with a warning; `--keep-malformed-emails` keeps such commits (see Options).
- Blank lines are ignored. A commit with no files left (empty, merge, or all files filtered out) is skipped.
- If the log starts with a line that is not a header, the tool stops with an error (exit code 1).

To credit co-authors (`--co-authors`), add the `Co-authored-by` trailers under each header (git 2.22 or later):

```
git log --pretty=format:"==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)" --name-only > myproject.IN
```

Each trailer is a line `Co-authored-by: Name <e-mail>` between the header and the files (the key is matched without regard to case). Trailer lines are never taken as file names; without `--co-authors` they are ignored, so the networks are the same as from a log without trailers. A trailer line without `<e-mail>` is ignored and counted (`-v` shows it). This format can be combined with `--name-status -M` below.

To follow renamed files (`--follow-renames`), make the log with file statuses and rename detection instead:

```
git log --pretty=format:"==%an;%ae;%ad==" --name-status -M > myproject.IN
```

Each file line then starts with its status and a tab: `M<TAB>path` (also `A`, `D`, `T`, …), and for a rename `R<similarity><TAB>old path<TAB>new path` (copies: `C<similarity>…`). Without `--follow-renames` a file line counts as a change to the path after the commit (the new path of a rename), as in a `--name-only` log, so both formats give the same networks. Keep git log's default order (newest first) or use `--reverse`; the order is taken from the first and last commit times.

To weight ties by lines changed (`--weight-by lines`), make the log with line counts, file summaries and rename detection:

```
git log --pretty=format:"==%an;%ae;%ad==" --numstat --summary -M > myproject.IN
```

Each file line is then `added<TAB>deleted<TAB>path` (`-<TAB>-` for a binary file), and for a rename `old => new` or `dir/{old => new}/file`. The `--summary` lines after them (` rename … (100%)`, ` delete mode …`, ` create mode …`) are never taken as file names; they give each rename git's similarity, so `--follow-renames` works with this log exactly as with a `--name-status -M` log. Without `--summary`, a text file renamed with 0 lines added and deleted counts as a pure rename, other renames (binary ones included) are not followed, and copies (`-C`) look like renames. Without `--weight-by lines`, the line counts are ignored: the networks are the same as from a `--name-only` log. Trailers for `--co-authors` can be added to this format as well.

The affiliation is taken from the email domain, in lower case. Usually it is the label before the top-level domain (`us.ibm.com` gives `ibm`). If the domain has three or more parts and the second-to-last is `co`, `com`, `ac`, `edu`, `gov`, `net`, `org`, `ltd` or `plc`, the label before that is used (`company.co.uk` gives `company`).

## Output

All output files are written to the current working directory, unless `-o` gives a path.

| Network type (`-t`) | Default output file | Content |
|---|---|---|
| `inter_individual_graph_unweighted` (default) | `<log>.NetworkFile.graphML` | Undirected GraphML. Each node has the attributes `e-mail`, `color` and `affiliation`. |
| `inter_individual_graph_weighted` | `<log>.WeightedNetwork.graphML` | Undirected GraphML, laid out like the unweighted file (each node has `e-mail`, `color` and `affiliation`). Each edge also has a `weight` attribute. |
| `inter_individual_graph_temporal` | `<log>.temporal.graphml.zip` | A zip archive holding `<log>.temporal.graphml` (the archive's name without `.zip`), laid out like the unweighted file: numeric node IDs, each node with `e-mail`, `color` and `affiliation`. There is one edge per time-stamped co-edit, with its own ID (`e0`, `e1`, …) and a `time` attribute such as `2024-01-06T04:03:16-08:00`; with `--weight-by file-commits` or `lines`, also a `weight` attribute (the co-edit's weight). Valid under the GraphML schema. |
| `inter_individual_weighted_LOC_temporal`, `inter_individual_graph_weighted_SUM_LOC` | none | Not exported (see Options). |

Every run also writes an edge list next to the network file: `<log>.NetworkFile.edges.csv`, `<log>.WeightedNetwork.edges.csv` or `<log>.temporal.edges.csv` (with `-o x.graphML`: `x.edges.csv`). One row per pair of developers who co-edited at least one file, sorted by e-mail:

| Column | Content |
|---|---|
| `source`, `target` | The two developers' e-mail addresses (`source` sorts first). |
| `weight` | The `weight` of the weighted network: the number of time-stamped co-edits of the pair, or with `--weight-by file-commits` or `lines` the sum of their weights. |
| `first_ts`, `last_ts` | First and last co-edit, as in the log: ISO 8601 with the author's UTC offset, as in the temporal network (e.g. `2024-01-06T04:03:16-08:00`). |
| `first_ts_utc`, `last_ts_utc` | The same times converted to UTC (e.g. `2024-01-06T12:03:16+00:00`). |
| `coedits` | Number of time-stamped co-edits of the pair (equal to `weight` with the default `--weight-by commits`). |

First and last are chosen by the actual instant, not by the text. The rows are the same for every network type, since all three come from the same time-stamped co-edits. Before the column names, `#` lines record the tool, version, options and input hashes, the same as the network file (see [Version and options in every network file](../../README.md#version-and-options-in-every-network-file)).

Every run also writes `<output>.identities.csv`: one row per identity found in the commit headers (after `-fe`; bots are listed even with `--exclude-bots`), with `original_name`, `original_email` (as in the log), `name`, `email` (after `--mailmap`; `email` is the node), `commits` (as author), `co_authored` (commits with the identity in a `Co-authored-by` trailer; counted with `--co-authors` only, else 0), `possible_duplicate`, `bot` and `ai_agent`. Identities that only appear as co-authors are listed with `commits` 0. `bot` gives the rule that makes the identity a bot (see `--exclude-bots`), or is empty; `ai_agent` the AI agent family (see `--exclude-ai-agents`), or is empty. `possible_duplicate` suggests people to check, without merging them: `same_name` (the same name, ignoring case and spaces, with another e-mail) or `email_case` (another e-mail that differs only in case). Add the ones that are the same person to a mailmap.

With `--ignore-top-hotspot-files` or `--ignore-files-with-more-than-developers`, the ignored files are printed and listed in `<output>.ignored-files.csv` (next to the edge list): `file`, `developers` (the count) and `reason` (`top`, `more_than_max` or `top+more_than_max`), most developers first, after the same `#` metadata lines. The ignored files are removed from every commit, so no network type and no edge-list row uses them.

Every network file also records the scrapLog version, the options and the SHA-256 of the input files (the log and any `-fe`, `-ff` and `-a` file), as graph-level attributes `scraplog_tool`, `scraplog_version`, `scraplog_parameters` and `scraplog_inputs`. `-o`, `-s`, `-v` and `-d` are not recorded, so the same input gives the same bytes under any output name. See [Version and options in every network file](../../README.md#version-and-options-in-every-network-file).

`<log>` is the name of the file given with `-r`, without its folder and its last extension. For example, `test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN` gives `tensorFlowGitLog-first-trimester-2024.NetworkFile.graphML`.

The weighted network is derived from the temporal network. In the test log `tensorFlowGitLog-temporal-3-developers-6-commits-thee-files.IN`, the one developer pair with two time-stamped co-edits gets `weight` 2. With `--weight-by`, a pair's weight is the sum of the weights of its co-edits (see Options).

Other output:

- With `-s`, a Python pickle file with the parsed change log (see Options).
- `app.log` in the current directory. The logger writes it on every run (it may stay empty). It rotates at 10 MB.
- A processing summary on the console: lines and commit blocks read, skipped blocks, number of nodes and edges, number of unique affiliations, and similar affiliation strings. A table with the run time and the arguments is printed at exit.

Exit codes (`scraplog/exit_codes.py`), so that batch scripts can tell the cases apart:

| Code | Meaning |
|---|---|
| 0 | The network files were written. |
| 1 | An error: invalid options, unreadable input, failed export. |
| 2 | An invalid command line (argparse). |
| 3 | No network: the input leaves no commit with files after parsing and filtering (an empty log, every file filtered out, every author left out), or its commits give no co-edits. The message is "The input did not led to the creation of a valid network". |

## Options

| Option | Meaning | Default |
|---|---|---|
| `-h`, `--help` | Show the help message and exit. | |
| `--version` | Show the program name and the ScrapLogGit2Net version, then exit. | |
| `-l LOAD`, `--load LOAD` | Meant to load a change log saved with `-s`. Not implemented: the tool stops with the error "Loading a saved change log (-l) is not implemented yet" and exit code 1. | not set |
| `-r RAW`, `--raw RAW` | The raw Git log to process. Required. | none (required) |
| `-s SAVE`, `--save SAVE` | Also save the parsed change log to this file as a Python pickle. It holds a list of `((email, affiliation), [files], timestamp)` entries, after filtering. A missing parent folder is created. | not set |
| `-fe FILTER_EMAILS`, `--filter-emails FILTER_EMAILS` | Text file with one email per line. Commits by these emails are dropped while parsing, so these developers are absent from every network type. The summary reports how many commits were excluded. If the file cannot be read, the tool stops with an error. | not set |
| `-ff FILTER_FILES`, `--filter-files FILTER_FILES` | Text file with files to ignore, one per line. A line is an exact path as it appears in the log (`src/main.py`) or a wildcard pattern (`*.md`, `docs/*`). `*` also matches `/`, so `*.bzl` matches in every folder. Blank lines and lines starting with `#` are ignored. If the file cannot be read, the tool stops with an error. | not set |
| `-ie EXT [EXT ...]`, `--include-only-with-file-extensions EXT [EXT ...]` | Only keep files with these extensions, for example `-ie .py .cpp .cu`. A missing leading dot is added. | not set |
| `-xe EXT [EXT ...]`, `--exclude-all-with-file-extensions EXT [EXT ...]` | Skip files with these extensions, for example `-xe .json .html .php`. A missing leading dot is added. An extension given to both `-ie` and `-xe` stops the tool with a "Conflicting extension filters" error. | not set |
| `--exclude-agent-files` | Ignore files that exist because a project uses AI coding agents, before any network is built: `SKILL.md`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `copilot-instructions.md`, `.cursorrules` in any folder, and everything under `.claude/`, `.cursor/`, `.agents/`, `.codex/`, `.gemini/`, `.windsurf/`, `.opencode/` and `skills/` (case-insensitive; `scraplog/file_presets.py`). Ties through these files are a by-product of adopting agents. The number of file changes left out is printed. | off |
| `--exclude-hub-files` | Ignore project-wide files that many developers touch whatever they work on, by name: README, changelog, changes, history, contributing, license and authors files (with any extension); `*.lock`, `package-lock.json`, `pyproject.toml`, `setup.py`, `setup.cfg`, `requirements*.txt`; `.gitignore`, `.pre-commit-config.yaml`, `Makefile`, `Dockerfile`; everything under `.github/` (case-insensitive; `scraplog/file_presets.py`). Unlike the hotspot options, this does not count developers. | off |
| `--code-only` | Only process source-code files: 72 programming-language extensions (`.py`, `.ts`, `.go`, `.rs`, `.java`, `.c`, `.sh`, `.sql`, …; the list is `CODE_EXTENSIONS` in `scraplog/file_presets.py`). Documentation, data, configuration, markup and style sheets are left out, and so are files without an extension. Works like `-ie` with that list; with `-ie`, both lists are used. A log with no code file at all ends with exit code 3 (no network). | off |
| `-a AGGREGATE_EMAIL_PREFIXES`, `--aggregate-email-prefixes AGGREGATE_EMAIL_PREFIXES` | JSON file mapping the organization part of email domains to an organization name, for example `{"gmail": "google", "googlemail": "google"}`. A key must equal the organization part exactly (case-insensitive; subdomains are removed first, so `us.gmail.com` gives `gmail`), and the name is written in lower case. A missing file only gives a warning; invalid JSON stops the tool. | not set |
| `-t TYPE`, `--type-of-network TYPE` | Type of network: `inter_individual_graph_unweighted`, `inter_individual_graph_weighted`, `inter_individual_graph_temporal`, `inter_individual_weighted_LOC_temporal` or `inter_individual_graph_weighted_SUM_LOC`. The two LOC types are accepted but not exported: the run ends with an "Unknown network type" error and exit code 1, with or without `-o`. | `inter_individual_graph_unweighted` |
| `-tntr N`, `--temporal-network-time-resolution N` | Time resolution of the temporal network, in seconds. Only `1` is implemented. Any other value stops the tool with "Temporal network time resolution N is not implemented yet" and exit code 1. | `1` |
| `--coedit-window DURATION` | Only link two developers if the earlier one's latest change to the file is at most this long before the later one's commit (boundary included). A whole number with `s`, `m`, `h` or `d`, e.g. `30d`, `12h`, `90m`, `3600s`; a number alone means seconds. Applies to every network type. Zero, negative or other values stop the tool with "Invalid --coedit-window" and exit code 1. See [Planned network definitions](../planned-network-definitions.md#implemented-the-co-edit-window---coedit-window). | no limit |
| `--min-coedits N` | Only keep developer pairs with at least N time-stamped co-edits (the pair's weight), counted after `--coedit-window`. Pairs below the minimum are removed with all their co-edits; developers left without co-edits are not nodes. Applies to every network type. A value below 1 stops the tool with "Invalid --min-coedits" and exit code 1. See [Planned network definitions](../planned-network-definitions.md#implemented-a-minimum-number-of-co-edits---min-coedits). | 1 (every pair) |
| `--max-coedits N` | Only keep developer pairs with at most N time-stamped co-edits (the pair's weight), counted after `--coedit-window`. Pairs above it are removed with all their co-edits; developers left without co-edits are not nodes. Applies to every network type. A value below `--min-coedits` (or below 1) stops the tool with "Invalid --max-coedits" and exit code 1. | no limit |
| `--ignore-top-hotspot-files K` | Ignore the K files (0–20) changed by the most developers, before any network is built. A file's count is the number of distinct developers who changed it (after `-fe`, `-ff` and the extension filters); among files with equal counts, the alphabetically first paths are ignored first, so exactly K files are ignored. Other values stop the tool with exit code 1. | 0 (none) |
| `--ignore-files-with-more-than-developers N` | Ignore files changed by more than N developers, before any network is built. Can be combined with `--ignore-top-hotspot-files`; a file is ignored if either selects it. A value below 1 stops the tool with exit code 1. | no limit |
| `--weight-by {commits,file-commits,lines}` | The weight of a tie (see `scraplog/weights.py`). A co-edit is one developer pair at one commit time: the later developer's commit changes files the other changed before. `commits`: each co-edit weighs 1, so the weight is the number of co-edits, however many files they share. `file-commits`: each co-edit weighs the number of files shared in it. `lines`: each co-edit weighs the lines added + deleted in those shared files by the later commit; a file change with no countable lines (a binary file, or a rename or mode change with 0 lines) counts as 1. With `--co-authors`, the author and co-authors of a commit share its lines. `lines` needs a `--numstat` log (see Input); with a log without line counts the tool stops with "the log has no --numstat lines" and exit code 1. The pairs are the same for every value; only the weights differ. `--min-coedits` and `--max-coedits` still count co-edits. The temporal network's edges get a `weight` attribute (except with `commits`), and the edge list's `weight` column is the sum. | `commits` |
| `--co-authors` | Credit the co-authors of `Co-authored-by` trailers (see Input) with every file of the commit, at the commit time, like its author: they are linked to the earlier and later editors of those files and to the author and the other co-authors of the commit. As between commits, a pair gets one co-edit per commit time, however many files they share. `--mailmap`, `-fe` and `--exclude-bots` apply to each person; if the author is left out (e.g. a bot), the co-authors keep the commit. A person named twice in a commit counts once. With a log without trailers, a warning is printed and the networks are unchanged. | off |
| `--follow-renames` | Treat a file that was renamed or moved without changes (`R100` in a `--name-status -M` log, see Input) as one file, named by its latest path, so developers who changed it before and after the move co-edit it. Renames with any change to the content (`R099` and below) and copies are not followed: the new path is a new file. Renames and deletions are taken from every commit, including commits left out by `-fe` or `--exclude-bots`. A path used again after its file was moved away by a followed rename is a new file; a path that was deleted (or left by a rename that is not followed) and used again is the same file as before, as without `--follow-renames`. `-ff`, `-ie` and `-xe` match the path as written in each commit; hotspot options and `<output>.ignored-files.csv` use the latest path. Every rename in the log is listed in `<output>.renames.csv` (`commit_time`, `old_path`, `new_path`, `similarity`, `followed`). Also works with a `--numstat --summary -M` log (see Input). With a `--name-only` log there is nothing to follow: a warning is printed and the networks are unchanged. | off |
| `--exclude-bots` | Leave out commits by bots before the networks are built, as `-fe` does. Bots are detected on every run and listed in the console and in the `bot` column of `<output>.identities.csv`; this option only excludes them. With `--mailmap`, the original and the mapped identity are both checked. Built-in rules (case-insensitive; a GitHub id prefix such as `12345+` is ignored): `[bot]` in the name or e-mail; the name or e-mail local part is a known bot account (dependabot, renovate, github-actions, greenkeeper, pre-commit-ci, …); it ends in `bot` or `robot` after a space, `-`, `_` or `.` (so `Talbot` is not a bot); or the e-mail is a known automated or shared account (`gardener@tensorflow.org`, TensorFlow's import account for Google-internal commits; `noreply@github.com`). GitHub `noreply` addresses of people are not bots. The full list is in `scraplog/bots.py`. | off |
| `--bots FILE` | More bot accounts, one per line: an e-mail (exact, case-insensitive) or `re:<regex>` (a Python regular expression searched, case-insensitive, in `Name <e-mail>`); lines starting with `#` are comments. Used for the `bot` column and `--exclude-bots`. A line that is neither stops the tool with exit code 1. Its SHA-256 is recorded in `scraplog_inputs`. | none |
| `--exclude-ai-agents` | Leave out AI coding agents before the networks are built, as `-fe` does: their commits as authors and, with `--co-authors`, their credit as co-authors. Agents are detected on every run by name and e-mail (13 families: Claude, Copilot, Cursor, Codex, Devin, Jules, Gemini, Aider, OpenHands, Amp, opencode, Windsurf, Kiro; rules in `scraplog/ai_agents.py`) and listed in the console and in the `ai_agent` column of `<output>.identities.csv`. With `--mailmap`, the original and the mapped identity are both checked. Cannot be combined with `--ai-agent-nodes` (exit code 1). | off |
| `--ai-agent-nodes` | Count each AI agent family as one developer: every identity of the family (e.g. `claude[bot]` and `Claude Opus 4.7 <noreply@anthropic.com>`) becomes the node `<family>@ai-agent`, with the affiliation `ai-agent`. Agents are then kept even with `--exclude-bots`, which still drops the other bots. Agents named in trailers count only with `--co-authors`. In `<output>.identities.csv`, `name` and `email` show the family's node. | off |
| `--keep-malformed-emails` | Keep commits whose author e-mail cannot be parsed: no `@`, or nothing before or after it (`name`, `@name`, `name@`). The e-mail as written is the developer's node, with the affiliation `unknown_by_ScrapLog`. Without it, such commits are left out with a warning and counted as validation errors. | off |
| `--mailmap FILE` | Merge identities with a file in Git's `.mailmap` format (see `git help gitmailmap`), e.g. `Alice <alice@work.com> <alice@home.org>`. Applied to every commit right after parsing, with Git's rules (names and e-mails matched without regard to case; an entry for a name and e-mail wins over one for the e-mail alone). The mapped e-mail is the developer's node and gives the affiliation. `-fe` removes a commit if its original or its mapped e-mail is listed. A file that cannot be read or has a malformed line stops the tool with exit code 1. | none |
| `-o OUTPUT_FILE`, `--output-file OUTPUT_FILE` | Write the network to this file name instead of the default name. The name is used as given; no extension is added. For the unweighted and weighted types it must end in `.graphml` (in any case); otherwise the tool stops with "outfilename must finish with .graphml extension", writes no file and exits with code 1. For the temporal type the file is a zip archive whatever its name. | see Output |
| `-v`, `--verbose` | Verbosity. `-v` gives verbose output; `-vv` gives very verbose output. `-vvv` (or more) turns on neither mode, so it prints as much as no `-v`. | off |
| `-d`, `--debug` | Debug mode. The tool stops after each step and asks on the terminal whether to inspect the processing state and whether to continue. Answering no to "continue" ends the run. Do not use it in scripts. | off |
| `-st`, `--strict` | Strict validation. The only check it affects is a block that does not start with a `==` header (text before the first header). With `-st` this raises a `ValueError`; without it, the tool prints a warning and then stops anyway. Both cases end with exit code 1. | off |

## Examples

Build the default unweighted network from the TensorFlow log (January to March 2024). This writes `tensorFlowGitLog-first-trimester-2024.NetworkFile.graphML` (256 nodes, 3363 edges) to the current directory:

```
./scrapLog.py -r test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN
```

Build a weighted network from Python files only. This writes `tensorFlowGitLog-first-trimester-2024.WeightedNetwork.graphML` (61 nodes, 229 edges):

```
./scrapLog.py -r test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN -t inter_individual_graph_weighted -ie .py
```

Ignore bot emails and Bazel build files, and choose the output file name. This writes `filtered.graphML` (223 nodes, 1990 edges) and reports 1432 commits excluded by the email filter:

```
./scrapLog.py -r test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN -fe test-configurations/TensorFlow/TensorFlowBots.txt -ff test-configurations/TensorFlow/TensorFlowIgnoreBuildFiles.txt -o filtered.graphML
```

Build a temporal network from a small test log. This writes `tensorFlowGitLog-temporal-3-developers-6-commits-thee-files.temporal.graphml.zip`:

```
./scrapLog.py -r test-data/TensorFlow/tensorFlowGitLog-temporal-3-developers-6-commits-thee-files.IN -t inter_individual_graph_temporal
```

## Notes and limitations

- Only developers with at least one co-edit become nodes. A developer whose files nobody else edited is not in the network.
- With the default unweighted type, a log with no co-edits prints "FATAL ERROR: The input did not led to the creation of a valid network", writes no file and exits with code 1 (for example with `test-data/TensorFlow/tensorFlowGitLog-3-commits-0-edges.IN`).
- With the weighted type, a log with no co-edits prints "FATAL ERROR: Network have less than two nodes !", writes no file and exits with code 1.
- With `-fe`, the tool prints the tip "The filtering based on only happen when creating the graphml network output file." In fact the commits are dropped while parsing, for every network type.
- `-l` is not implemented, `-tntr` only accepts `1`, and the two LOC network types are not exported.
- `-d` waits for answers on standard input.
- The tool writes `app.log` to the current directory.

[Back to the README](../../README.md#executable-toolsscripts)
