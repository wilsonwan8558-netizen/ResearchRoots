"""A Corpus is the current paper set shared by the API, the agent and the MCP server.

It is built either from the frozen MBRL snapshot (offline, reproducible) or from a
live OpenAlex search, and always ranked with the unchanged formulas in `ranking`.
"""
from collections import Counter
from datetime import date, datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
from ..models import Paper, deduplicate, doi_id, openalex_id, parse_work
from ..ranking import analyze
from .openalex import SELECT, OpenAlexClient, RetrievalError

ROOT = Path(os.environ.get("RESEARCHROOTS_ROOT", Path(__file__).resolve().parents[3]))
SNAPSHOT_DIR = ROOT / "data/snapshots/mbrl_2026-12-02"
DEFAULT_TOPIC = "model-based reinforcement learning"
GENERIC_TERMS = {"learning", "reinforcement", "rl", "deep", "model", "models", "based", "method", "methods", "approach",
                 "using", "neural", "network", "networks", "machine", "algorithm", "algorithms", "data", "system", "systems"}
STOPWORDS = {"the", "a", "an", "of", "in", "for", "and", "find", "papers", "paper", "on"}


def collect(streams, max_papers):
    """Round-robin over raw OpenAlex work streams; de-duplicate until max_papers."""
    papers, streams = [], [iter(s) for s in streams]
    while streams and len(papers) < max_papers:
        for stream in streams[:]:
            try:
                raw = next(stream)
            except StopIteration:
                streams.remove(stream)
                continue
            papers = deduplicate(papers + [parse_work(raw)])
            if len(papers) >= max_papers:
                break
    return papers


class Corpus:
    def __init__(self, papers, topic, as_of, provenance, corpus_id=None):
        self.topic, self.as_of = topic, as_of
        self.papers = {p.id: p for p in papers}
        self.aliases = {a: p.id for p in papers for a in [p.id, p.doi, *p.aliases] if a}
        result = analyze(papers, date.fromisoformat(as_of))
        self.graph, self.stats = result["graph"], result["stats"]
        self.established, self.emerging = result["established"], result["emerging"]
        self.components = result["components"]
        self.provenance = provenance
        digest = hashlib.sha256(json.dumps([p.to_dict() for p in papers], sort_keys=True).encode()).hexdigest()
        self.id = corpus_id or digest[:16]

    # --- serialization: lets the MCP subprocess load exactly the same paper set ---
    def to_dict(self):
        return {"id": self.id, "topic": self.topic, "as_of": self.as_of, "provenance": self.provenance,
                "papers": [p.to_dict() for p in self.papers.values()]}

    def save(self, path):
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False), encoding="utf-8")
        return path

    # --- read helpers used by MCP tools and API routes ---
    def resolve(self, identifier):
        normalized = openalex_id(identifier) or doi_id(identifier)
        if normalized not in self.aliases:
            raise ValueError("paper not found in frozen corpus; external reference metadata is unavailable")
        return self.papers[self.aliases[normalized]]

    def brief(self, p):
        return {"id": p.id, "title": p.title, "publication_date": p.publication_date,
                "citation_count": p.citation_count, "abstract_available": bool(p.abstract)}

    def search(self, query, limit):
        terms = set(re.findall(r"[a-z0-9]+", query.lower())) - STOPWORDS
        scored = []
        for p in self.papers.values():
            tokens = set(re.findall(r"[a-z0-9]+", ((p.title or "") + " " + (p.abstract or "")).lower()))
            overlap = len(terms & tokens)
            if terms and overlap:
                scored.append((overlap / len(terms), p))
        scored.sort(key=lambda x: (-x[0], x[1].id))
        return [self.brief(p) | {"lexical_overlap": s} for s, p in scored[:limit]], len(scored)

    def details(self, p, max_chars=2400):
        return self.brief(p) | {"doi": p.doi, "authors": p.authors[:30], "authors_truncated": len(p.authors) > 30,
                                "abstract": p.abstract[:max_chars] if p.abstract else None,
                                "abstract_truncated": bool(p.abstract and len(p.abstract) > max_chars),
                                "references_available": p.references_available,
                                "reference_count": len(p.referenced_works),
                                "source_updated_date": p.source_updated_date}

    def envelope(self, items, total=None, **extra):
        return {"items": items, "total_available": len(items) if total is None else total,
                "truncated": total is not None and total > len(items), "provenance": self.provenance, **extra}


