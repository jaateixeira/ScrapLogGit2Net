# Changelog

## Unreleased

No change to the networks themselves: the same log gives the same developers, ties, weights and times as v1.3-Dão (checked on the 43 scenarios of the manual). For scripts: `solo-contributors` now analyses the whole log and identifies developers by e-mail by default; `--preset pytorch-foundation --by-name-and-email` gives the v1.3-Dão numbers (see Changes).

### Changes

- **`solo-contributors` periods are options.** The pre/washout/post windows of the PyTorch Foundation study were fixed in the code, so other projects got "no commits in window". By default the tool now reports the whole log as one period, `all`. `--period NAME=START..END` (repeatable; UTC days, both included; either end may be left open) sets your own periods, which may overlap: a commit counts in every period that contains it. `--preset pytorch-foundation` gives the former windows. Bad periods stop with exit code 1.
- **`solo-contributors` identifies developers by e-mail**, like the nodes of scrapLog's networks, so its visible developers line up with the network. `--by-name-and-email` gives the former `Name <email>` identity; `--by-email` is still accepted. With both options the v1.3-Dão output comes back byte for byte (checked on the TensorFlow test log and the manual's Lumen log).

### Documentation

- **User manual** in `docs/manual/` (LaTeX source, IBM Plex fonts, PDF): installation, data model, quick start, every option of the eleven commands, worked examples on a synthetic project with figures, reading the outputs with literature, troubleshooting, and how to cite. The synthetic logs and the scripts that rebuild the examples, check every network independently and draw the figures are in `docs/manual/examples/`.

### Fixes

- **Console statistics of temporal networks:** the row "Unique Edges (Pairs)" counted time-stamped edges and printed them as a list (`[45]` for a network of 32 pairs). The table now has two rows, "Time-stamped Edges" and "Distinct Pairs".
- **Bracketed text in console tables:** the bot, AI-agent and hotspot tables hid `[bot]` and other bracketed text (e.g. `pages/[slug].tsx`), which Rich read as markup. It is now shown as written.
- **`-d` help text** said "Enable debug output"; it now says that debug mode asks y/n questions after each step and should not be used in scripts.
- **`scrap-repo-repositories-logs`** crashed with `IndexError` on a repository without remote branches. It now says so and exits with code 1.
- **`compare-nofi-sets` and `compare-nofi-metrics`** drew networks whose file names were equal (or became equal when shortened) as one bar on top of the other. Clashing names now get their parent folders, and shortened names that still clash are numbered.
- **Citation of the 2015 JISA article:** `CITATION.cff`, the README and two docs gave pages 1-27; Crossref records it as volume 6, issue 1, article 14.

### Tests

- 640 unit tests.

## v1.3-Dão (2026-12-04)

No change to the networks themselves: a log that v1.2-colares processed completely gives the same developers, ties, weights and times. For scripts: a temporal run without co-edits now ends with exit code 3 and writes no network files, and logs or options that were silently accepted or crashed now stop with exit code 1 (see Fixes).

### Fixes

- **Commit dates not in git's default format** (e.g. a log made with `--date=iso`) crashed with `TypeError: object of type 'NoneType' has no len()`, and headers with `--date=iso-strict` dates were skipped. scrapLog now stops with exit code 1, naming the header and the expected format. Errors while building the temporal network are raised instead of being treated as "no data". Logs with default dates give the same networks.
- **Unexpected errors while processing a commit** skipped the commit and let the run succeed, with data missing from the network. scrapLog now stops with exit code 1, naming the commit. Headers that cannot be read (e.g. malformed e-mails) are still left out and counted.
- **Processing summary:** "Successfully processed blocks" counted commits excluded with `--exclude-ai-agents`. Processed commits are now counted directly, and the excluded AI-agent commits have their own line. Networks are unchanged.
- **Temporal runs without co-edits** ended with exit code 0, wrote files for an empty network and stopped in the middle of the processing summary. They now exit with code 3 ("no network") and write no network files, like weighted and unweighted runs. For scripts: handle exit code 3 for temporal runs too.
- **A missing `-a` config file** gave a warning, built the network and then crashed with a `FileNotFoundError` traceback. scrapLog now stops at once with exit code 1, naming the file.

