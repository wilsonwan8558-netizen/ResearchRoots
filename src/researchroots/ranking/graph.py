"""Citation edges point from citing work to cited work (influence flows inward)."""
import networkx as nx


def build_graph(papers):
    graph = nx.DiGraph(edge_direction="citing_to_cited")
    aliases = {alias:p.id for p in papers for alias in [p.id, *p.aliases]}
    for p in papers:
        graph.add_node(p.id, retrieved=True, title=p.title or "", publication_date=p.publication_date or "")
    self_edges = 0
    for p in papers:
        for ref in p.referenced_works:
            ref = aliases.get(ref, ref)
            if p.id == ref:
                self_edges += 1
                continue
            if ref not in graph:
                graph.add_node(ref, retrieved=False, title="", publication_date="")
            graph.add_edge(p.id, ref)
    graph.graph["self_references_omitted"] = self_edges
    return graph


def pagerank(graph, alpha=.85, tolerance=1e-12, max_iter=1000):
    """Pure-Python power iteration on a NetworkX graph, avoiding scipy/numpy.

    Same uniform-teleport/uniform-dangling PageRank equation as nx.pagerank.
    Rankings use only the retrieved induced subgraph: unknown reference stubs
    have no known outgoing edges and would otherwise absorb artificial rank.
    """
    if not 0 < alpha < 1:
        raise ValueError("PageRank alpha must be between 0 and 1")
    n = len(graph)
    if not n:
        return {}
    # NetworkX subgraph views may iterate a set; sort to make floating-point
    # accumulation deterministic across independent Python hash seeds.
    nodes = sorted(graph)
    neighbors = {u:sorted(graph.successors(u)) for u in nodes}
    rank = dict.fromkeys(nodes, 1/n)
    for _ in range(max_iter):
        dangling = sum(rank[u] for u in nodes if not neighbors[u])
        nxt = dict.fromkeys(nodes, (1-alpha)/n + alpha*dangling/n)
        for u in nodes:
            degree = len(neighbors[u])
            if degree:
                contribution = alpha*rank[u]/degree
                for v in neighbors[u]:
                    nxt[v] += contribution
        if sum(abs(nxt[u]-rank[u]) for u in graph) < tolerance:
            return nxt
        rank = nxt
    raise RuntimeError("PageRank failed to converge")


def analyze_graph(graph, papers, alpha=.85):
    ids = [p.id for p in papers]
    internal = graph.subgraph(ids)
    rank = pagerank(internal, alpha)
    internal_edges = internal.number_of_edges()
    all_edges = graph.number_of_edges()
    external = sum(not attrs["retrieved"] for _,attrs in graph.nodes(data=True))
    for node in graph:
        graph.nodes[node]["observed_in_degree"] = graph.in_degree(node)
        graph.nodes[node]["observed_out_degree"] = graph.out_degree(node)
        if node in rank:
            graph.nodes[node]["pagerank_internal"] = rank[node]
            graph.nodes[node]["internal_in_degree"] = internal.in_degree(node)
            graph.nodes[node]["internal_out_degree"] = internal.out_degree(node)
    return rank, {
        "retrieved_nodes":len(papers), "external_reference_nodes":external,
        "total_nodes":len(graph), "edges":all_edges, "internal_citation_edges":internal_edges,
        "external_reference_edges":all_edges-internal_edges,
        "reference_edge_coverage":internal_edges/all_edges if all_edges else None,
        "unique_reference_ids_without_metadata":external,
        "papers_missing_reference_field":sum(not p.references_available for p in papers),
        "papers_with_empty_reference_lists":sum(p.references_available and not p.referenced_works for p in papers),
        "weak_components_internal":nx.number_weakly_connected_components(internal) if ids else 0,
        "isolates_internal":len(list(nx.isolates(internal))),
        "pagerank_sum":sum(rank.values()), "pagerank_scope":"retrieved induced subgraph only",
        "pagerank_alpha":alpha, "edge_direction":"citing_to_cited",
        "self_references_omitted":graph.graph["self_references_omitted"],
        "coverage_caveat":"Unreported references cannot be counted. These are observed outgoing references, not global citation coverage.",
    }
