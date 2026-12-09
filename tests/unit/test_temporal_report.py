"""Counts printed in the console statistics of temporal networks (scraplog/networks/temporal_report.py)."""
import networkx_temporal as tx

from scraplog.networks.temporal_report import temporal_graph_counts


def three_edges_two_pairs():
    tnet = tx.TemporalMultiGraph()
    tnet.add_edge("a", "b", time=1, file="x.py")
    tnet.add_edge("b", "a", time=2, file="x.py")
    tnet.add_edge("a", "c", time=2, file="y.py")
    return tnet


def test_counts_distinguish_time_stamped_edges_from_pairs():
    assert temporal_graph_counts(three_edges_two_pairs()) == (3, 3, 2)


def test_counts_are_the_same_after_slicing():
    sliced = three_edges_two_pairs().slice(attr="time")
    assert len(sliced) == 2
    assert temporal_graph_counts(sliced) == (3, 3, 2)


def test_counts_of_an_empty_graph():
    assert temporal_graph_counts(tx.TemporalMultiGraph()) == (0, 0, 0)


def test_counts_are_plain_integers():
    # number_of_nodes()/number_of_edges() return one value per snapshot; the console printed "[45]".
    assert all(type(n) is int for n in temporal_graph_counts(three_edges_two_pairs()))