def load_snapshot(snapshot=None, max_papers=200):
    """The frozen 200-paper MBRL corpus; identical to the validated offline replay."""
    client = OpenAlexClient(Path(snapshot or SNAPSHOT_DIR), offline=True, api_key="")
    papers = collect([client.works(DEFAULT_TOPIC, "mixed")], max_papers)
    as_of = max(p["fetched_at"][:10] for p in client.provenance)
    provenance = {"source": "genuine frozen Stage 3 OpenAlex snapshot", "mode": "snapshot", "topic": DEFAULT_TOPIC,
                  "as_of_utc": as_of, "offline": True, "network_requests": 0, "paper_count": len(papers),
                  "snapshot_hashes": {p["cache_file"]: p["response_sha256"] for p in client.provenance},
                  "limitation": "200-paper topic sample; not global academic coverage or originality proof"}
    return Corpus(papers, DEFAULT_TOPIC, as_of, provenance, corpus_id="snapshot")


def title_key(paper):
    return re.sub(r"[^a-z0-9]+", " ", (paper.title or "").lower()).strip() or paper.id


def dedupe_titles(papers):
    """De-duplicate by ID/DOI, then by normalised title (OpenAlex often lists a preprint twice)."""
    best = {}
    for p in deduplicate(list(papers)):
        k = title_key(p)
        if k not in best or (p.citation_count or 0) > (best[k].citation_count or 0):
            best[k] = p
    return list(best.values())


def short_id(work_id):
    return work_id.rsplit("/", 1)[-1]


def seed_candidates(topic, keywords=None, api_key=None, cache_dir=None, client_factory=OpenAlexClient, per_term=25):
    """Keyword stage: candidate seed papers, best first, and each one's relevance in [0, 1].

    Each query is searched as a phrase in title+abstract (plain words if the phrase finds
    too little). Order = best relevance position, with a small bonus for citations.
    """
    terms = [k.strip() for k in (keywords or [topic]) if k and k.strip()][:5] or [topic]
    client = client_factory(Path(cache_dir or ROOT / "state/openalex_cache"), api_key=api_key,
                            max_requests=2 * len(terms) + 2, interval=0.2)
    found, relevance = {}, {}
    for term in terms:
        for query in ('"' + term.strip('"') + '"', term):
            results = client.fetch({"search.title_and_abstract": query, "per_page": per_term, "select": SELECT})["results"]
            for rank, raw in enumerate(results):
                try:
                    p = parse_work(raw)
                except ValueError:
                    continue
                found.setdefault(p.id, p)
                relevance[p.id] = max(relevance.get(p.id, 0), 1 - rank / per_term)
            if len(results) >= 10:
                break
    papers = dedupe_titles(found.values())
    papers.sort(key=lambda p: relevance.get(p.id, 0) + 0.15 * math.log1p(p.citation_count or 0), reverse=True)
    return papers, {p.id: relevance.get(p.id, 0) for p in papers}, client


def coherent(papers):
    """Keep candidates that belong to the same literature: each must cite, be cited by, or share
    at least 3 references with another candidate. This drops other meanings of an ambiguous word
    (e.g. "hybrid" in packing or vehicle control). Order is kept; unchanged if too few remain."""
    def linked(a, b):
        return a.id in b.referenced_works or b.id in a.referenced_works or len(set(a.referenced_works) & set(b.referenced_works)) >= 3
    kept = [p for p in papers if sum(linked(p, q) for q in papers if q is not p) >= 1]
    return kept if len(kept) >= 3 else papers


