"""Alternate runner injection; executes the original frozen checker verbatim."""
import asyncio
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
import statistics
from researchroots import evaluation
from researchroots.compact_fallback import CompactQwen,run_compact
ROOT=Path(__file__).resolve().parents[1]
async def main():
    out=ROOT/'experiments/sprint_compact_frozen_v2'
    original=evaluation.run_agent
    async def measured(*args,**kwargs):
        print('START',Path(args[2]).name,flush=True)
        result=await run_compact(*args,**kwargs)
        print('DONE',Path(args[2]).name,result['metrics']['status'],round(result['metrics']['wall_seconds'],3),flush=True)
        return result
    evaluation.run_agent=measured
    try:r=await evaluation.evaluate(CompactQwen(),out)
    finally:evaluation.run_agent=original
    suite,_=evaluation.frozen_suite();semantic={c['id'] for c in suite['cases'] if c.get('requires_nonabstained_analysis')}
    cases=[];review=[]
    for c in r['cases']:
        result=json.loads((out/c['id']/'result.json').read_text());a=result['answer'];m=result['metrics']
        cases.append({'id':c['id'],'passed':c['passed'],'semantic_task':c['id'] in semantic,'abstained':a['abstained'] if a else None,'degraded':m['degraded_numerical_only'],'seconds':m['wall_seconds'],'model_calls':m['model_calls'],'input_tokens':m['input_tokens'],'output_tokens':m['output_tokens']})
        review.append({'case':c['id'],'answer':a,'review_status':'pending human review','note':'Exact quote spans are selected by the model from source and inserted by deterministic formatter; free-text claims/category are not automatically verified.'})
    totals={'utc_finished':datetime.now(timezone.utc).isoformat(),'mode':'Separate deterministic MCP pipeline + compact Qwen semantics; original primary agent unchanged','acceptance_checker_sha256':hashlib.sha256((ROOT/'src/researchroots/evaluation.py').read_bytes()).hexdigest(),
            'compact_source_sha256':hashlib.sha256((ROOT/'src/researchroots/compact_fallback.py').read_bytes()).hexdigest(),'suite_sha256':r['suite_sha256'],'cases':cases,'semantic_task_passed':sum(c['passed'] for c in cases if c['semantic_task']),'semantic_task_total':len(semantic),'informational_or_abstention_task_passed':sum(c['passed'] for c in cases if not c['semantic_task']),
            'accepted_outputs':sum(c['abstained'] is not None for c in cases),'accepted_abstentions':sum(c['abstained'] is True for c in cases),'degraded_count':sum(c['degraded'] for c in cases),'input_tokens':sum(c['input_tokens'] for c in cases),'output_tokens':sum(c['output_tokens'] for c in cases),'model_calls':sum(c['model_calls'] for c in cases),'p50_latency_s':statistics.median(c['seconds'] for c in cases),'p95_nearest_rank_latency_s':max(c['seconds'] for c in cases),'caveat':'Pipeline/tool policy, prompt, output schema and context budget differ; comparison measures systems, not model-only quality. Tool validity is deterministic-workflow validity. No degraded result is put in answer or counted as semantic success.'}
    (out/'measurements.json').write_text(json.dumps(totals,indent=2)+'\n');(out/'human_review.json').write_text(json.dumps(review,indent=2)+'\n')
    print(json.dumps({k:v for k,v in r.items() if k!='cases'},indent=2))
asyncio.run(main())
