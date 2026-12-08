"""One real full Docker fallback request, plus a separate controlled failure."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess,time,urllib.request,urllib.error
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'experiments/sprint';out.mkdir(exist_ok=True)
# Wait for evaluation to finish, avoiding concurrent inference during comparison.
while not (ROOT/'experiments/sprint_compact_frozen/measurements.json').exists():time.sleep(1)
cmd=['sh','scripts/compose.sh'];start=time.monotonic()
build=subprocess.run(cmd+['up','-d','--build'],cwd=ROOT,capture_output=True,text=True)
(out/'docker_start.log').write_text(build.stdout+build.stderr)
if build.returncode:raise SystemExit('Build failed, see log')
for _ in range(60):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=3) as f:ready=json.load(f)
        break
    except Exception:time.sleep(1)
else:raise SystemExit('Readiness failed')
startup=time.monotonic()-start
query='Find one established candidate in model-based reinforcement learning, read its abstract and cautiously report its contribution with source evidence.'
# Controlled primary failure: blocked Gemini request, then explicit compact mode.
start=time.monotonic();stamp=datetime.now(timezone.utc).isoformat()
def post(path,body):
    req=urllib.request.Request('http://127.0.0.1:8000'+path,data=json.dumps(body).encode(),headers={'Content-Type':'application/json'})
    t=time.monotonic()
    try:
        with urllib.request.urlopen(req,timeout=65) as f:status=f.status;response=json.load(f)
    except urllib.error.HTTPError as e:status=e.code;response=json.loads(e.read())
    return {'status':status,'seconds':time.monotonic()-t,'body':response}
primary=post('/analyze',{'provider':'gemini','query':query})
fallback=post('/compact',{'query':query})
a=fallback['body'].get('answer')
usable=bool(a and any(not x['abstained'] and x['supporting_evidence'] for x in a['assessments']) and fallback['body']['metrics']['evidence_checks_pass'])
r={'started_at_utc':stamp,'conditions':'Prebuilt/local VM already running; service image rebuilt with new opt-in /compact route. Model warm after separate evaluation. Controlled Gemini unavailability from missing credentials; not a measured Google outage.','command':'sh scripts/compose.sh up -d --build','build_and_service_ready_seconds':startup,'ready':ready,'primary':primary,'compact':fallback,'complete_switch_and_task_s':time.monotonic()-start,'operational_usable_nonabstained_answer':usable,'usable_under_60_seconds':usable and time.monotonic()-start<60,'semantic_review':'Human review pending; schema/exact-source validation does not verify contribution category or originality.'}
(out/'docker_rehearsal.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({k:v for k,v in r.items() if k not in ['primary','compact']},indent=2))
