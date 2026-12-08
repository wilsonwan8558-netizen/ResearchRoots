"""Typed semantic outputs and deterministic evidence checks, not an originality oracle."""
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field


class StrictModel(BaseModel):
    model_config=ConfigDict(extra="forbid")


class Evidence(StrictModel):
    paper_id:str
    field:Literal["title","abstract"]
    quote:str=Field(min_length=8,max_length=1200)


class PaperAssessment(StrictModel):
    paper_id:str
    title:str=Field(min_length=1,max_length=600)
    contribution_summary:str=Field(min_length=1,max_length=1600)
    contribution_category:Literal["methodological","survey","incremental","application","unknown"]
    methodological_novelty_assessment:str=Field(min_length=1,max_length=1200)
    foundational_contribution_assessment:str=Field(min_length=1,max_length=1200)
    supporting_evidence:list[Evidence]=Field(max_length=4)
    evidence_limitations:list[str]=Field(min_length=1,max_length=8)
    uncertainty:Literal["low","medium","high"]
    abstained:bool
    judgments_unverified:Literal[True]


class Relationship(StrictModel):
    source_id:str
    target_id:str
    kind:Literal["verified_citation","llm_inferred_technical"]
    explanation:str=Field(min_length=1,max_length=1000)
    limitation:str=Field(min_length=1,max_length=600)


class AgentAnswer(StrictModel):
    query:str=Field(min_length=1,max_length=2000)
    answer:str=Field(min_length=1,max_length=4000)
    assessments:list[PaperAssessment]=Field(max_length=5)
    relationships:list[Relationship]=Field(max_length=12)
    limitations:list[str]=Field(min_length=1,max_length=10)
    abstained:bool


def evidence_errors(answer,observed):
    """Check only facts amenable to automation; semantic correctness needs humans.

    observed contains delivered paper fields and delivered citation edges. Unseen
    corpus knowledge cannot rescue unsupported model claims.
    """
    errors=[]
    papers=observed["papers"]
    norm=lambda s:" ".join(s.lower().split())
    for assessment in answer.assessments:
        p=papers.get(assessment.paper_id)
        if not p:
            errors.append("assessment ID not observed through tools")
            continue
        if norm(assessment.title)!=norm(p.get("title") or ""):
            errors.append("title differs from delivered source")
        if not p.get("abstract") and (not assessment.abstained or assessment.contribution_category!="unknown"):
            errors.append("missing abstract requires unknown category and abstention")
        if not assessment.abstained and not any(e.field=="abstract" for e in assessment.supporting_evidence):
            errors.append("non-abstained contribution assessment requires abstract evidence")
        for e in assessment.supporting_evidence:
            text=papers.get(e.paper_id,{}).get(e.field)
            if e.paper_id!=assessment.paper_id or not text or norm(e.quote) not in norm(text):
                errors.append("unsupported evidence quote or paper ID")
    for relationship in answer.relationships:
        if relationship.kind=="verified_citation":
            if (relationship.source_id,relationship.target_id) not in observed["edges"]:
                errors.append("citation was not delivered by tools, or direction is wrong")
        elif relationship.source_id not in papers or relationship.target_id not in papers:
            errors.append("inferred relationship references unseen paper IDs")
    if not answer.assessments and not answer.abstained and not answer.relationships:
        errors.append("no paper evidence or citation relationship: abstention required")
    return errors
