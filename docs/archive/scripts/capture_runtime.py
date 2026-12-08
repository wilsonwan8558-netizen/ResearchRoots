"""Safe installation facts, no environment or credential dumps."""
from datetime import datetime,timezone
import json
from pathlib import Path
import shutil
import subprocess
import urllib.request
ROOT=Path(__file__).resolve().parents[1]
r={'timestamp_utc':datetime.now(timezone.utc).isoformat(),'hardware':{'chip':'Apple A18 Pro','memory_gib':8,'source':'prior system_profiler safe-field observation'},'runtime_paths':{x:shutil.which(x) for x in ['ollama','docker','docker-compose','colima']},'cloud_deployed':False,'api_requests_made':0}
for name,cmd in {'ollama':['ollama','--version'],'docker':['docker','--version'],'compose':['docker-compose','version'],'colima':['colima','version']}.items():
 p=subprocess.run(cmd,text=True,capture_output=True);r[name]=p.stdout.strip()
with urllib.request.urlopen('http://127.0.0.1:11434/api/tags') as f:r['model_tags']=json.load(f)
r['images']=[]
for image in ['researchroots-agent:checkpoint','researchroots-mcp:checkpoint']:
    info=json.loads(subprocess.check_output(['docker','image','inspect',image],text=True))[0]
    r['images'].append({'tag':image,'id':info['Id'],'architecture':info['Architecture'],'os':info['Os'],'bytes':info['Size']})
(ROOT/'experiments/deployment_runtime.json').write_text(json.dumps(r,indent=2)+'\n')
