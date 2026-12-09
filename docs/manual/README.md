# ScrapLogGit2Net User Manual

**[scraplog-manual.pdf](scraplog-manual.pdf)**: the user manual for ScrapLogGit2Net v1.3-Dão. It covers installation, the data model, a quick start, every option of the eleven commands, worked examples with figures, how to read the outputs (with literature), troubleshooting, and how to cite the software.

Every example was run on a small synthetic project, "Lumen", and every network was checked against an independent calculation (43 of 43 scenarios agree). Passages marked *Fixed after v1.3-Dão* describe behaviour corrected in the repository after that release.

## Contents of this folder

| Path | What it is |
|---|---|
| `scraplog-manual.tex` | LaTeX source of the manual (edit this) |
| `references.bib` | References; every DOI was checked against Crossref |
| `figures/` | Figures (vector PDF), drawn by `examples/scripts/figs.py` |
| `examples/logs/` | The synthetic Lumen logs used in every example (fictional `.example` addresses) |
| `examples/cfg/` | Configuration files for the options (bots, ignored files, mailmap, aggregation) and two small test logs |
| `examples/scripts/make_synth_repo.sh` | Rebuilds the Lumen repository and writes its logs |
| `examples/scripts/verify_all.py` | Runs 43 scenarios through `scrapLog` and compares each network with an independent calculation |
| `examples/scripts/figs.py` | Draws `figures/` from the runs of `verify_all.py` |
| `Makefile` | Builds the PDF |

## Build the PDF

You need TeX Live or MacTeX (LuaLaTeX, latexmk, BibTeX) and the IBM Plex fonts. TeX Live and MacTeX include them (package `plex`); otherwise install IBM Plex Sans and IBM Plex Mono as system fonts. Without them the manual falls back to Latin Modern.

```
make -C docs/manual                  # LuaLaTeX (default)
make -C docs/manual ENGINE=xelatex   # XeLaTeX, if the fonts are installed as system fonts
make -C docs/manual clean            # remove the build files
```

## Rebuild the examples and figures

From the repository root, with ScrapLogGit2Net installed (`pip install -e .`):

```
bash docs/manual/examples/scripts/make_synth_repo.sh /tmp/lumen     # rebuild the repository and its logs
python3 docs/manual/examples/scripts/verify_all.py --out lumen-out  # 43 scenarios, independent check
python3 docs/manual/examples/scripts/figs.py --runs lumen-out       # redraw figures/
```

`verify_all.py` exits with code 1 if any scenario disagrees. `make_synth_repo.sh` writes the same logs as those in `examples/logs/`, and `figs.py` writes the same figure files on every run.
