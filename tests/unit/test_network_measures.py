"""
Whole-network measures (scraplog/analysis/network_measures.py), against hand-computed values,
a brute-force version of Opsahl's weighted transitivity, and networkx where they coincide.

Run with:
    pytest tests/unit/test_network_measures.py -v
"""

import itertools
import random

import networkx as nx
import pytest

from scraplog.analysis.network_measures import (degree_centralization, mean_strength, mean_tie_weight,
                                                strength_centralization, weighted_transitivity,
                                                whole_network_measures)


def star(weights):
    g = nx.Graph()
    for leaf, w in enumerate(weights, 1):
        g.add_edge(0, leaf, weight=w)
    return g


def test_star():
    g = star([1, 2, 7])
    assert degree_centralization(g) == 1
    assert strength_centralization(g) == 1          # a star scores 1 whatever its weights
    assert weighted_transitivity(g) == 0
    assert mean_strength(g) == 2 * 10 / 4
    assert mean_tie_weight(g) == 10 / 3


def test_complete_graph():
    g = nx.complete_graph(4)
    nx.set_edge_attributes(g, 3, "weight")
    assert degree_centralization(g) == 0
    assert strength_centralization(g) == 0
    assert weighted_transitivity(g) == pytest.approx(1)


def test_hand_computed_triangle_with_a_tail():
    # a-b (1), b-c (3), a-c (2), c-d (4)
    g = nx.Graph()
    g.add_weighted_edges_from([("a", "b", 1), ("b", "c", 3), ("a", "c", 2), ("c", "d", 4)])
    # strengths a 3, b 4, c 9, d 4; W = 10, n = 4: (6 + 5 + 0 + 5) / (2 * 10)
    assert strength_centralization(g) == pytest.approx(16 / 20)
    # degrees 2, 2, 3, 1: (1 + 1 + 0 + 2) / (3 * 2)
    assert degree_centralization(g) == pytest.approx(4 / 6)
    # triplets (centre: two ties, mean weight), closed if the ends are tied:
    # a: b-a-c (1+2)/2 closed; b: a-b-c (1+3)/2 closed;
    # c: a-c-b (2+3)/2 closed, a-c-d (2+4)/2 open, b-c-d (3+4)/2 open
    closed = 1.5 + 2 + 2.5
    total = closed + 3 + 3.5
    assert weighted_transitivity(g) == pytest.approx(closed / total)


def brute_force_opsahl(g):
    closed = total = 0.0
    for i in g:
        for j, k in itertools.combinations(g[i], 2):
            value = (g[i][j]["weight"] + g[i][k]["weight"]) / 2
            total += value
            closed += value if g.has_edge(j, k) else 0
    return closed / total if total else None


@pytest.mark.parametrize("seed", range(5))
def test_weighted_transitivity_matches_brute_force_and_networkx(seed):
    rng = random.Random(seed)
    g = nx.gnp_random_graph(25, 0.25, seed=seed)
    for u, v in g.edges():
        g[u][v]["weight"] = rng.randint(1, 9)
    assert weighted_transitivity(g) == pytest.approx(brute_force_opsahl(g))
    nx.set_edge_attributes(g, 1, "weight")
    assert weighted_transitivity(g) == pytest.approx(nx.transitivity(g))


def test_self_loops_and_tiny_graphs():
    g = nx.Graph()
    g.add_edge("a", "b", weight=2)
    g.add_edge("a", "a", weight=5)
    assert degree_centralization(g) is None and strength_centralization(g) is None
    assert weighted_transitivity(g) is None
    assert mean_tie_weight(g) == 2


def test_whole_network_measures_keys():
    g = star([1, 1])
    assert set(whole_network_measures(g, weighted=False)) == {"transitivity", "degree_centralization"}
    assert set(whole_network_measures(g, weighted=True)) == {
        "transitivity", "degree_centralization", "mean_strength", "mean_tie_weight",
        "strength_centralization", "weighted_transitivity"}


def test_the_nofi_report_includes_the_measures():
    from types import SimpleNamespace
    from scraplog.analysis.report_nofi import GraphMLReporter

    reporter = GraphMLReporter(SimpleNamespace())
    reporter.graph = star([1, 2, 7])
    reporter.calculate_statistics()
    assert reporter.stats["strength_centralization"] == 1
    assert reporter.stats["weighted_transitivity"] == 0

    reporter.graph = nx.Graph(nx.complete_graph(3))   # no weights: unweighted measures only
    reporter.calculate_statistics()
    assert reporter.stats["transitivity"] == 1 and "weighted_transitivity" not in reporter.stats
