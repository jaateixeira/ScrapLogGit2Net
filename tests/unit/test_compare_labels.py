"""Distinct labels for the inputs of compare-nofi-sets and compare-nofi-metrics."""
import subprocess
import sys
from pathlib import Path

import networkx as nx
import pytest

from scraplog.analysis.labels import distinct_file_labels, shorten_labels

PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV = {"PYTHONPATH": str(PROJECT_ROOT), "PATH": "/usr/bin:/bin", "COLUMNS": "200", "MPLBACKEND": "Agg"}


def test_file_names_are_enough_when_they_differ():
    assert distinct_file_labels(["a/x.graphml", "b/y.graphml"]) == ["x.graphml", "y.graphml"]


def test_clashing_names_get_their_parent_folders():
    assert distinct_file_labels(["run1/out/net.graphml", "run2/out/net.graphml", "z.graphml"]) == [
        "run1/out/net.graphml", "run2/out/net.graphml", "z.graphml"]


def test_the_same_file_twice_is_numbered():
    assert distinct_file_labels(["a/x.graphml", "a/x.graphml"]) == ["x.graphml", "x.graphml (2)"]


def test_short_labels_are_kept():
    assert shorten_labels(["a.graphml", "b.graphml"]) == ["a.graphml", "b.graphml"]


def test_long_labels_are_cut_as_before():
    assert shorten_labels(["tensorflow-2024-Q1.graphml", "b.graphml"]) == ["tensorflow-2024-Q...", "b.graphml"]


def test_labels_that_become_equal_when_cut_are_numbered():
    assert shorten_labels(["tensorflow-2024-Q1-a.graphml", "tensorflow-2024-Q1-b.graphml"]) == [
        "1. tensorflow-2024-Q...", "2. tensorflow-2024-Q..."]


@pytest.mark.parametrize("module", ["compare_nofi_metrics", "compare_nofi_sets"])
def test_inputs_with_the_same_file_name_are_told_apart(tmp_path, module):
    for folder, n in (("all", 4), ("no-bots", 3)):
        (tmp_path / folder).mkdir()
        nx.write_graphml(nx.complete_graph(n), tmp_path / folder / "lumen.NetworkFile.graphML")

    result = subprocess.run([sys.executable, "-m", f"scraplog.analysis.{module}",
                             "all/lumen.NetworkFile.graphML", "no-bots/lumen.NetworkFile.graphML",
                             "--no-show", "--save-plot", "plot.png"],
                            cwd=tmp_path, capture_output=True, text=True, env=ENV, timeout=300)

    assert result.returncode == 0, result.stdout + result.stderr
    output = " ".join(result.stdout.split())
    assert "all/lumen.NetworkFil" in output and "no-bots/lumen.Networ" in output
    assert (tmp_path / "plot.png").exists()


@pytest.mark.parametrize("module", ["compare_nofi_metrics", "compare_nofi_sets"])
def test_each_network_gets_its_own_bar(module):
    # Bars are drawn by label; two equal labels would share one x position.
    import importlib
    tool = importlib.import_module(f"scraplog.analysis.{module}")
    labels = distinct_file_labels(["all/lumen.NetworkFile.graphML", "no-bots/lumen.NetworkFile.graphML"])
    graphs = [nx.complete_graph(4), nx.complete_graph(3)]
    if module == "compare_nofi_metrics":
        data = tool.create_metrics_dataframe([tool.calculate_metrics(g, l) for g, l in zip(graphs, labels)])
    else:
        data = tool.create_metrics_dataframe([(l, tool.calculate_metrics(g)) for g, l in zip(graphs, labels)])

    fig = tool.create_comparison_plot(data)

    density_axis = fig.axes[2]
    assert len({round(bar.get_x(), 6) for bar in density_axis.patches}) == 2
