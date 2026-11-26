"""
Edge-list CSV export.

scrapLog writes, next to every network file, a CSV with one row per pair of
developers who co-edited at least one file:

    source, target   the two developers' e-mail addresses, source < target
    weight           the weight of the pair in the weighted network: its number of
                     distinct time-stamped co-edits (--weight-by commits, the default),
                     or the sum of their weights (file-commits, lines: scraplog/weights.py)
    first_ts         earliest co-edit, as in the log (ISO 8601 with the author's
                     UTC offset, as in the temporal network)
    last_ts          latest co-edit, as in the log
    first_ts_utc     first_ts converted to UTC
    last_ts_utc      last_ts converted to UTC
    coedits          number of distinct time-stamped co-edits of the pair (the weight,
                     with --weight-by commits)

Earliest and latest are decided by the instant, not by the text, so offsets
are compared correctly. Rows are sorted by (source, target), so the same input
gives a byte-identical file. All three network types come from the same
time-stamped co-edits, so the rows are the same for every type; for the
unweighted and weighted networks they are limited to the edges of the
exported network.

Before the column names, '#' lines record how the file was made, as in the
network file (see scraplog.metadata):

    # scraplog_tool: scrapLog.py
    # scraplog_version: 1.1.0
    # scraplog_parameters: {...}
    # scraplog_inputs: {...}

Read it with pandas.read_csv(f, comment="#") or, in R, read.csv(f, comment.char = "#").
"""

import csv
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Mapping, Optional, Tuple, Union

import networkx as nx

COLUMNS = ("source", "target", "weight", "first_ts", "last_ts", "first_ts_utc", "last_ts_utc", "coedits")

Row = Tuple[str, str, int, str, str, str, str, int]


def edge_list_path(network_file: Union[str, Path]) -> Path:
    """t.NetworkFile.graphML -> t.NetworkFile.edges.csv; t.temporal.graphml.zip -> t.temporal.edges.csv."""
    path = Path(network_file)
    name = path.name
    for suffix in (".zip", ".graphml"):
        if name.lower().endswith(suffix):
            name = name[:-len(suffix)]
    return path.with_name(name + ".edges.csv")


def _instant(timestamp: str) -> datetime:
    moment = datetime.fromisoformat(timestamp)
    if moment.tzinfo is None:
        raise ValueError(f"Time stamp without UTC offset: {timestamp!r}")
    return moment


def _utc(timestamp: str) -> str:
    return _instant(timestamp).astimezone(timezone.utc).isoformat()


def edge_list_rows(coedits: Iterable[tuple], network: Optional[nx.Graph] = None) -> List[Row]:
    """Rows of the edge list.

    coedits: (developer, developer, time stamp) or (developer, developer, time stamp, weight)
        for each time-stamped co-edit, e.g. temporal_graph.temporal_edges(data="time"); the
        weight is 1 if not given. A repeated (pair, time) is one co-edit, with its first weight.
    network: if given, only its edges are listed, and each must have co-edits.
    """
    times: Dict[Tuple[str, str], Dict[str, int]] = {}
    for u, v, timestamp, *weight in coedits:
        if u == v:
            continue
        pair = (min(str(u), str(v)), max(str(u), str(v)))
        times.setdefault(pair, {}).setdefault(str(timestamp), weight[0] if weight else 1)

    if network is not None:
        pairs = {(min(str(u), str(v)), max(str(u), str(v))) for u, v in network.edges()}
        missing = sorted(pairs - times.keys())
        if missing:
            raise ValueError(f"{len(missing)} edge(s) of the network have no time-stamped co-edit, e.g. {missing[0]}")
    else:
        pairs = set(times)

    rows: List[Row] = []
    for source, target in sorted(pairs):
        # by instant; equal instants written with different offsets are ordered by their text
        ordered = sorted(times[(source, target)], key=lambda ts: (_instant(ts), ts))
        first, last = ordered[0], ordered[-1]
        weight = sum(times[(source, target)].values())
        rows.append((source, target, weight, first, last, _utc(first), _utc(last), len(ordered)))
    return rows


def write_edge_list_csv(path: Union[str, Path], rows: Iterable[Row],
                        metadata: Optional[Mapping[str, str]] = None) -> None:
    """Write the rows, after '# name: value' lines for the metadata (if any) and the column names."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        for name, value in (metadata or {}).items():
            f.write(f"# {name}: {value}\n")
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        writer.writerows(rows)
