"""
Whole-network measures for networks of developers, unweighted and weighted.

Self-loops are ignored. Every function takes an undirected networkx graph; weighted
measures read the edge attribute 'weight' (as written by scrapLog's weighted network and
the edge-list CSV), missing weights count as 1. A measure that is not defined for the
graph (too few nodes, no ties) is None.

Unweighted
    degree_centralization   Freeman's degree centralization, sum(max d - d_i) / ((n-1)(n-2)):
                            1 for a star, 0 when all degrees are equal (n >= 3)

Weighted (W = total weight of the ties, s_i = strength = sum of the weights of i's ties)
    mean_strength           2W / n
    mean_tie_weight         W / number of ties
    strength_centralization Freeman's formula on strengths, sum(max s - s_i) / ((n-2) W):
                            1 for a star whatever its weights, 0 when all strengths are
                            equal (n >= 3)
    weighted_transitivity   Opsahl and Panzarasa's generalised global clustering coefficient
                            with the arithmetic mean: each triplet (two ties sharing a node)
                            is valued by the mean of its two weights, and the measure is the
                            value of the closed triplets over the value of all triplets,
                            trace(W A A) / sum_i (d_i - 1) s_i. Equal to networkx's
                            transitivity when every weight is 1.

Reference: T. Opsahl and P. Panzarasa, "Clustering in weighted networks", Social Networks
31(2), 2009, pp. 155-163. https://doi.org/10.1016/j.socnet.2009.02.002
"""

from typing import Dict, Optional

import networkx as nx


def _simple(graph: nx.Graph) -> nx.Graph:
    """An undirected simple graph without self-loops; parallel edges add their weights."""
    simple = nx.Graph()
    simple.add_nodes_from(graph.nodes())
    for u, v, data in graph.edges(data=True):
        if u == v:
            continue
        w = float(data.get("weight", 1))
        if simple.has_edge(u, v):
            simple[u][v]["weight"] += w
        else:
            simple.add_edge(u, v, weight=w)
    return simple


def degree_centralization(graph: nx.Graph) -> Optional[float]:
    g = _simple(graph)
    n = g.number_of_nodes()
    if n < 3:
        return None
    degrees = [d for _, d in g.degree()]
    return sum(max(degrees) - d for d in degrees) / ((n - 1) * (n - 2))


def mean_strength(graph: nx.Graph) -> Optional[float]:
    g = _simple(graph)
    n = g.number_of_nodes()
    return 2 * g.size(weight="weight") / n if n else None


def mean_tie_weight(graph: nx.Graph) -> Optional[float]:
    g = _simple(graph)
    m = g.number_of_edges()
    return g.size(weight="weight") / m if m else None


def strength_centralization(graph: nx.Graph) -> Optional[float]:
    g = _simple(graph)
    n, total = g.number_of_nodes(), g.size(weight="weight")
    if n < 3 or total <= 0:
        return None
    strengths = [s for _, s in g.degree(weight="weight")]
    return sum(max(strengths) - s for s in strengths) / ((n - 2) * total)


def weighted_transitivity(graph: nx.Graph) -> Optional[float]:
    g = _simple(graph)
    closed = 0.0  # trace(W A A): for each ordered tie (i, j), w_ij times their common neighbours
    for i, j, data in g.edges(data=True):
        common = len(set(g[i]) & set(g[j])) if g.degree(i) > 1 and g.degree(j) > 1 else 0
        closed += 2 * data["weight"] * common
    total = sum((g.degree(i) - 1) * g.degree(i, weight="weight") for i in g.nodes() if g.degree(i) > 1)
    return closed / total if total > 0 else None


def whole_network_measures(graph: nx.Graph, weighted: bool) -> Dict[str, Optional[float]]:
    """Transitivity and degree centralization; with weighted, also the weighted measures."""
    g = _simple(graph)
    measures = {"transitivity": nx.transitivity(g) if g.number_of_nodes() else None,
                "degree_centralization": degree_centralization(g)}
    if weighted:
        measures.update(mean_strength=mean_strength(g), mean_tie_weight=mean_tie_weight(g),
                        strength_centralization=strength_centralization(g),
                        weighted_transitivity=weighted_transitivity(g))
    return measures