### Performance

- scrapLog reads the log line by line instead of loading it whole, which lowers peak memory while parsing (536 MB to 412 MB for a 65 MB log). The parsed commits and the networks are still held in memory. Networks are unchanged.

### Tests

- 603 unit tests.

## v1.2-colares (2026-11-29)

No change to the networks themselves: the same log gives the same developers, ties, weights and times as v1.1-borba. Every new option is off by default. For scripts: a log that gives no network now ends with exit code 3, not 0 (see Fixes), and `<output>.identities.csv` has a new last column, `ai_agent`. The files differ: every network file records the version and options, the temporal file has the layout of the other two types, and an edge-list CSV is written next to each network.

### Fixes

- **No crash when no commit is left.** An empty log, or one whose files are all filtered out (e.g. `-ie .py` on a log without Python files) or whose authors are all left out, crashed with `TypeError: object of type 'NoneType' has no len()`. scrapLog now stops with "The input did not led to the creation of a valid network".
- **Exit code 3 for "no network".** A log that gives no network (no commit left, or no co-edits) now exits with code 3 (`EXIT_NO_NETWORK`, `scraplog/exit_codes.py`), so batch scripts can tell it from a success and from an error. v1.1-borba ended such runs with exit code 0; other errors now exit with 1.
- **E-mails such as `@name` or `name@`** got no affiliation, and the export of the whole network failed. Their commits are now left out with a warning, like e-mails without `@`. The new **`--keep-malformed-emails`** keeps all such commits: the e-mail as written is the node, with the affiliation `unknown_by_ScrapLog`.

- `scrapLog.py` writes the unweighted network once. It wrote the same file twice; the content is unchanged.
- **Repeatable figures.** The nofi and nofo visualizers color organizations that are not in the color map by name instead of at random, and the nofi visualizer's spring layout uses a fixed seed. The same input gives byte-identical PNG and PDF files. Organization colors differ from figures made with v1.1-borba. Two organizations can get similar colors; use a color map (`-c`) to choose them.
- `deanonymize_github_users.py` creates its HTTP cache when processing starts, next to the output file, instead of in the current directory on import (even for `--help`). On a rate limit it waits until the reset time GitHub sends, at most 3 times, then stops with exit code 1, instead of sleeping one hour at a time without limit. Cached responses no longer expire after one hour, so a rerun reuses them; delete the cache file or use `--no-cache` to fetch fresh data.
- The reports, the visualizers and the transformer show their current names in usage lines, banners and help (they showed old names such as `formatAndReportGraphML`).
- No hard-coded `/home/apolinex` paths: `compile_all_git_logs_across_branches.sh` finds its log script next to itself, and the AGL study's `config.cfg` uses paths relative to the repository. `run_scrap_log-4_list_of_IN_files.sh` reads the `scrapLogpath` key it could never find before.
- Acceptance scripts call the nofi visualizer by its current name. The color map used by `test-nofo-viz.sh` and the AGL study (`business_firm_color_dictionary_json/firm_color_dict.json`) comes from its own repository, cloned by `dependencies.sh`; the folder is ignored by git, and `test-nofo-viz.sh` says how to get the map if it is missing.
- The README example of a GitHub noreply address uses GitHub's octocat account instead of a real developer's e-mail address.
- The nofi visualizer works without Tk (tkinter) when the input file is given, `--help` included. It imported Tk at start-up and failed before parsing any option. Tk is needed only for the file dialog; without it the tool says so and exits with code 1.
- Nodes with no edges are visible with `-ns centrality-score` (the default) in both visualizers. Their centrality is 0, so they were drawn with size 0. Node sizes now have a minimum of 10; nodes with larger sizes are drawn as before.
- **The temporal network is valid GraphML.** networkx-temporal wrote e-mails as node IDs (`@` is not allowed in a GraphML ID) and repeated edge IDs. The temporal file is now laid out like the other two types: numeric node IDs in e-mail order, each node with `e-mail`, `color` and `affiliation` (the affiliation is new for this type), and edge IDs `e0`, `e1`, … with each edge's `time`. Nodes, co-edits and times are unchanged, but scripts that read the e-mail from the node ID must read the `e-mail` attribute instead.
- Run metadata in GraphML written by networkx with lxml installed: networkx then uses its lxml writer, which puts `<graph>` on the line of `<graphml ...>` when the graph has no attributes, and the metadata keys were inserted before `<graphml>`, giving invalid XML. They now go right before `<graph>`. Files written without lxml are unchanged.
- nofi visualizer, `-a`: affiliations are matched to the alias keys without regard to case. `configparser` lower-cases the keys, so an affiliation with capitals (e.g. `NVIDIA`) never matched. This changes figures and `-s` output, not scrapLog's networks.

