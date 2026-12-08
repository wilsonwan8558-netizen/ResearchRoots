"""Reproduce Stage 4 software evidence without a paid API or model download."""
import asyncio
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def baseline_integrity():
    manifest=json.loads((ROOT/"checkpoints/stage3_manifest.json").read_text())
    allowed={"README.md","PROJECT_STATUS.md","pyproject.toml",".env.example",".gitignore"}
    changed=[];checked=0
    for name,expected in manifest["files"].items():
        if name in allowed:continue
        path=ROOT/name
        if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=expected:changed.append(name)
        checked+=1
    if changed:raise RuntimeError("Stage 3 baseline changed: "+str(changed))
    archive=ROOT/"checkpoints/stage3.tar.gz"
    expected=(ROOT/"checkpoints/stage3_archive.sha256").read_text().split()[0]
    if hashlib.sha256(archive.read_bytes()).hexdigest()!=expected:raise RuntimeError("Stage 3 archive hash mismatch")
    return {"stage3_files_checked":checked,"changed":changed,"archive_sha256":expected,
            "git_state_before":manifest["git_head_before"] or "unborn repository; original untracked state preserved in manifest"}


async def evidence(out):
    from researchroots.stage4_cli import health
    from researchroots.evaluation import evaluate
    from researchroots.providers import MockProvider,GeminiProvider,OllamaProvider,FallbackProvider
    from researchroots.agent import run_agent
    h=await health();(out/"health.json").write_text(json.dumps(h,indent=2)+"\n")
    report=await evaluate(MockProvider(),out/"mock_evaluation")
    import shutil
    from researchroots.assessments import AgentAnswer
    shutil.copy2(out/"mock_evaluation/protocol/mcp_tool_schemas.json",ROOT/"evaluation/mcp_tool_schemas.json")
    (ROOT/"evaluation/agent_answer_schema.json").write_text(json.dumps(AgentAnswer.model_json_schema(),indent=2)+"\n")
    # Gemini guard intentionally remains unconfirmed: zero billable network calls.
    gemini=await run_agent("Find established candidates with evidence.",GeminiProvider(),out/"gemini_access_probe")
    local=await run_agent("Find established candidates with evidence.",OllamaProvider(timeout=3),out/"local_access_probe")
    fallback=await run_agent("Find established candidates with evidence.",FallbackProvider(GeminiProvider(),OllamaProvider(timeout=3)),out/"explicit_fallback_probe")
    return h,report,gemini,local,fallback


def main():
    stamp=datetime.now(ZoneInfo("America/New_York")).strftime("%Y%m%d_%H%M%S_%f")
    out=ROOT/"experiments"/("stage4_verified_"+stamp);out.mkdir(parents=True)
    integrity=baseline_integrity()
    tests=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s","tests","-v"],cwd=ROOT,capture_output=True,text=True)
    (out/"tests.txt").write_text(tests.stdout+tests.stderr)
    if tests.returncode:
        print(tests.stdout+tests.stderr);raise SystemExit(tests.returncode)
    h,report,gemini,local,fallback=asyncio.run(evidence(out))
    import importlib.metadata
    result={"date":datetime.now(ZoneInfo("America/New_York")).isoformat(),"directory":str(out.relative_to(ROOT)),
            "baseline_integrity":integrity,"test_exit_code":tests.returncode,
            "versions":{n:importlib.metadata.version(n) for n in ("mcp","pydantic","pydantic-settings","networkx","httpx")},
            "protocol_passed":report["protocol_passed"],"protocol_total":report["protocol_total"],
            "mock_agent_passed":report["agent_task_passed"],"mock_agent_total":report["agent_task_total"],
            "mock_valid_tool_call_rate":report["valid_tool_call_rate"],"mock_structured_validity":report["structured_output_validity"],
            "mock_mean_task_latency_s":report["mean_task_latency_s"],
            "real_model_quality_evaluations":0,"model_evaluation_note":"No confirmed free Gemini access or installed local model; only blocked-access probes and software tests.",
            "gemini_probe":gemini["metrics"],"local_probe":local["metrics"],"fallback_probe":fallback["metrics"],
            "paid_services_used":False,"ttft":None,"real_model_token_usage":None,"unsupported_factual_claims":None,
            "semantic_review":"pending humans; never replaced by mock scores","health":h}
    (ROOT/"experiments/STAGE4_RESULTS.json").write_text(json.dumps(result,indent=2)+"\n")
    baseline_integrity()
    print(json.dumps({k:result[k] for k in ("directory","protocol_passed","protocol_total","mock_agent_passed","mock_agent_total","real_model_quality_evaluations")},indent=2))


if __name__=="__main__":main()