def expand_from_seeds(topic, seeds, max_papers, relevance, client, keywords=None):
    """Citation stage (Connected Papers style). seeds[0] is the anchor, the most relevant paper:
    all its references (parents) and its most cited citing papers (children) are fetched first and
    rank highest; the other seeds add their neighbours, so the shown graph is densely connected."""
    client.max_requests += len(seeds) + 5
    anchor = seeds[0]
    pool = {p.id: p for p in seeds}
    def add(results):
        for raw in results:
            try:
                p = parse_work(raw)
            except ValueError:
                continue
            pool.setdefault(p.id, p)
    for s in seeds:
        add(client.fetch({"filter": f"cites:{short_id(s.id)}", "sort": "cited_by_count:desc",
                          "per_page": 100 if s is anchor else 50, "select": SELECT})["results"])
    counts = Counter(r for s in seeds for r in s.referenced_works)
    wanted = list(dict.fromkeys([r for r in anchor.referenced_works if r not in pool] +
                                [r for r, _ in counts.most_common(100) if r not in pool]))[:150]
    for i in range(0, len(wanted), 50):
        add(client.fetch({"filter": "openalex_id:" + "|".join(short_id(w) for w in wanted[i:i + 50]),
                          "per_page": 50, "select": SELECT})["results"])
    seed_ids = {s.id for s in seeds}
    seed_refs = {r for s in seeds for r in s.referenced_works}
    words = {w for k in (keywords or [topic]) for w in re.findall(r"[a-z0-9]+", k.lower()) if w not in STOPWORDS and len(w) > 1}
    terms = (words - GENERIC_TERMS) or words  # the distinctive words of the query ("hybrid", not "learning")
    # Field-wide classics (e.g. DQN, PPO, Sutton & Barto) are cited by every seed; without topic words
    # and far more cited than any seed they are background, not the topic, so they are left out.
    hub_limit = 5 * max((s.citation_count or 0) for s in seeds) + 100
    def on_topic(p):
        words = set(re.findall(r"[a-z0-9]+", f"{p.title or ''} {p.abstract or ''}".lower()))
        return len(terms & words) / max(len(terms), 1)
    def score(p):
        if p.id in seed_ids:
            return float("inf")
        links = sum(p.id in s.referenced_works for s in seeds) + sum(s.id in p.referenced_works for s in seeds)
        coupling = len(seed_refs.intersection(p.referenced_works))
        similarity = (3 * links + 0.3 * coupling) / (1 + 0.2 * math.log1p(p.citation_count or 0))  # specific links beat famous hubs
        anchor_link = p.id in anchor.referenced_works or anchor.id in p.referenced_works  # parent or child of the anchor
        return similarity + 6 * anchor_link + 4 * on_topic(p) + 2 * relevance.get(p.id, 0)
    parents = set(anchor.referenced_works)  # what the anchor builds on: kept even if famous
    candidates = [p for p in dedupe_titles(pool.values()) if p.id in seed_ids or p.id in parents or relevance.get(p.id)
                  or on_topic(p) >= 0.5 or (p.citation_count or 0) <= hub_limit]
    ranked = sorted(candidates, key=score, reverse=True)
    # Up to 30% of the slots go to the anchor's parents (references), the rest to its children and neighbours.
    picked = [p for p in ranked if p.id in parents][:max(1, int(0.3 * max_papers))]
    picked_ids = {p.id for p in picked}
    papers = sorted(picked + [p for p in ranked if p.id not in picked_ids][:max_papers - len(picked)], key=score, reverse=True)
    as_of = datetime.now(timezone.utc).date().isoformat()
    provenance = {"source": "live OpenAlex: keyword seeds + citation expansion", "mode": "live", "topic": topic,
                  "keywords": keywords or [topic], "anchor": anchor.id, "seeds": [s.id for s in seeds], "as_of_utc": as_of, "offline": False,
                  "network_requests": client.requests, "cache_hits": client.cache_hits, "paper_count": len(papers),
                  "requested_papers": max_papers,
                  "limitation": f"{len(papers)} papers around {len(seeds)} seed papers; rankings are relative to this sample"}
    return Corpus(papers, topic, as_of, provenance)


def search_openalex(topic, keywords=None, max_papers=50, api_key=None, cache_dir=None, client_factory=OpenAlexClient,
                    choose_seeds=None, seed_count=8):
    """Live OpenAlex retrieval: find seed papers by keyword, then grow the set along citations.

    `choose_seeds(topic, candidates)` may filter the keyword candidates (e.g. an LLM relevance
    check) and returns them in order. Raises RetrievalError if OpenAlex is unavailable.
    """
    candidates, relevance, client = seed_candidates(topic, keywords, api_key, cache_dir, client_factory)
    if not candidates:
        raise RetrievalError("OpenAlex returned no papers for this topic")
    shortlist = candidates[:20]
    chosen = choose_seeds(topic, shortlist) if choose_seeds else shortlist
    pool = chosen if len(chosen) >= 3 else shortlist
    seeds = coherent(pool)[:seed_count]
    if pool[0] not in seeds:  # the anchor (most relevant paper) is always kept, first
        seeds = [pool[0]] + seeds[:seed_count - 1]
    else:
        seeds = [pool[0]] + [s for s in seeds if s is not pool[0]]
    return expand_from_seeds(topic, seeds, max_papers, relevance, client, keywords)


def load_corpus_file(path):
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return Corpus([Paper(**p) for p in d["papers"]], d["topic"], d["as_of"], d["provenance"], d["id"])
