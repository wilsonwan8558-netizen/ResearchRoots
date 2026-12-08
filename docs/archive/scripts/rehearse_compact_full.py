"""Actual cold local Docker experiment: ranks, semantic summaries and graph."""
from datetime import datetime,timezone
import json,subprocess,time,urllib.request,urllib.error
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'experiments/sprint';out.mkdir(exist_ok=True)
while not (ROOT/'experiments/sprint_compact_frozen_v2/measurements.json').exists():time.sleep(1)
cmd=['sh','scripts/compose.sh']
def request(url,body=None,timeout=65):
    req=urllib.request.Request(url,data=json.dumps(body).encode() if body is not None else None,headers={'Content-Type':'application/json'})
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=timeout) as f:status=f.status;response=json.load(f)
    except urllib.error.HTTPError as e:status=e.code;response=json.loads(e.read())
    except Exception as e:return {'status':None,'seconds':time.monotonic()-start,'error_type':type(e).__name__}
    return {'status':status,'seconds':time.monotonic()-start,'body':response}
build=subprocess.run(cmd+['build'],cwd=ROOT,capture_output=True,text=True,timeout=180)
(out/'docker_build_v2.log').write_text(build.stdout+build.stderr)
if build.returncode:raise SystemExit('Build failed')
request('http://127.0.0.1:11434/api/generate',{'model':'qwen3:1.7b','keep_alive':0})
subprocess.run(cmd+['stop'],cwd=ROOT,check=True,capture_output=True,timeout=30)
start=time.monotonic();stamp=datetime.now(timezone.utc).isoformat()
subprocess.run(cmd+['up','-d','--no-build'],cwd=ROOT,check=True,capture_output=True,timeout=45)
for _ in range(30):
    health=request('http://127.0.0.1:8000/ready',timeout=3)
    if health['status']==200:break
    time.sleep(1)
startup=time.monotonic()-start
query='Find one established model-based reinforcement learning candidate, inspect its abstract and report its contribution cautiously with source evidence.'
recovery_start=time.monotonic()
primary=request('http://127.0.0.1:8000/analyze',{'provider':'gemini','query':query})
first=request('http://127.0.0.1:8000/compact',{'query':query})
recovery=time.monotonic()-recovery_start
second=request('http://127.0.0.1:8000/compact',{'query':'Identify one emerging model-based reinforcement learning candidate, inspect its abstract, summarize its contribution and explain evidence limitations.'})
answer=first.get('body',{}).get('answer');paper_id=answer['assessments'][0]['paper_id'] if answer and answer.get('assessments') else None
third=request('http://127.0.0.1:8000/compact',{'query':'Use get_citation_graph for '+paper_id+'. Report a verified directed citation and its limitations.'}) if paper_id else {'status':None,'reason':'No candidate from first task'}
def semantic_usable(r):
    a=r.get('body',{}).get('answer')
    return bool(r.get('status')==200 and a and any(not x['abstained'] and x['supporting_evidence'] for x in a['assessments']) and r['body']['metrics']['evidence_checks_pass'])
full=bool(semantic_usable(first) and semantic_usable(second) and third.get('body',{}).get('answer',{}).get('relationships'))
result={'started_at_utc':stamp,'conditions':'VM and prebuilt images retained. Both app services stopped; Qwen explicitly unloaded. This is not a clean-machine installation or group/presenter rehearsal. Real source snapshot, local model, Docker agent and MCP HTTP.','command':'sh scripts/compose.sh up -d --no-build','service_ready_seconds':startup,'health':health,'controlled_primary_failure':primary,'tasks':[first,second,third],'switch_plus_first_cold_task_s':recovery,'first_nonabstained_grounded':semantic_usable(first),'first_usable_under_60_seconds':semantic_usable(first) and recovery<60,'three_task_workflow_complete':full,'total_from_services_stopped_seconds':time.monotonic()-start,'agent_ttft_s':None,'semantic_caveat':'Operational validity/exact source grounding only; category/novelty/foundational correctness pending human review. Some model categories were suspect in the evaluation.'}
(out/'full_cold_docker_rehearsal.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ['tasks','controlled_primary_failure','health']},indent=2))