### New

- **Whole-network measures** (`scraplog/analysis/network_measures.py`, and in the nofi report's "Graph Statistics" table and Excel sheet): transitivity and Freeman degree centralization; for weighted networks also mean strength, mean tie weight, strength centralization (Freeman's formula on strengths, 1 for a star) and Opsahl and Panzarasa's weighted transitivity (arithmetic mean of the two tie weights of each triplet). Checked against a brute-force computation and against an independent implementation on 300 real networks.
- **AI coding agents** (scrapLog): detected on every run by name and e-mail (13 families, `scraplog/ai_agents.py`) and listed in the console and in a new `ai_agent` column of `<output>.identities.csv` (the last column). `--exclude-ai-agents` leaves them out as authors and co-authors; `--ai-agent-nodes` counts each family as one node `<family>@ai-agent`, kept even with `--exclude-bots`. Both off by default, so networks are unchanged.
- **File presets** (scrapLog): `--exclude-agent-files` ignores files that exist because a project uses AI coding agents (`SKILL.md`, `CLAUDE.md`, `AGENTS.md`, `GEMINI.md`, `copilot-instructions.md`, `.cursorrules`, and the folders `.claude/`, `.cursor/`, `.agents/`, `.codex/`, `.gemini/`, `.windsurf/`, `.opencode/`, `skills/`); `--exclude-hub-files` ignores project-wide files by name (README, changelog, license, lock and packaging files, `.gitignore`, `Makefile`, `Dockerfile`, `.github/`); `--code-only` keeps only source-code files (72 programming-language extensions). The lists are in `scraplog/file_presets.py`. All off by default.
- **`--weight-by {commits,file-commits,lines}`** (scrapLog): the weight of a tie. `commits` (the default, unchanged): the number of co-edits (one per developer pair and commit time). `file-commits`: the files shared in each co-edit. `lines`: the lines added + deleted in the shared files by the later commit, from a `git log --numstat --summary -M` log (at least 1 per file: binary files and pure renames count 1). The pairs are the same for every value; `--min-coedits`/`--max-coedits` still count co-edits. With `file-commits` or `lines`, temporal-network edges get a `weight` attribute.
- **`--numstat` logs** (scrapLog): file lines `added<TAB>deleted<TAB>path` (also `old => new` and `dir/{old => new}/file` renames) and `--summary` lines are read; without `--weight-by lines` such a log gives the same networks as a `--name-only` log, and with `--summary` `--follow-renames` follows the same renames as with `--name-status -M`.
- **Edge-list `coedits` column** (scrapLog): the number of time-stamped co-edits of the pair, added at the end; `weight` is now the weighted network's weight (the same as `coedits` with the default `--weight-by commits`).
- **`--co-authors`** (scrapLog): with a log that carries `Co-authored-by` trailers (`--pretty=format:"==%an;%ae;%ad==%n%(trailers:key=Co-authored-by,unfold)"`), each co-author is credited with every file of the commit, like its author, and linked to the author (one co-edit per pair and commit time, as between commits). `--mailmap`, `-fe` and `--exclude-bots` apply to each person. Off by default; trailer lines are never taken as file names, so logs with trailers give the same networks as logs without. `<output>.identities.csv` has a new `co_authored` column.
- **`--follow-renames`** (scrapLog): with a log made with `--name-status -M`, a file renamed or moved without changes (`R100`) is one file under its latest path, so developers who changed it before and after the move co-edit it. Renames with changes and copies are not followed; a path used again after a move is a new file. Every rename is listed in `<output>.renames.csv`. Off by default; recorded in `scraplog_parameters`. `--name-status` logs are now also read correctly without the option (the status was taken as part of the file name), giving the same networks as `--name-only` logs.
- **Bot detection and `--exclude-bots`** (scrapLog): bots are detected on every run by documented built-in rules (`[bot]`, known bot names such as dependabot or renovate, names ending in `bot`/`robot`, known automated or shared accounts such as `gardener@tensorflow.org`) plus an optional `--bots FILE` (e-mails or `re:` regular expressions), and listed in the console and in a new `bot` column of `<output>.identities.csv`. `--exclude-bots` drops their commits before the networks are built; off by default, so default networks are unchanged. Both options are recorded in `scraplog_parameters`, the bots file in `scraplog_inputs`.
- **Identity merging with `--mailmap FILE`** (scrapLog): Git's `.mailmap` format and rules; the mapped e-mail is the developer's node and gives the affiliation, and `-fe` matches the original or the mapped e-mail. Every run writes `<output>.identities.csv` (each identity, its mapping, commits, and possible duplicates to check; nothing is merged automatically). The mailmap's SHA-256 is recorded in `scraplog_inputs`.
- **Ignoring hotspot files** (scrapLog): `--ignore-top-hotspot-files K` (the K files, 0–20, changed by the most developers; ties by path) and `--ignore-files-with-more-than-developers N`. The files are removed from every commit before the networks are built and listed in `<output>.ignored-files.csv`; both options are recorded in `scraplog_parameters`.
- **`--max-coedits N`** (scrapLog): the upper bound to `--min-coedits`: developer pairs with more than N co-edits (counted after `--coedit-window`) are removed with all their co-edits, e.g. bots or very heavy pairs. No limit by default; recorded in `scraplog_parameters`.
- **`--min-coedits N`** (scrapLog): keep only developer pairs with at least N time-stamped co-edits, counted after `--coedit-window`; pairs below it are removed with all their co-edits. Default 1 (as before); recorded in `scraplog_parameters`.
- **`--coedit-window`** (scrapLog): an optional time window in the edge definition. A developer is linked to another only if that developer's latest change to the same file is at most the window earlier (e.g. `--coedit-window 30d`). Without it, networks are as before; the option is recorded in each file's `scraplog_parameters` (as `null` when not given, so files differ from earlier runs in that line only).
- **Edge-list CSV**: next to every network file, scrapLog writes `<output>.edges.csv` with `source`, `target` (e-mails), `weight` (number of time-stamped co-edits, as in the weighted network), `first_ts`, `last_ts` (as in the log) and `first_ts_utc`, `last_ts_utc`. Rows are sorted; the network files are unchanged. `#` lines before the column names record the tool, version, options and input hashes; read with `pandas.read_csv(f, comment="#")` or R `read.csv(f, comment.char = "#")`.
- **Every network file records its version, options and inputs**: graph-level GraphML attributes `scraplog_tool`, `scraplog_version`, `scraplog_parameters` and `scraplog_inputs` (SHA-256 of each input file), from scrapLog (all network types), the transformer and the deanonymizer. Nodes, edges and their attributes are unchanged, and the files stay byte-identical for the same input and options. Scripts that compare whole files with files made by v1.1-borba will see the new lines.
- `--version` in every tool. The version is set once, in `scraplog/_version.py`.
- nofo visualizer: `-nc gray-color-to-others-not-in-topn-filter` is implemented (it colored every node gray and logged an error): the N most central organizations keep their color (N from `-tf`, default 10), the rest are gray.
- `--seed` in both visualizers: seed for the spring layout (default 42).
- `deanonymize_github_users.py`: `--cache-file`, `--no-cache` and `--no-wait`.

