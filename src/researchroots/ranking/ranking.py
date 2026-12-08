"""Transparent candidate rankings. No title-, author- or family-specific bonuses."""
from datetime import date
import math

DEFAULT = {
    "established_weights":{"citations":.45,"pagerank":.35,"annualized_impact":.20},
    "emerging_weights":{"recency":.35,"annualized_impact":.50,"historical_growth":.15},
    "emerging_max_age_years":5., "emerging_min_citations":3,
    "age_floor_years":1., "recency_half_life_years":2., "pagerank_alpha":.85,
}


def validate_config(cfg):
    if set(cfg) != set(DEFAULT):
        raise ValueError("config must contain exactly the documented default keys")
    for mode, expected in (("established",set(DEFAULT["established_weights"])),
                           ("emerging",set(DEFAULT["emerging_weights"]))):
        weights = cfg[mode+"_weights"]
        if set(weights) != expected or any(not isinstance(w,(int,float)) or not math.isfinite(w) or w<0 for w in weights.values()) or sum(weights.values())<=0:
            raise ValueError("weights must have known components, finite nonnegative values and positive sum")
    for key in ("emerging_max_age_years","age_floor_years","recency_half_life_years"):
        if not isinstance(cfg[key],(int,float)) or not math.isfinite(cfg[key]) or cfg[key]<=0:
            raise ValueError(key+" must be finite and positive")
    if not isinstance(cfg["emerging_min_citations"],int) or cfg["emerging_min_citations"]<0:
        raise ValueError("minimum citations must be a nonnegative integer")
    if not 0 < cfg["pagerank_alpha"] < 1:
        raise ValueError("pagerank_alpha must be in (0,1)")


def annual_growth(paper, as_of):
    """Difference in annual citation incidence, NOT total citations / age.

    Require two observed consecutive complete calendar years; missing != zero.
    Current-year partial counts are excluded. Counts are retrospective OpenAlex
    history as retrieved today, not archived snapshots known in those years.
    """
    current, prior = as_of.year-1, as_of.year-2
    counts = {x["year"]:x["cited_by_count"] for x in paper.counts_by_year}
    if current not in counts or prior not in counts:
        return None
    return (counts[current]-counts[prior])/max(1,counts[prior])


def log_normalize(values):
    """log1p(max(0,x))/log1p(max observed x); unknown stays None."""
    maximum = max((max(0,x) for x in values.values() if x is not None), default=0)
    return {k:None if x is None else math.log1p(max(0,x))/math.log1p(maximum) if maximum else 0.
            for k,x in values.items()}


def score_components(components, weights):
    active = {k:w for k,w in weights.items() if components.get(k) is not None and w>0}
    total = sum(active.values())
    effective = {k:w/total for k,w in active.items()} if total else {}
    return sum(components[k]*w for k,w in effective.items()), effective


def rank_papers(papers, pageranks, as_of, config=None):
    cfg = config or DEFAULT
    validate_config(cfg)
    rows = []
    for p in papers:
        pub = date.fromisoformat(p.publication_date) if p.publication_date else None
        future = bool(pub and pub>as_of)
        age = (as_of-pub).days/365.25 if pub and not future else None
        impact = p.citation_count/max(cfg["age_floor_years"],age) if age is not None and p.citation_count is not None else None
        eligible = age is not None and age<=cfg["emerging_max_age_years"] and p.citation_count is not None and p.citation_count>=cfg["emerging_min_citations"]
        rows.append({"id":p.id,"title":p.title,"doi":p.doi,"publication_date":p.publication_date,
                     "citation_count":p.citation_count,"age_years":age,"future_date":future,
                     "eligible_established":not future,"eligible_emerging":eligible,
                     "raw":{"citations":p.citation_count,"pagerank":pageranks.get(p.id,0.),
                            "annualized_impact":impact,
                            "recency":math.exp(-math.log(2)*age/cfg["recency_half_life_years"]) if age is not None else None,
                            "historical_growth":annual_growth(p,as_of) if not future else None}})
    established = [r for r in rows if r["eligible_established"]]
    emerging = [r for r in rows if r["eligible_emerging"]]
    for mode,pool in (("established",established),("emerging",emerging)):
        weights = cfg[mode+"_weights"]
        normalized = {component:log_normalize({r["id"]:r["raw"][component] for r in pool})
                      for component in weights if component!="recency"}
        for r in pool:
            components = {c:r["raw"][c] if c=="recency" else normalized[c][r["id"]] for c in weights}
            score,effective = score_components(components,weights)
            r[mode] = {"score":score,"normalized_components":components,"effective_weights":effective}
    def ranked(pool, mode):
        return [dict(r,rank=i) for i,r in enumerate(sorted(pool,key=lambda r:(-r[mode]["score"],r["id"])),1)]
    return ranked(established,"established"),ranked(emerging,"emerging"),rows
