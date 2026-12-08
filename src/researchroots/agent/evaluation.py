"""Frozen new ResearchRoots evaluation, not the unavailable Week 11 protocol."""
import hashlib
import json
from pathlib import Path
import time
from jsonschema import Draft202012Validator
from .native import run_agent
from ..config import ROOT
from ..data import load_snapshot
from ..mcp.client import connect,call


def frozen_suite():
    path=ROOT/"evaluation/cases.json"
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    expected=(ROOT/"evaluation/cases.sha256").read_text().split()[0]
    if digest!=expected:raise ValueError("frozen evaluation changed; version/review acceptance criteria before running")
    return json.loads(path.read_text()),digest


async def protocol_checks(output_dir):
    out=Path(output_dir);out.mkdir(parents=True,exist_ok=True)
    suite,digest=frozen_suite();engine=load_snapshot();results=[]
    handshake={}
    async with connect(initialization=handshake) as session:
        schemas=await session.list_tools()
        definitions={t.name:t.model_dump(by_alias=True,exclude_none=True) for t in schemas.tools}
        (out/"mcp_tool_schemas.json").write_text(json.dumps(definitions,indent=2)+"\n")
        for case in (c for c in suite["cases"] if c["kind"]=="protocol"):
            start=time.monotonic()
            response=await call(session,case["tool"],case["arguments"])
            errors=[];payload=response["data"]
            if bool(response["is_error"])!=case["expect_error"]:errors.append("unexpected error status")
            if not response["is_error"]:
                schema=definitions[case["tool"]].get("outputSchema")
                if not schema:errors.append("missing protocol output schema")
                else:errors += [e.message for e in Draft202012Validator(schema).iter_errors(payload)]
                items=payload.get("items",[])
                if len(items)<case["min_items"]:errors.append("too few results")
                if len(items)>case["arguments"].get("limit",20):errors.append("unbounded results")
                for item in items:
                    if item.get("relationship")=="verified_citation" and not engine.graph.has_edge(item["citing_id"],item["cited_id"]):errors.append("incorrect citation direction")
            results.append({"id":case["id"],"passed":not errors,"errors":errors,"latency_s":time.monotonic()-start,"response":response})
    report={"evaluation":suite["name"],"suite_sha256":digest,"kind":"actual MCP protocol software validation",
            "transport":"stdio subprocess; official MCP initialize/list_tools/call_tool",
            "sdk":"mcp==1.26.0","initialization":handshake,"cases":results,"passed":sum(r["passed"] for r in results),"total":len(results)}
    (out/"protocol_results.json").write_text(json.dumps(report,indent=2)+"\n")
    return report


async def evaluate(provider,output_dir):
    out=Path(output_dir)
    if out.exists() and any(out.iterdir()):raise ValueError("use a new evaluation directory")
    out.mkdir(parents=True,exist_ok=True)
    suite,digest=frozen_suite()
    protocol=await protocol_checks(out/"protocol")
    cases=[];runs=[]
    for case in (c for c in suite["cases"] if c["kind"]=="agent"):
        result=await run_agent(case["query"],provider,out/case["id"])
        runs.append(result);answer=result["answer"];failures=[]
        if result["metrics"]["status"]!="ok":failures.append("agent failed: "+str(result["metrics"]["failure"]))
        used={c["name"] for c in result["calls"] if c["valid_arguments"]}
        if case["required_tool"] not in used:failures.append("required tool not selected with valid arguments")
        if answer:
            if case["requires_assessment"] and not answer["assessments"]:failures.append("requested paper assessment missing")
            if case["requires_abstention"] and not answer["abstained"]:failures.append("expected abstention missing")
            if case["requires_nonabstained_analysis"] and not any(not a["abstained"] for a in answer["assessments"]):failures.append("all analyses abstained; requested analysis not performed")
            if case["requires_relationship"] and not answer["relationships"]:failures.append("requested relationship missing")
        cases.append({"id":case["id"],"passed":not failures,"failures":failures,"human_semantic_review":"pending","metrics":result["metrics"]})
    n_calls=sum(r["metrics"]["tool_calls"] for r in runs)
    valid=sum(r["metrics"]["valid_tool_calls"] for r in runs)
    report={"evaluation":suite["name"],"suite_sha256":digest,"provider":provider.name,"model":provider.model,
            "mock_software_test_only":provider.name=="mock","real_model_quality_evidence":provider.name!="mock" and any(r["metrics"]["providers_used"] for r in runs),
            "protocol_passed":protocol["passed"],"protocol_total":protocol["total"],
            "agent_task_passed":sum(c["passed"] for c in cases),"agent_task_total":len(cases),
            "agent_task_pass_rate":sum(c["passed"] for c in cases)/len(cases),
            "valid_tool_call_rate":valid/n_calls if n_calls else None,
            "structured_output_validity":sum(r["metrics"]["structured_output_valid"] for r in runs)/len(runs),
            "unsupported_factual_claims":None,"semantic_review_required":True,
            "unsupported_evidence_outputs":sum(r["metrics"]["unsupported_evidence_outputs"] for r in runs),
            "schema_invalid_outputs":sum(r["metrics"]["schema_invalid_outputs"] for r in runs),
            "mean_task_latency_s":sum(r["metrics"]["wall_seconds"] for r in runs)/len(runs),
            "ttft_s":None,"input_tokens":[r["metrics"]["input_tokens"] for r in runs],"output_tokens":[r["metrics"]["output_tokens"] for r in runs],
            "error_rate":sum(r["metrics"]["status"]!="ok" for r in runs)/len(runs),
            "timeout_rate":sum(r["metrics"]["failure"]=="timeout" for r in runs)/len(runs),"cases":cases,
            "caveat":"Protocol cases are software checks, not model-quality successes; agent task checks do not verify semantic originality. Mock results are never model-quality evidence."}
    (out/"evaluation_results.json").write_text(json.dumps(report,indent=2)+"\n")
    return report
