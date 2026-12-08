"""One-command stdio server, health, agent and evaluation entry point."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import shutil
import subprocess
from .native import run_agent
from ..config import ROOT,settings
from .evaluation import evaluate,protocol_checks
from ..mcp.client import connect,call
from .providers import GeminiProvider,OllamaProvider,MockProvider,FallbackProvider


async def health():
    handshake={}
    async with connect(initialization=handshake) as session:
        tools=await session.list_tools()
        result=await call(session,"rank_candidates",{"limit":1})
    observation=ROOT/"config/hardware_observation.json"
    hardware={"recorded_hardware_observation":json.loads(observation.read_text()) if observation.exists() else None}
    try:
        vm=subprocess.check_output(["vm_stat"],text=True,timeout=5)
        import re
        page_size=int(re.search(r"page size of (\d+) bytes",vm)[1])
        counts={label:int(re.search(label+r":\s+(\d+)",vm)[1]) for label in ("Pages free","Pages inactive","Pages speculative")}
        hardware["free_bytes"]=counts["Pages free"]*page_size
        hardware["reclaimable_estimate_bytes"]=sum(counts.values())*page_size
        hardware["memory_note"]="free+inactive+speculative is only an estimate, not a guaranteed model allocation"
    except (OSError,ValueError,TypeError,subprocess.SubprocessError):hardware["probe"]="not available on this platform"
    local_info={"runtime_path":shutil.which("ollama"),"access_verified":False,"inference_probe":"not performed by health; see measured evaluation", "model":"qwen3:1.7b"}
    try:
        probe=OllamaProvider(base_url=settings()["ollama_base_url"],timeout=3,retries=0)
        tags,_=await probe.request(probe.base_url+"/api/tags",None,method="GET")
        artifact=next((t for t in tags.get("models",[]) if t.get("name")=="qwen3:1.7b"),None)
        local_info.update({"endpoint_reachable":True,"installed_artifact":artifact})
    except Exception:
        local_info["endpoint_reachable"]=False
    return {"status":"ok" if not result["is_error"] and len(tools.tools)==6 else "failed",
            "mcp_protocol":"actual stdio initialization, discovery and tool invocation",
            "mcp_initialization":handshake,
            "tool_count":len(tools.tools),"offline_engine":result["data"].get("provenance"),"hardware":hardware,
            "providers":{"gemini":{"credentials_present":bool(os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")),"access_verified":False,"model":"gemini-3.5-flash-lite"},
                         "local":local_info,
                         "mock":{"available":True,"software_test_only":True}}}


def provider_for(args):
    kwargs={"timeout":args.timeout,"retries":1}
    if args.provider=="mock":primary=MockProvider()
    elif args.provider=="local":primary=OllamaProvider(model=args.model or "qwen3:1.7b",base_url=settings()["ollama_base_url"],**kwargs)
    else:primary=GeminiProvider(model=args.model or "gemini-3.5-flash-lite",**kwargs)
    if args.fallback=="local":
        if args.provider!="gemini":raise ValueError("local fallback is only supported for explicit Gemini primary")
        primary=FallbackProvider(primary,OllamaProvider(base_url=settings()["ollama_base_url"],**kwargs))
    return primary


def main(argv=None):
    from dotenv import load_dotenv
    load_dotenv(ROOT/".env",override=False)
    parser=argparse.ArgumentParser(description="ResearchRoots agent tools: MCP health/protocol checks, single agent runs and the frozen 12-task evaluation")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("serve",help="start stdio MCP server; stdout reserved for protocol")
    sub.add_parser("health",help="actual MCP health and credential-presence-only provider status")
    protocol=sub.add_parser("protocol-test");protocol.add_argument("--output-dir",required=True)
    for command in ("agent","evaluate"):
        p=sub.add_parser(command);p.add_argument("--provider",choices=["gemini","local","mock"],required=True)
        p.add_argument("--model");p.add_argument("--fallback",choices=["none","local"],default="none")
        p.add_argument("--timeout",type=float,default=30);p.add_argument("--output-dir",required=True)
        if command=="agent":p.add_argument("--query",required=True)
        p.add_argument("--pipeline",choices=["native","compact"],default="native",help="compact = deterministic MCP pipeline + compact local Qwen (provider ignored)")
    args=parser.parse_args(argv)
    if args.command=="serve":
        from ..mcp.server import main as serve
        serve();return 0
    async def run():
        if args.command=="health":
            result=await health();print(json.dumps(result,indent=2));return result["status"]!="ok"
        if args.command=="protocol-test":
            result=await protocol_checks(args.output_dir)
            print(json.dumps({"passed":result["passed"],"total":result["total"]}));return result["passed"]!=result["total"]
        if not 1<=args.timeout<=120:raise ValueError("timeout must be between 1 and 120 seconds")
        provider=provider_for(args)
        if args.command=="evaluate":
            # Do not run a dozen doomed API cases without credentials. Record a real
            # blocked probe with agent first; no mocked quality comparison is implied.
            if args.pipeline=="compact":
                # Same frozen checker; only the runner is swapped, as in the original compact evaluation.
                from . import evaluation
                from .compact import CompactQwen,run_compact
                evaluation.run_agent,original=run_compact,evaluation.run_agent
                try:result=await evaluate(CompactQwen(),args.output_dir)
                finally:evaluation.run_agent=original
            else:result=await evaluate(provider,args.output_dir)
            print(json.dumps({k:v for k,v in result.items() if k!="cases"},indent=2));return 0
        result=await run_agent(args.query,provider,args.output_dir)
        print(json.dumps({"answer":result["answer"],"metrics":result["metrics"]},indent=2))
        return result["metrics"]["status"]!="ok"
    try:return int(asyncio.run(run()))
    except (ValueError,OSError) as exc:
        print(json.dumps({"status":"failed","error":str(exc)}));return 2


if __name__=="__main__":raise SystemExit(main())