### Development

- 583 unit tests. The GraphML schema checks fail instead of skipping when `xmllint` is missing, and the unit-test workflow installs it. `test-nofi-2-nofo-transformer.sh` exits with code 1 when a case fails (it exited 0), as the other acceptance scripts already did. The skipped ones (6, now 3) specify planned network definitions, now written down with their open questions in `docs/planned-network-definitions.md`. Tk (tkinter), needed by the nofi visualizer's file dialog, is listed with the system packages in `requirements.txt` and the README.
- The transformer acceptance suite (`test-nofi-2-nofo-transformer.sh`) runs again, in CI too: it validates against a local copy of the GraphML 1.0 schema (`tests/acceptance-test-scripts/graphml-schema/`), because graphml.graphdrawing.org is out of service.

## v1.1-borba (2026-11-10)

### Changes that affect research results

Networks built with v1.0 may differ from networks built with this release in these cases. Rebuild them if they are used in an analysis.

- **`-fe` (filter e-mails) applies to every network type.** In v1.0 the filtered developers stayed in weighted and temporal networks.
- **`-a` (aggregate e-mail domains) works.** In v1.0 a matching key returned the domain unchanged, so `-a` had no effect. Keys now match the organization part of the domain exactly (case-insensitive) and the configured name is used, in lower case.
- **Weighted networks carry affiliations.** Weighted output now has the same layout as unweighted output (numeric node IDs; `e-mail`, `color` and `affiliation` attributes) plus a `weight` on each edge. Nodes, edges and weights are unchanged. The nofi-to-nofo transformer now accepts weighted files.
- **Deterministic output.** The same log gives byte-identical GraphML from scrapLog and from the nofi-to-nofo transformer.

