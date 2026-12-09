"""Draw the figures of the ScrapLogGit2Net manual from the runs made by verify_all.py.

Usage (from the repository root, after verify_all.py):
    python3 docs/manual/examples/scripts/figs.py [--runs lumen-verify-out] [--to docs/manual/figures]

Writes each figure as a PDF file, which the LaTeX manual includes. Uses IBM Plex Sans
when matplotlib can find it, and the default font otherwise. Also runs
transform-nofi-2-nofo and compare-nofi-metrics, which must be on the PATH.
"""
import argparse
import datetime as dt
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt  # noqa: E402
import networkx as nx  # noqa: E402
from matplotlib import font_manager  # noqa: E402

EXAMPLES = Path(__file__).resolve().parents[1]
PAL = {'acme': '#2a6fdb', 'borealis': '#e07b00', 'cobalt': '#1a9850', 'gmail': '#8e44ad', 'github': '#7f8c8d'}
HDR = re.compile(r'^==(.*?);(.*?);(.*)==$')

if any('IBM Plex Sans' in f.name for f in font_manager.fontManager.ttflist):
    plt.rcParams['font.family'] = 'IBM Plex Sans'
plt.rcParams['pdf.fonttype'] = 42  # embed TrueType, keep text selectable


def save(fig, to: Path, name: str) -> None:
    fig.savefig(to / f'{name}.pdf', bbox_inches='tight', metadata={'CreationDate': None})
    plt.close(fig)


def network(path: Path, to: Path, name: str, title: str, weighted: bool = False, seed: int = 7) -> None:
    g = nx.read_graphml(path)
    pos = nx.spring_layout(g, seed=seed, k=1.2)
    fig, ax = plt.subplots(figsize=(7.5, 6))
    widths = [0.6 + (0.8 * float(d.get('weight', 1)) if weighted else 0) for *_, d in g.edges(data=True)]
    nx.draw_networkx_edges(g, pos, ax=ax, width=widths, alpha=.45, edge_color='#555')
    affiliations = [g.nodes[n].get('affiliation', '?') for n in g]
    nx.draw_networkx_nodes(g, pos, ax=ax, node_color=[PAL.get(a, '#999') for a in affiliations],
                           node_size=520, edgecolors='white', linewidths=1.5)
    labels = {n: g.nodes[n].get('e-mail', n).split('@')[0].replace('49699333+', '').replace('[bot]', '')[:12] for n in g}
    nx.draw_networkx_labels(g, pos, labels, ax=ax, font_size=7.5, verticalalignment='bottom',
                            bbox=dict(fc='white', ec='none', alpha=.7, pad=.5))
    for a, c in PAL.items():
        if a in affiliations:
            ax.scatter([], [], c=c, s=60, label=a)
    ax.legend(title='affiliation', loc='center left', bbox_to_anchor=(1.0, 0.5), fontsize=8, frameon=False)
    ax.set_title(f'{title} ({g.number_of_nodes()} developers, {g.number_of_edges()} edges)', fontsize=11)
    ax.axis('off')
    save(fig, to, name)


def organizations(path: Path, to: Path) -> None:
    g = nx.read_graphml(path)
    pos = nx.circular_layout(g)
    fig, ax = plt.subplots(figsize=(6, 5.5))
    weights = {(u, v): int(d.get('weight', 1)) for u, v, d in g.edges(data=True)}
    nx.draw_networkx_edges(g, pos, ax=ax, width=[0.8 + 0.35 * w for w in weights.values()], alpha=.5, edge_color='#555')
    nx.draw_networkx_nodes(g, pos, ax=ax, node_color=[PAL.get(n, '#999') for n in g], node_size=1300, edgecolors='white')
    nx.draw_networkx_labels(g, pos, ax=ax, font_size=9, font_color='white', font_weight='bold')
    nx.draw_networkx_edge_labels(g, pos, weights, ax=ax, font_size=7.5)
    ax.set_title('Network of organizations: edge label = weight', fontsize=10)
    ax.axis('off')
    save(fig, to, 'fig-orgs')


