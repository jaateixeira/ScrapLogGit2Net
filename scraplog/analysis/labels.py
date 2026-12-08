"""
Labels for the input files of compare-nofi-sets and compare-nofi-metrics.

Both tools name each network after its input file. The plots use these names as
bar categories, so two files that end up with the same label are drawn as one bar
on top of the other. The functions here keep the labels distinct.
"""
import os
from pathlib import PurePath


def distinct_file_labels(paths: list[str]) -> list[str]:
    """
    Label each path by its file name, adding parent folders only where names clash.

    >>> distinct_file_labels(["a/x.graphml", "b/x.graphml", "c/y.graphml"])
    ['a/x.graphml', 'b/x.graphml', 'y.graphml']

    The same file given twice keeps its name and gets " (2)", " (3)", ... after it.
    """
    parts = [PurePath(os.path.normpath(os.path.abspath(p))).parts for p in paths]
    depth = [1] * len(paths)
    while True:
        labels = ["/".join(p[-d:]) for p, d in zip(parts, depth)]
        clashing = {i for i, label in enumerate(labels) if depth[i] < len(parts[i])
                    and any(labels[j] == label and parts[j] != parts[i] for j in range(len(labels)))}
        if not clashing:
            break
        for i in clashing:
            depth[i] += 1
    return _number_repeats(labels)


def shorten_labels(labels: list[str], max_len: int = 20) -> list[str]:
    """
    Shorten labels longer than max_len to their first max_len - 3 characters plus "...".

    If shortening makes two labels equal, every label is prefixed with its position
    ("1. ", "2. ", ...), the same numbers the scatter plot puts on its points.
    """
    short = [label if len(label) <= max_len else label[:max_len - 3] + "..." for label in labels]
    if len(set(short)) < len(short):
        short = [f"{i}. {label}" for i, label in enumerate(short, start=1)]
    return short


def _number_repeats(labels: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    numbered = []
    for label in labels:
        seen[label] = seen.get(label, 0) + 1
        numbered.append(label if seen[label] == 1 else f"{label} ({seen[label]})")
    return numbered
