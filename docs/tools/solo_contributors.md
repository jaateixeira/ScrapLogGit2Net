# solo_contributors.py

`solo_contributors.py` reads a raw Git log and counts, for the whole log or per period, the developers who only touched files that no other developer touched in that period. These developers have no co-edit, so they do not appear in a co-editing network built by `scrapLog.py`. Use it to see how many developers a co-editing network leaves out.

## Run it

From the repository root:

```
./solo_contributors.py --log <raw git log> [options]
```

After `pip install -e .` the same tool is available as the console command `solo-contributors`:

```
solo-contributors --log <raw git log> [options]
```

## Input

The same raw Git log that `scrapLog.py` reads, made with `git log --pretty=format:"==%an;%ae;%ad==" --name-only`:

```
==Name;email;timestamp==
path/to/file1
path/to/file2
==Name2;email2;timestamp==
...
```

- A header line must match `==name;email;timestamp==`. Every other non-blank line after a header is a file of that commit. Lines before the first header are ignored.
- The timestamp is read as an email-style date (the Git default `Thu Mar 28 04:29:52 2024 -0700`) or as `%Y-%m-%d %H:%M:%S %z`.
- A developer is the lower-case email, like a node of a `scrapLog.py` network. With `--by-name-and-email`, a developer is `Name <email>` (the default up to v1.3-Dão), so one address used under two names counts twice.
- The file is read as UTF-8; invalid bytes are replaced.

## Periods

By default the tool analyses the whole log as one period, called `all`; commits whose timestamp cannot be read are included.

To analyse periods instead, give each with `--period NAME=START..END`, as many times as needed. START and END are dates (`YYYY-MM-DD`) in UTC, and both days are included: `pre=2019-09-01..2022-08-31` runs from 1 September 2019 00:00:00 UTC to 31 August 2022 23:59:59 UTC. Leave out START or END for an open end (`post=2023-02-01..`, `early=..2020-12-31`). Periods may overlap: a commit counts in every period that contains it, so rolling or nested windows work. Periods are reported in the order given. A commit whose timestamp cannot be read counts in no period. Commit times are author dates as `git log` prints them, compared in UTC.

`--preset pytorch-foundation` gives the three periods of the study of PyTorch moving to the PyTorch Foundation (fixed in the code up to v1.3-Dão):

| Period | From | To |
|---|---|---|
| `pre` | 2019-09-01 | 2022-08-31 |
| `washout` | 2022-09-01 | 2023-01-31 |
| `post` | 2023-02-01 | 2026-01-31 |

`--period` and `--preset` cannot be combined. A malformed period, an impossible date, START after END, a name given twice, or both options together stop the tool with "ERROR: ..." and exit code 1.

## Output

A summary on standard output. For each period it shows:

- developers in total, split into collaborative (visible: touched at least one co-edited file) and solo-only (invisible: touched only files nobody else touched);
- files in total, split into co-edited (more than one developer) and solo-edited (exactly one developer).

A period without commits shows "no commits in window". In the summary CSV, `period_start` and `period_end` are the dates given (empty for an open end). The project label is `--project`, or the log file name without its extension.

Optionally, it also prints the solo-only developers of each period (`--list-developers`) and every solo-edited file with its developer (`--list-files`), and writes two CSV files (`--csv`) next to the log file: `<log>_solo_summary.csv` and `<log>_solo_files.csv`, where `<log>` is the log file name without its extension.

## Options

| Option | Meaning | Default |
|---|---|---|
| `-h`, `--help` | Show the help message and exit. | |
| `--version` | Show the program name and the ScrapLogGit2Net version, then exit. | |
| `--log LOG` | The raw Git log to read. Required. If no commit is parsed, the tool prints "ERROR: no commits parsed from LOG" and exits with code 1. | none (required) |
| `--project PROJECT` | Project label printed in the summary and written to the CSV files. | the log file name without its extension |
| `--period NAME=START..END` | A period to analyse (see [Periods](#periods)). Repeat for several periods. | the whole log, as period `all` |
| `--preset NAME` | A named set of periods. `pytorch-foundation`: `pre`, `washout`, `post` (see [Periods](#periods)). | none |
| `--by-email` | Identify developers by lower-case email, like the nodes of a `scrapLog.py` network. Kept for old scripts. | on |
| `--by-name-and-email` | Identify developers as `Name <email>` (the default up to v1.3-Dão). Cannot be combined with `--by-email`. | off |
| `--list-developers` | Print the solo-only developers of each period. | off |
| `--list-files` | Print every solo-edited file with its developer, per period. | off |
| `--csv` | Write `<log>_solo_summary.csv` and `<log>_solo_files.csv` in the folder of the log file. | off |

## Examples

Count solo-only developers in the TensorFlow log (January to March 2024). The whole log has 279 developers, of whom 256 are collaborative and 23 are solo-only, and 8467 files, of which 5151 are solo-edited:

```
./solo_contributors.py --log test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN --project TensorFlow
```

The same log in three periods. The numbers of v1.3-Dão come back with the preset and the former identity: in the `post` period 279 developers (23 solo-only) and 8466 files (5151 solo-edited). Two commits in this log carry author dates from 2021 and 2022, so they fall in `pre` and `washout`, not in `post`:

```
./solo_contributors.py --log test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN --project TensorFlow \
    --preset pytorch-foundation --by-name-and-email
```

Your own periods, here one per month, with an open end for the last:

```
./solo_contributors.py --log test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN \
    --period jan=2024-01-01..2024-01-31 --period feb=2024-02-01..2024-02-29 --period mar-on=2024-03-01..
```

On a small test log where no file is co-edited (3 developers, all solo-only):

```
./solo_contributors.py --log test-data/TensorFlow/tensorFlowGitLog-3-commits-0-edges.IN
```

List the solo-only developers and solo-edited files of each period, and write the two CSV files next to the log (`test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024_solo_summary.csv` and `..._solo_files.csv`):

```
./solo_contributors.py --log test-data/TensorFlow/tensorFlowGitLog-first-trimester-2024.IN --project TensorFlow --list-developers --list-files --csv
```

## Notes and limitations

- The counts are per period. A developer can be solo-only in one period and collaborative in another.
- The developers and files are those of the raw log. `scrapLog.py` options that change the network (`--exclude-bots`, `-fe`, `-ff`, `--mailmap`, `--coedit-window`, ...) are not applied, so the visible developers equal the network's nodes only for a `scrapLog.py` run without them, on a log whose addresses are all well formed (`scrapLog.py` leaves out commits with malformed addresses unless `--keep-malformed-emails` is given).
- Developers are not filtered: bots and other emails count like everyone else. There is no equivalent of the `-fe` or `-ff` filters of `scrapLog.py`.
- With `--csv`, the CSV files are written next to the log file, not in the current directory.

[Back to the README](../../README.md#executable-toolsscripts)
