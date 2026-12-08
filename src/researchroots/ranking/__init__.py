"""Ranking module (owner: Wilson): citation graph, PageRank and Established/Emerging scores.

graph.py and ranking.py hold the frozen, validated formulas. `analyze` is the only
entry point other modules use.
"""
from .graph import analyze_graph, build_graph, pagerank
from .ranking import DEFAULT, rank_papers, validate_config


def analyze(papers, as_of, config=None):
    """papers: list[Paper]; as_of: date. Returns graph, stats and both rankings."""
    cfg = config or DEFAULT
    graph = build_graph(papers)
    pageranks, stats = analyze_graph(graph, papers, cfg["pagerank_alpha"])
    established, emerging, components = rank_papers(papers, pageranks, as_of, cfg)
    return {"graph": graph, "pageranks": pageranks, "stats": stats,
            "established": established, "emerging": emerging, "components": components}
