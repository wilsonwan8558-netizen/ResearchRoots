"""Bundle required Week12 deliverables and their actual runtime dependencies."""
from datetime import datetime
from zoneinfo import ZoneInfo
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import zipfile
ROOT=Path(__file__).resolve().parents[1];W=Path(os.getenv('WEEK12_DIR',ROOT.parent/'Week12_Student_Package'))
app=W/'deploy/app';app.mkdir(parents=True,exist_ok=True)
for name in ['src','tests','config','evaluation','checkpoints','data/snapshots']:
    shutil.copytree(ROOT/name,app/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','*.pyc','gemini_quota.json'))
for name in ['Dockerfile','compose.yaml','.dockerignore','.gitignore','.env.example','pyproject.toml','requirements.txt','requirements-stage4.lock.txt','DEPLOYMENT_RUN.md','DEPLOYMENT_RUNBOOK.md','STAGE41_6_REPORT.md','DEMO_PLAN.md']:
    shutil.copy2(ROOT/name,app/name)
(app/'scripts').mkdir(exist_ok=True)
shutil.copy2(ROOT/'scripts/compose.sh',app/'scripts/compose.sh')
# Keep referenced measured paths available in the embedded app as well as TA's concise evidence tree.
for source,dest in [('experiments/stage41_qwen_frozen','qwen'),('experiments/recovery','recovery'),('experiments/http_protocol','http_protocol')]:
    shutil.copytree(ROOT/source,W/'deploy/evidence'/dest,dirs_exist_ok=True)
    shutil.copytree(ROOT/source,app/source,dirs_exist_ok=True)
for name in ['deployment_costs.json','deployment_integrity.json','deployment_runtime.json','delivery_checks.json','real_evaluation_versions.json','deployment_unit_tests.txt','model_usage_ledger.json','packaging_validation.json','deployment_health.json']:
    shutil.copy2(ROOT/'experiments'/name,W/'deploy/evidence'/name)
# Explicitly include actual failed smoke evidence, not merely successful cases.
for name in ['stage41_local_smoke_original','stage41_local_smoke_repair','stage41_local_smoke_regenerate']:
    source=ROOT/'experiments'/name
    if source.exists():shutil.copytree(source,W/'deploy/evidence'/name,dirs_exist_ok=True)
shutil.copy2(ROOT/'STAGE41_6_REPORT.md',W/'deploy/evidence/RESEARCHROOTS_REPORT.md')
required=['deploy_lab.py','REPORT.md','loadtest_results.json','week12_selfcheck_report.txt']
# Required top-level deliverables plus deploy/. Do not ship pristine provided grader/toy source.
files=[W/n for n in required]+[p for p in (W/'deploy').rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix!='.pyc']
# Omit old Stage2 scratch experiments/plans superseded by current evidence.
omit={'deploy/submission_manifest.json','deploy/stage2_rehearsal.json','deploy/rehearsal.json','deploy/rehearse_failure.py'}
files=[p for p in files if str(p.relative_to(W)) not in omit]
for p in files:
    rel=p.relative_to(W)
    if p.name=='.env' or p.name=='gemini_quota.json' or '.venv' in rel.parts:raise RuntimeError('Private runtime file would enter archive')
    if p.suffix in ['.json','.md','.py','.txt','.yaml']:
        text=p.read_text(errors='ignore')
        if re.search(r'AIza[0-9A-Za-z_-]{30,}',text):raise RuntimeError('Credential-like pattern detected; file withheld: '+str(rel))
manifest={str(p.relative_to(W)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(W/'deploy/submission_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');files.append(W/'deploy/submission_manifest.json')
archive=Path(os.getenv('RESEARCHROOTS_ZIP_PATH',W/'ResearchRoots_Week12_Submission_20261201.zip'))
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(files):z.write(p,p.relative_to(W))
with zipfile.ZipFile(archive) as z:
    assert z.testzip() is None
    assert not any(Path(n).name in ['toyserve.py','shop.py','selfcheck.py'] for n in z.namelist())
    assert set(n for n in z.namelist() if '/' not in n)==set(required)
print(json.dumps({'zip':str(archive),'files':len(files),'bytes':archive.stat().st_size,'sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),'credentials_scan':'no Gemini-key-like patterns, .env or live quota file included; no credential values printed','provided_files_excluded':True},indent=2))