def scenarios(results: Path, to: Path) -> None:
    rs = [r for r in json.loads(results.read_text()) if r['id'][0] == 'S' and 'nodes' in r]
    x = range(len(rs))
    fig, ax = plt.subplots(figsize=(11, 4.2))
    ax.bar([i - .2 for i in x], [r['nodes'] for r in rs], .4, label='nodes', color='#2a6fdb')
    ax.bar([i + .2 for i in x], [r['edges'] for r in rs], .4, label='edges', color='#e07b00')
    ax.set_xticks(list(x))
    ax.set_xticklabels([r['id'].split('-', 1)[1] for r in rs], rotation=60, ha='right', fontsize=8)
    ax.legend(frameon=False)
    ax.set_title('Effect of each option on the Lumen network (same input log)')
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    save(fig, to, 'fig-scenarios')


def timeline(log: Path, to: Path) -> None:
    commits, current = [], None
    for line in log.read_text(encoding='utf-8').splitlines():
        m = HDR.match(line.strip())
        if m:
            current = [m.group(1), m.group(2), dt.datetime.strptime(m.group(3).strip(), '%a %b %d %H:%M:%S %Y %z'), 0]
            commits.append(current)
        elif current and line.strip():
            current[3] += 1
    developers = sorted({c[0] for c in commits})
    fig, ax = plt.subplots(figsize=(9, 3.8))
    for name, email, when, files in commits:
        org = 'github' if email.endswith('noreply.github.com') else email.split('@')[-1].split('.')[0]
        ax.scatter(when.astimezone(dt.timezone.utc), developers.index(name), s=40 + 25 * files,
                   c=PAL.get(org, '#999'), alpha=.8, edgecolors='white')
    ax.set_yticks(range(len(developers)))
    ax.set_yticklabels(developers, fontsize=8)
    ax.set_title('Synthetic Lumen history: one dot per commit (size = files touched)')
    for side in ('top', 'right'):
        ax.spines[side].set_visible(False)
    fig.autofmt_xdate()
    save(fig, to, 'fig-timeline')


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--runs', default='lumen-verify-out', help='output folder of verify_all.py (default: %(default)s)')
    ap.add_argument('--to', default=str(EXAMPLES.parent / 'figures'), help='figure folder (default: docs/manual/figures)')
    args = ap.parse_args()
    runs, to = Path(args.runs), Path(args.to)
    to.mkdir(parents=True, exist_ok=True)

    timeline(EXAMPLES / 'logs' / 'lumen.IN', to)
    network(runs / 'S01-default' / 'lumen.NetworkFile.graphML', to, 'fig-default', 'Default network')
    network(runs / 'S04-fe' / 'lumen.NetworkFile.graphML', to, 'fig-nobots', 'Bot e-mail filtered with -fe')
    network(runs / 'S11-window' / 'lumen.NetworkFile.graphML', to, 'fig-window', '--coedit-window 30d')
    network(runs / 'S12-min2' / 'lumen.NetworkFile.graphML', to, 'fig-min2', '--min-coedits 2')
    network(runs / 'S02-weighted' / 'lumen.WeightedNetwork.graphML', to, 'fig-weighted', 'Weighted network', weighted=True)
    scenarios(runs / 'results.json', to)

    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        subprocess.run([shutil.which('transform-nofi-2-nofo'), str(runs / 'S01-default' / 'lumen.NetworkFile.graphML'),
                        '-o', str(tmp / 'orgs.graphml')], check=True, capture_output=True)
        organizations(tmp / 'orgs.graphml', to)
        for run, name in (('S01-default', 'all'), ('S04-fe', 'no-bots'), ('S11-window', 'window30d'), ('S12-min2', 'min2')):
            shutil.copy(runs / run / 'lumen.NetworkFile.graphML', tmp / f'{name}.graphml')
        subprocess.run([shutil.which('compare-nofi-metrics'), 'all.graphml', 'no-bots.graphml', 'window30d.graphml',
                        'min2.graphml', '--no-show', '--no-table', '--save-plot', 'metrics4.pdf'],
                       cwd=tmp, check=True, capture_output=True, env={**__import__('os').environ, 'MPLBACKEND': 'Agg'})
        shutil.copy(tmp / 'metrics4.pdf', to / 'fig-metrics4.pdf')
    print(f'figures written to {to}')


if __name__ == '__main__':
    main()
