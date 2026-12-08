"""Official MCP SDK server (stdio by default). Stdout is protocol only; tools are read-only.

Tools read the *current* corpus: the file named by RESEARCHROOTS_CORPUS_FILE (written by
the API for a live search), otherwise the frozen snapshot. Tool names, schemas and
behaviour are unchanged from the validated version.
"""
from functools import lru_cache
import os
from typing import Annotated,Literal,Generic,TypeVar
from pydantic import BaseModel,ConfigDict,Field
from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from ..data import load_corpus_file,load_snapshot


T=TypeVar("T")


class Record(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Brief(Record):
    id:str
    title:str|None
    publication_date:str|None
    citation_count:int|None
    abstract_available:bool


class SearchItem(Brief):
    lexical_overlap:float=Field(ge=0,le=1)


class Details(Brief):
    doi:str|None
    authors:list[dict]=Field(max_length=30)
    authors_truncated:bool
    abstract:str|None
    abstract_truncated:bool
    references_available:bool
    reference_count:int=Field(ge=0)
    source_updated_date:str|None


class Edge(Record):
    citing_id:str
    cited_id:str
    relationship:Literal["verified_citation"]


class Reference(Edge):
    cited_title:str|None
    metadata_available:bool


class Ranked(Record):
    rank:int=Field(ge=1)
    id:str
    title:str|None
    score:float
    components:dict[str,float|None]
    raw_components:dict[str,float|None]
    effective_weights:dict[str,float]


class History(Record):
    paper_id:str
    year:int
    cited_by_count:int=Field(ge=0)
    partial_year:bool


class ToolOutput(BaseModel,Generic[T]):
    model_config=ConfigDict(extra="forbid")
    items:list[T]=Field(max_length=20,description="Bounded typed records; no invented missing metadata")
    total_available:int=Field(ge=0)
    truncated:bool
    provenance:dict=Field(description="Snapshot date, genuine-source hashes, coverage and offline mode")


mcp=FastMCP("ResearchRoots",log_level="WARNING",host=os.getenv("RESEARCHROOTS_MCP_HOST","127.0.0.1"),port=int(os.getenv("RESEARCHROOTS_MCP_PORT","8001")),stateless_http=True,json_response=True,instructions="Read-only frozen academic evidence, not verified originality. Citation direction is citing to cited.")
READ=ToolAnnotations(readOnlyHint=True,destructiveHint=False,idempotentHint=True,openWorldHint=False)
PaperID=Annotated[str,Field(min_length=2,max_length=240,description="OpenAlex work ID/URL or DOI in the frozen corpus")]
Limit=Annotated[int,Field(strict=True,ge=1,le=20)]


@lru_cache(maxsize=1)
def engine():
    path=os.getenv("RESEARCHROOTS_CORPUS_FILE")
    return load_corpus_file(path) if path else load_snapshot()


@mcp.tool(annotations=READ)
def search_papers(query:Annotated[str,Field(min_length=1,max_length=300)],limit:Limit=5)->ToolOutput[SearchItem]:
    """Search the genuine offline topic corpus lexically by title/abstract; not a live academic database search.
    Items: id,title,publication_date,citation_count,abstract_available,lexical_overlap. Missing matches are not proof no papers exist."""
    items,total=engine().search(query,limit)
    return ToolOutput[SearchItem](**engine().envelope(items,total))


@mcp.tool(annotations=READ)
def get_paper_details(paper_id:PaperID,max_abstract_chars:Annotated[int,Field(strict=True,ge=200,le=6000)]=2400)->ToolOutput[Details]:
    """Read title, authors (<=30), date, DOI, citations and a bounded abstract for one known paper.
    Items include id and abstract_truncated. Null abstract means insufficient abstract evidence; do not invent methods."""
    p=engine().resolve(paper_id)
    return ToolOutput[Details](**engine().envelope([engine().details(p,max_abstract_chars)]))


@mcp.tool(annotations=READ)
def get_references(paper_id:PaperID,limit:Limit=10)->ToolOutput[Reference]:
    """Get observed outgoing citations of a paper. Items: citing_id,cited_id,cited_title,metadata_available,relationship='verified_citation'.
    A missing relationship in this bounded sample is not proof that the citation does not exist globally."""
    p=engine().resolve(paper_id)
    refs=sorted(engine().graph.successors(p.id))
    items=[{"citing_id":p.id,"cited_id":r,"cited_title":engine().papers[r].title if r in engine().papers else None,
            "metadata_available":r in engine().papers,"relationship":"verified_citation"} for r in refs[:limit]]
    return ToolOutput[Reference](**engine().envelope(items,len(refs)))


@mcp.tool(annotations=READ)
def get_citation_graph(paper_id:PaperID,limit:Limit=10)->ToolOutput[Edge]:
    """Return a bounded one-hop citation neighborhood (not the entire graph). Items: citing_id,cited_id,relationship='verified_citation'.
    Edge A->B means A cites B; this verifies a recorded citation, NOT influence or technical derivation."""
    p=engine().resolve(paper_id)
    edges=sorted(set(engine().graph.in_edges(p.id))|set(engine().graph.out_edges(p.id)))
    return ToolOutput[Edge](**engine().envelope([{"citing_id":a,"cited_id":b,"relationship":"verified_citation"} for a,b in edges[:limit]],len(edges)))


@mcp.tool(annotations=READ)
def rank_candidates(mode:Literal["established","emerging"]="established",limit:Limit=5)->ToolOutput[Ranked]:
    """Read frozen Stage 3 numerical candidate rankings, with unchanged scores and separate raw/normalized components.
    Items: rank,id,title,score,components,effective_weights. These heuristics do not establish originality; get details for semantic analysis."""
    rows=engine().established if mode=="established" else engine().emerging
    items=[{"rank":r["rank"],"id":r["id"],"title":r["title"],"score":r[mode]["score"],
            "components":r[mode]["normalized_components"],"raw_components":r["raw"],"effective_weights":r[mode]["effective_weights"]} for r in rows[:limit]]
    return ToolOutput[Ranked](**engine().envelope(items,len(rows)))


@mcp.tool(annotations=READ)
def get_citation_history(paper_id:PaperID,limit:Annotated[int,Field(strict=True,ge=1,le=20)]=10)->ToolOutput[History]:
    """Read genuine reported annual citation incidence. Items: paper_id,year,cited_by_count,partial_year.
    Missing years are unknown, never filled with zero. Cumulative citations/age is annualized impact, not measured growth."""
    p=engine().resolve(paper_id)
    rows=sorted(p.counts_by_year,key=lambda r:r["year"],reverse=True)
    items=[dict(r,paper_id=p.id,partial_year=r["year"]>=int(engine().as_of[:4])) for r in rows[:limit]]
    return ToolOutput[History](**engine().envelope(items,len(rows)))


def main():mcp.run(transport=os.getenv("RESEARCHROOTS_MCP_TRANSPORT","stdio"))


if __name__=="__main__":main()
