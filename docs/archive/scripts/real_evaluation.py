"""Run unchanged acceptance checks; add measurements without grading changes."""
import asyncio
from datetime import datetime,timezone
import json
from pathlib import Path
import statistics
import subprocess
import time
import urllib.request
from researchroots import evaluation
from researchroots.providers import OllamaProvider
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'experiments/stage41_qwen_frozen'
async def main():
    # Serialize inference with the independent smoke process, avoiding queue latency.
    while not (ROOT/'experiments/stage41_local_smoke_regenerate/result.json').exists():await asyncio.sleep(1)
    samples=[];done=asyncio.Event()
    async def monitor():
        while not done.is_set():
            try:
                raw=subprocess.check_output(['ps','-axo','pid,rss,comm'],text=True)
                processes=[]
                for line in raw.splitlines()[1:]:
                    parts=line.split(None,2)
                    if len(parts)==3 and 'ollama' in parts[2].lower():processes.append({'pid':int(parts[0]),'rss_kib':int(parts[1]),'command':parts[2]})
                samples.append({'time_utc':datetime.now(timezone.utc).isoformat(),'processes':processes,'sum_rss_bytes':sum(p['rss_kib']*1024 for p in processes)})
            except Exception as exc:samples.append({'error_type':type(exc).__name__})
            await asyncio.sleep(2)
    original=evaluation.run_agent
    async def measured(*args,**kwargs):
        print('START',Path(args[2]).name,datetime.now(timezone.utc).isoformat(),flush=True)
        result=await original(*args,**kwargs)
        print('DONE',Path(args[2]).name,result['metrics']['status'],round(result['metrics']['wall_seconds'],2),flush=True)
        return result
    evaluation.run_agent=measured
    task=asyncio.create_task(monitor());start=datetime.now(timezone.utc).isoformat()
    try:report=await evaluation.evaluate(OllamaProvider(timeout=120,retries=1),out)
    finally:
        done.set();await task
        out.mkdir(parents=True,exist_ok=True)
        (out/'memory_samples.json').write_text(json.dumps({'sampling_interval_s':2,'scope':'Sum of Ollama server and runner process RSS. Not unique physical GPU memory; sampled maximum, not instantaneous peak.','samples':samples,'max_sampled_rss_bytes':max((s.get('sum_rss_bytes',0) for s in samples),default=0)},indent=2)+'\n')
    rows=[];reviews=[]
    for case in report['cases']:
        r=json.loads((out/case['id']/'result.json').read_text());a=r['answer'];m=r['metrics']
        rows.append({'id':case['id'],'passed':case['passed'],'accepted_output':m['status']=='ok','abstained':a['abstained'] if a else None,'model_calls':m['model_calls'],'evidence_valid':m['evidence_checks_pass'],'latency_s':m['wall_seconds'],'input_tokens':m['input_tokens'],'output_tokens':m['output_tokens']})
        reviews.append({'case':case['id'],'answer':a,'trace_file':str(Path(case['id'])/'trace.jsonl'),'review_status':'pending human review','questions':['Does the evidence support the claimed contribution?','Is novelty language appropriately uncertain?','Are free-text factual claims supported?']})
    lat=sorted(r['latency_s'] for r in rows)
    extra={'started_at_utc':start,'finished_at_utc':datetime.now(timezone.utc).isoformat(),'cases':rows,'accepted_abstention_count':sum(r['abstained'] is True for r in rows),'accepted_output_count':sum(r['accepted_output'] for r in rows),'valid_evidence_rate_all_tasks':sum(r['evidence_valid'] for r in rows)/len(rows),'input_tokens':sum(r['input_tokens'] or 0 for r in rows),'output_tokens':sum(r['output_tokens'] or 0 for r in rows),'model_calls':sum(r['model_calls'] for r in rows),'p50_latency_s':statistics.median(lat),'p95_latency_nearest_rank_s':lat[-1],'mean_task_seconds':statistics.mean(lat),'sequential_tasks_per_minute':60/statistics.mean(lat),'gemini_requests':0,'actual_api_spend_usd':0,'semantic_review':'pending; unsupported free-text claims not automatically measurable'}
    (out/'measurements.json').write_text(json.dumps(extra,indent=2)+'\n');(out/'human_review.json').write_text(json.dumps(reviews,indent=2)+'\n')
    print(json.dumps({k:v for k,v in report.items() if k!='cases'}),flush=True)
asyncio.run(main())
