"""
SPARQL Query Execution Module.

Execute SPARQL queries against the skills ontology
with multiple output formats.
"""

import json
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from rich.console import Console
from rich.table import Table

from rdflib import Graph
from rdflib.namespace import OWL

from compiler.exceptions import SPARQLError

logger = logging.getLogger(__name__)

OC_NAMESPACE = "https://ontoskills.sh/ontology#"


def _load_graph(ontology_path: Path, graph: Graph | None = None, seen: set[Path] | None = None) -> Graph:
    """Parse an ontology and follow local ``owl:imports`` chains.

    The enabled-skills index is an ``owl:imports`` manifest, so querying it
    without loading the imported skill modules would always return no rows.
    Remote imports are ignored here; the local compiler never fetches the
    network while answering a query.
    """
    graph = graph if graph is not None else Graph()
    seen = seen if seen is not None else set()
    resolved = ontology_path.resolve()
    if resolved in seen:
        return graph
    seen.add(resolved)
    graph.parse(resolved, format="turtle")
    for imported in list(graph.objects(None, OWL.imports)):
        parsed = urlparse(str(imported))
        if parsed.scheme != "file":
            continue
        imported_path = Path(unquote(parsed.path))
        if imported_path.is_file():
            _load_graph(imported_path, graph, seen)
    return graph


def _with_default_prefixes(query: str) -> str:
    """Add the ``oc:`` prefix when a query uses it without declaring it."""
    if re.search(r"\b prefix \s+ oc \s*:", query, re.IGNORECASE | re.VERBOSE):
        return query
    return f"PREFIX oc: <{OC_NAMESPACE}>\n{query}"


def execute_sparql(ontology_path: Path, query: str) -> list[dict[str, Any]]:
    """
    Execute SPARQL query against ontology.

    Args:
        ontology_path: Path to skills.ttl
        query: SPARQL query string

    Returns:
        List of result bindings as dictionaries

    Raises:
        SPARQLError: If query is invalid or execution fails
    """
    if not ontology_path.exists():
        raise SPARQLError(f"Ontology file not found: {ontology_path}")

    try:
        graph = _load_graph(ontology_path)
        logger.debug(f"Loaded ontology with {len(graph)} triples")
    except Exception as e:
        raise SPARQLError(f"Failed to load ontology: {e}")

    query = _with_default_prefixes(query)

    # Validate query doesn't contain mutations
    query_upper = query.upper()
    mutation_keywords = ["INSERT", "DELETE", "DROP", "CREATE", "CLEAR", "LOAD"]
    for keyword in mutation_keywords:
        if keyword in query_upper:
            raise SPARQLError(f"Mutation operations ({keyword}) are not supported")

    try:
        results = graph.query(query)
        logger.info(f"Query returned {len(results)} results")

        # Convert to list of dicts
        rows = []
        for row in results:
            row_dict = {}
            for i, var in enumerate(results.vars):
                val = row[i]
                if val is not None:
                    row_dict[str(var)] = str(val)
                else:
                    row_dict[str(var)] = None
            rows.append(row_dict)

        return rows, list(results.vars) if results.vars else []

    except Exception as e:
        raise SPARQLError(f"Invalid query: {e}")


def format_results(
    results: list[dict[str, Any]],
    format: str,
    vars: list[str]
) -> str:
    """
    Format SPARQL results for output.

    Args:
        results: List of result bindings
        format: Output format (table, json, turtle)
        vars: List of variable names

    Returns:
        Formatted string output
    """
    if format == "json":
        return json.dumps(results, indent=2, default=str)

    elif format == "turtle":
        lines = []
        for row in results:
            for var, val in row.items():
                if val is not None:
                    lines.append(f"{var}: {val}")
            lines.append("")  # Blank line between rows
        return "\n".join(lines)

    else:  # table (default)
        console = Console()
        table = Table(title="Query Results", show_header=True, header_style="bold")

        # Add columns
        for var in vars:
            table.add_column(str(var))

        # Add rows
        for row in results:
            table.add_row(*[row.get(str(v), "") or "" for v in vars])

        # Capture output
        with console.capture() as capture:
            console.print(table)

        return capture.get()
