"""
Exporting networks to files and printing the processing summary.
"""

import argparse
import sys
from pathlib import Path
from typing import Dict

import networkx as nx
import networkx_temporal as tx
from scraplog.export import log_data as export_log_data
from scraplog.core.models import ProcessingState
from scraplog.networks.weighted import show_weighted_edges
from scraplog.utils.debugging import ask_yes_or_no_question
from scraplog.utils.string_comparators import find_similar_strings
import traceback  # the standard module (unified_console.traceback is rich.traceback outside PyCharm)
from scraplog.utils.unified_console import console, inspect, print_info, print_warning, print_error
from scraplog.coediting import enrich_graph_with_affiliation
from scraplog.identity import node_affiliation
from scraplog.metadata import run_metadata
from scraplog.export.edge_list import edge_list_path, edge_list_rows, write_edge_list_csv
from scraplog.hotspots import write_ignored_files_csv
from scraplog.identities_report import write_identities_csv
from scraplog.renames import write_renames_csv


def temporal_network_counts(state: ProcessingState) -> tuple[int, int, int, set]:
    """Developers, time-stamped edges, distinct developer pairs and the affiliations
    of the developers in the exported temporal network (all zero if there is none).

    Affiliations come from the parsed commits, as the temporal network file does
    not store them.
    """
    t_graph = state.container_of_extracted_networks.coauthorship_temporal_network_with_time_attributes
    if t_graph is None:
        return 0, 0, 0, set()
    nodes = set().union(*t_graph.nodes())
    edges = list(t_graph.temporal_edges())
    pairs = {frozenset((u, v)) for u, v in edges}
    affiliation_of = {email: affiliation for (email, affiliation), _, _ in state.parsed_change_log_entries}
    affiliations = {affiliation_of[node] for node in nodes if node in affiliation_of}
    return len(nodes), len(edges), len(pairs), affiliations


def print_processing_summary(state: ProcessingState, in_work_file: Path, out_graphml_file: Path) -> None:
    """console.print a summary of processing results."""
    console.print("\n" + "=" * 60)
    console.print("PROCESSING SUMMARY")
    console.print("=" * 60)
    console.print(f"Input log file: {in_work_file}")
    console.print(f"Out network graphml file: {out_graphml_file}")
    console.print(f"Total lines processed: {state.statistics.n_lines}")
    console.print(f"Total commit blocks found: {state.statistics.n_blocks}")
    console.print(f"Successfully processed blocks: {state.statistics.n_commits_processed}")
    console.print(f"Skipped/invalid blocks: {state.statistics.n_skipped_blocks}")
    if state.email_filtering_mode:
        console.print(f"Commits excluded by -fe email filter: {state.statistics.n_commits_excluded_by_email_filter}"
                      f" (emails: {', '.join(sorted(state.excluded_emails)) or 'none found in the log'})")
    if state.exclude_bots:
        console.print(f"Commits excluded as bots (--exclude-bots): {state.statistics.n_commits_excluded_as_bots}")
    if state.exclude_ai_agents:
        console.print(f"Commits excluded as AI agents (--exclude-ai-agents): "
                      f"{state.statistics.n_commits_excluded_as_ai_agents}")
    console.print(f"Blocks changing code: {state.statistics.n_blocks_changing_code}")
    console.print(f"Files affected: {state.statistics.n_changed_files}")
    console.print(f"Validation errors: {state.statistics.n_validation_errors}")
    if state.network_type == 'inter_individual_graph_temporal':
        # The static network (dev_to_dev_network) is not built for temporal runs:
        # report the temporal network that is exported instead
        nodes, n_temporal_edges, pairs, affiliations = temporal_network_counts(state)
        console.print(f"Network nodes (developers): {nodes}")
        console.print(f"Network edges (time-stamped co-edits): {n_temporal_edges}")
        console.print(f"Developer pairs that co-edited: {pairs}")
    else:
        console.print(f"Network nodes (developers): {state.dev_to_dev_network.number_of_nodes()}")
        console.print(f"Network edges (collaborations): {state.dev_to_dev_network.size()}")
        affiliations = set(state.affiliations.values())
    console.print(f"Unique affiliations: {len(affiliations)}")
    console.print(
        f"Similar affiliation strings: 0.8 threshold {find_similar_strings(affiliations)}")
    # console.print(f"Similar affiliation strings: 0.6 threshold {find_similar_strings(set(state.affiliations.values()),0.6)}")
    console.print("=" * 60)

def scraplog_run_metadata(args: argparse.Namespace) -> Dict[str, str]:
    """Version, options and input-file hashes of this scrapLog run (see scraplog.metadata)."""
    input_files = {option: getattr(args, option, None)
                   for option in ("raw", "load", "filter_emails", "filter_files", "aggregate_email_prefixes",
                                  "mailmap", "bots")}
    return run_metadata("scrapLog.py", vars(args), input_files,
                        not_recorded=("output_file", "save", "verbose", "debug"))


