"""Real HTTP/container rehearsals, serialized after the frozen local evaluation."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import time
import urllib.error
import urllib.request
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'experiments/recovery';OUT.mkdir(parents=True,exist_ok=True)
# No new inference while the quality evaluation is active.
while not (ROOT/'experiments/stage41_qwen_frozen/measurements.json').exists():time.sleep(2)

def request(url,data=None,timeout=600):
    req=urllib.request.Request(url,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    start=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=timeout) as r:status=r.status;payload=json.load(r)
    except urllib.error.HTTPError as exc:status=exc.code;payload=json.loads(exc.read())
    except Exception as exc:return {'status':None,'error_type':type(exc).__name__,'seconds':time.monotonic()-start}
    return {'status':status,'body':payload,'seconds':time.monotonic()-start}

def save(name,data):
    (OUT/(name+'.json')).write_text(json.dumps(data,indent=2)+'\n')

# Rebuild edited generic provider and start exactly the release images.
start=time.monotonic()
log=subprocess.run(['sh','scripts/compose.sh','build'],cwd=ROOT,capture_output=True,text=True)
(OUT/'release_build.log').write_text(log.stdout+log.stderr)
if log.returncode:raise SystemExit('Release build failed; see log')
request('http://127.0.0.1:11434/api/generate',{'model':'qwen3:1.7b','keep_alive':0})
subprocess.run(['sh','scripts/compose.sh','stop'],cwd=ROOT,check=True,capture_output=True)
start=time.monotonic();stamp=datetime.now(timezone.utc).isoformat()
up=subprocess.run(['sh','scripts/compose.sh','up','-d','--no-build'],cwd=ROOT,capture_output=True,text=True)
health=None
for _ in range(90):
    probe=request('http://127.0.0.1:8000/ready',timeout=5)
    if probe['status']==200:health=probe;break
    time.sleep(1)
save('cold_services',{'started_at_utc':stamp,'command':'sh scripts/compose.sh up -d --no-build','conditions':'Both application services stopped, model unloaded; VM and prebuilt images retained. Not clean-machine installation.','healthy_seconds':time.monotonic()-start if health else None,'returncode':up.returncode,'probe':health})
query='Use rank_candidates to select one established seminal-paper candidate in model-based reinforcement learning, then read its paper details and assess its methodological contribution using exact abstract evidence. Do not claim verified originality. No relationship claim is required.'
# Model deliberately cold: first complete app request measures load plus task time.
cold=request('http://127.0.0.1:8000/analyze',{'provider':'local','query':query})
save('cold_first_task',{'time_utc':datetime.now(timezone.utc).isoformat(),'request':{'provider':'local','query':query},'result':cold,'ttft_s':None,'ttft_reason':'Nonstreaming complete agent boundary; separate streaming probe below.'})

# A: controlled unavailable primary URL, then same-API laptop. No cloud exists.
start=time.monotonic();primary=request('http://127.0.0.1:65530/ready',timeout=2)
local_ready=request('http://127.0.0.1:8000/ready',timeout=5);switch=time.monotonic()-start
same_api=request('http://127.0.0.1:8000/analyze',{'provider':'gemini','query':query})
save('recovery_a',{'time_utc':datetime.now(timezone.utc).isoformat(),'experiment':'Simulated unavailable cloud-agent URL; actual local container endpoint. No cloud was deployed.','primary_probe':primary,'local_ready':local_ready,'infrastructure_switch_s':switch,'same_api_task':same_api,'complete_recovery_s':time.monotonic()-start,'recovery_success':same_api.get('status')==200,'blocker':'Gemini credentials and free-quota evidence unavailable; infrastructure switch is not complete task recovery.'})
# B: genuine controlled provider unavailability (missing credentials), actual Qwen.
start=time.monotonic();fallback=request('http://127.0.0.1:8000/analyze',{'provider':'gemini','fallback':True,'query':query})
answer=fallback.get('body',{}).get('answer')
usable=bool(fallback.get('status')==200 and answer and any(not a['abstained'] and a['supporting_evidence'] for a in answer.get('assessments',[])))
save('recovery_b',{'time_utc':datetime.now(timezone.utc).isoformat(),'experiment':'Controlled Gemini unavailability via absent credentials; no paid API/outage asserted; real local fallback model and MCP HTTP.','request':{'provider':'gemini','fallback':True,'query':query},'result':fallback,'complete_recovery_s':time.monotonic()-start,'usable_result':usable,'under_60_seconds_and_usable':usable and fallback['seconds']<60,'semantic_review':'pending human review'})
# Streaming cold model probe, separate workload, not substituted for agent TTFT.
request('http://127.0.0.1:11434/api/generate',{'model':'qwen3:1.7b','keep_alive':0})
body={'model':'qwen3:1.7b','messages':[{'role':'user','content':'In one short sentence, explain why a citation count does not establish scientific originality.'}],'stream':True,'think':False,'options':{'temperature':0,'seed':7,'num_ctx':8192,'num_predict':128}}
req=urllib.request.Request('http://127.0.0.1:11434/api/chat',data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
start=time.monotonic();first=None;chunks=[];last={}
with urllib.request.urlopen(req,timeout=180) as stream:
    for line in stream:
        row=json.loads(line);last=row
        if row.get('message',{}).get('content'):
            if first is None:first=time.monotonic()-start
            chunks.append(row['message']['content'])
save('cold_stream_probe',{'time_utc':datetime.now(timezone.utc).isoformat(),'request':body,'conditions':'Model explicitly unloaded before request; VM/services running; small independent one-sentence probe.','ttft_content_s':first,'complete_s':time.monotonic()-start,'text':''.join(chunks),'usage':{k:last.get(k) for k in ['prompt_eval_count','eval_count','load_duration','prompt_eval_duration','eval_duration','total_duration']}})
print('Recovery experiments complete',flush=True)