### Fixes

- `deanonymize_github_users.py` no longer prints the GitHub token, and writes the resolved address to `e-mail` (it wrote a separate `email` attribute).
- The nofo reporter works on networks of organizations (organization names, `-f`, `-t`, weighted degree).
- The nofi report shows e-mails (it read `email` instead of `e-mail`).
- An empty graph after filtering stops with a clear error in the nofi visualizer and the nofi report.
- `&`, `<` and `>` in e-mails no longer produce invalid GraphML.
- Fatal errors exit with code 1 instead of 0.
- `-tntr` other than 1 and `-l` stop with an error instead of being ignored; `-s` works with plain file names.
- The transformer accepts `.graphml` in any case for input and `-o`.
- `solo_contributors.py` no longer crashes (missing `--list-developers`).
- Error paths work outside PyCharm.

### New

- `-ff` / `--filter-files`: ignore files by path or wildcard pattern (e.g. `*.md`).
- nofi visualizer: legend locations `upper_left`, `center_left`, `lower_left`; legend type `top10+others`.
- `compare-two-nofi-GraphML-metrics.py --verbose` prints node and edge counts per file.
- A page per tool in `docs/tools/`.

### Removed

- Options that had no effect: `-g` (nofi visualizer), `-lt top10+1`, `-c` (both reports), `--years`, `--output-dir` and `--dry-run` (batch miner).
- Research datasets are no longer in the repository; they are archived on Zenodo (see the README).

### Development

- Code organized as the `scraplog` package; the old script names still work. Python 3.12 or later.
- 269 unit tests and acceptance tests, including the synthetic example of the MSR 2027 paper, run on GitHub Actions. The acceptance tests check for `xmllint` and `unzip` first.

## v1.0-alvarinho (2026-11-04)

First archived release: <https://doi.org/10.5281/zenodo.23964330>.