def export_results(state: ProcessingState, args: argparse.Namespace) -> None:
    """Export results to GraphML and print summary."""

    if args.output_file:
        graphml_filename = Path(args.output_file)
    else:
        base = Path(args.raw).stem
        if state.network_type == 'inter_individual_graph_temporal':
            graphml_filename = base + ".temporal.graphml.zip"

        elif state.network_type == 'inter_individual_graph_weighted':
            graphml_filename = base + ".WeightedNetwork.graphML"
        elif state.network_type == 'inter_individual_graph_unweighted':
            graphml_filename = base + ".NetworkFile.graphML"
        else:
            print_error("Unknown network type")
            print_info(f"{state.network_type=}")
            sys.exit(1)
    metadata = scraplog_run_metadata(args)
    exported_network = None  # the static network written (unweighted, weighted); None for temporal
    try:
        # For temporal networks, ensure complex attributes are string fied for GraphML
        if state.network_type == 'inter_individual_graph_temporal':
            output_temporal_graph: tx.TemporalGraph = state.container_of_extracted_networks.coauthorship_temporal_network_with_time_attributes
            # Laid out like the other two network types (numeric node IDs; e-mail, color and affiliation
            # attributes), with one edge per co-edit and its time. networkx-temporal wrote e-mails as
            # node IDs and repeated edge IDs, which is not valid GraphML.
            temporal_multigraph = export_log_data.temporal_as_multigraph(output_temporal_graph)
            # The temporal pipeline does not fill state.affiliations; same rule as the other types (Q6)
            temporal_affiliations = {email: node_affiliation(email, state)
                                     for email in temporal_multigraph.nodes()}
            enrich_graph_with_affiliation(temporal_multigraph, temporal_affiliations)
            export_log_data.write_temporal_graphml_zip(temporal_multigraph, Path(graphml_filename), metadata)
        elif state.network_type == 'inter_individual_graph_weighted':
            output_static_w_graph: nx.Graph= state.container_of_extracted_networks.dev_to_dev_weighted_network
            #nx.write_graphml(output_temporal_graph, graphml_filename,  named_key_ids='email')

            if state.verbose_mode:
                console.print(f"Exporting{output_static_w_graph=}")
                console.print(f"to file{graphml_filename=}")

            if state.debug_mode and ask_yes_or_no_question("Do you want to inspect output_weighted_graph?"):
                inspect(output_static_w_graph)
                show_weighted_edges(output_static_w_graph)

            # Same layout as the unweighted file (numeric IDs; e-mail, color and affiliation
            # attributes), plus the weight of each edge. The edge IDs used to be the weights,
            # which repeat, and the nodes had no attributes.
            output_static_w_graph_with_affiliation = enrich_graph_with_affiliation(output_static_w_graph, state.affiliations)
            export_log_data.create_graphml_file(output_static_w_graph_with_affiliation, graphml_filename, weighted=True,
                                                metadata=metadata)
            exported_network = output_static_w_graph_with_affiliation


        elif state.network_type == 'inter_individual_graph_unweighted':
            output_static_uw_graph : nx.Graph = state.container_of_extracted_networks.dev_to_dev_unweighted_network

            if state.verbose_mode:
                console.print(f"Exporting{output_static_uw_graph=}")
                console.print(f"to file{graphml_filename=}")

            if state.debug_mode and ask_yes_or_no_question("Do you want to inspect output_unweighted_graph?"):
                inspect(output_static_uw_graph)
                show_weighted_edges(output_static_uw_graph)

            if  output_static_uw_graph  is None :
                print_warning(f"No unweighted graph found for {state.network_type=}, {output_static_uw_graph=}")

            "add the affiliation attributes back"

            output_static_uw_graph_with_affiliation = enrich_graph_with_affiliation(output_static_uw_graph,state.affiliations)

            # Written once. state.dev_to_dev_network (built from the aggregated co-edits) used to be
            # written to the same file right after; it is the same graph, so the output is unchanged.
            export_log_data.create_graphml_file(output_static_uw_graph_with_affiliation, graphml_filename,
                                                metadata=metadata)
            exported_network = output_static_uw_graph_with_affiliation

        else:
            print_error("Unknown network type at writing graphml files")
            print_info(f"{state.network_type=}")
            sys.exit(1)


        console.print(f"\n✓ Network exported to GraphML file: {graphml_filename}")

        # The same pairs, with the number of co-edits and the first and last co-edit (see scraplog.export.edge_list)
        temporal = state.container_of_extracted_networks.coauthorship_temporal_network_with_time_attributes
        csv_filename = edge_list_path(graphml_filename)
        write_edge_list_csv(csv_filename, edge_list_rows(((u, v, data["time"], data.get("weight", 1))
                                                     for u, v, data in temporal.temporal_edges(data=True)),
                                                    exported_network),
                            metadata)
        console.print(f"✓ Edge list exported to CSV file: {csv_filename}")

        identities_filename = csv_filename.with_name(csv_filename.name[:-len(".edges.csv")] + ".identities.csv")
        write_identities_csv(identities_filename, state.identity_commits, metadata,
                             bot_reason=state.bot_rules.identity_reason if state.bot_rules is not None else None,
                             co_author_commits=state.co_author_commits)
        console.print(f"✓ Identities (merges and possible duplicates) listed in: {identities_filename}")

        if state.ignore_top_hotspot_files or state.max_developers_per_file is not None:
            ignored_filename = csv_filename.with_name(csv_filename.name[:-len(".edges.csv")] + ".ignored-files.csv")
            write_ignored_files_csv(ignored_filename, state.ignored_hotspot_files, metadata)
            console.print(f"✓ Ignored hotspot files listed in: {ignored_filename}")

        if state.follow_renames:
            renames_filename = csv_filename.with_name(csv_filename.name[:-len(".edges.csv")] + ".renames.csv")
            write_renames_csv(renames_filename, state.renames, metadata)
            console.print(f"✓ Renames (followed: R100 only) listed in: {renames_filename}")
        console.print()
    except Exception as e:
        console.print(f"ERROR exporting the network: {e}")
        traceback.print_exc()
        sys.exit(1)

    print_processing_summary(state, args.raw, graphml_filename )
