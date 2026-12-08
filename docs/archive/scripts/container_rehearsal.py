"""Measure genuine stopped-container startup; does not claim a cold VM install."""
from datetime import datetime,timezone
import json
from pathlib import Path
import subprocess
import time
import urllib.request
root=Path(__file__).resolve().parents[1];out=root/'experiments/container_cold';out.mkdir(parents=True,exist_ok=True)
cmd=['sh',str(root/'scripts/compose.sh')]
subprocess.run(cmd+['stop'],check=True,capture_output=True)
start=time.monotonic();stamp=datetime.now(timezone.utc).isoformat()
r=subprocess.run(cmd+['up','-d','--no-build'],text=True,capture_output=True)
(out/'startup.log').write_text(r.stdout+r.stderr)
health=None;error=None
for _ in range(90):
    try:
        with urllib.request.urlopen('http://127.0.0.1:8000/ready',timeout=5) as response:health=json.load(response)
        break
    except Exception as exc:error=type(exc).__name__;time.sleep(1)
result={'started_at_utc':stamp,'command':'sh scripts/compose.sh up -d --no-build','conditions':'Both application services stopped; Colima VM and prebuilt images retained; not a clean-machine installation. Model state measured separately.','startup_returncode':r.returncode,'seconds_until_ready':time.monotonic()-start if health else None,'health':health,'last_error_type':error,'cloud_deployed':False}
(out/'startup.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
