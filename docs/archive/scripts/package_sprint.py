"""Package the improved deliverables under a new filename; never replace baseline."""
import hashlib,json,os,re,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
W=Path(os.getenv('WEEK12_DIR',ROOT.parent/'Week12_Student_Package'))
required=['deploy_lab.py','REPORT.md','loadtest_results.json','week12_selfcheck_report.txt']
files=[W/n for n in required]+[p for p in (W/'deploy').rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix not in ['.pyc','.zip']]
omit={'deploy/submission_manifest.json','deploy/stage2_rehearsal.json','deploy/rehearsal.json','deploy/rehearse_failure.py'}
files=[p for p in files if str(p.relative_to(W)) not in omit]
for p in files:
    if p.name in ['.env','gemini_quota.json','selfcheck.py','shop.py','toyserve.py'] or '.venv' in p.parts:raise RuntimeError('Private/protected file in ZIP plan: '+str(p.relative_to(W)))
    if p.suffix in ['.json','.md','.py','.txt','.yaml'] and re.search(r'AIza[0-9A-Za-z_-]{30,}',p.read_text(errors='ignore')):raise RuntimeError('Credential-like pattern detected; value suppressed')
manifest={str(p.relative_to(W)):hashlib.sha256(p.read_bytes()).hexdigest() for p in files}
(W/'deploy/submission_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n');files.append(W/'deploy/submission_manifest.json')
zpath=Path(os.getenv('SPRINT_ZIP',W/'ResearchRoots_Week12_Improved_20261202.zip'))
with zipfile.ZipFile(zpath,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
    for p in sorted(files):z.write(p,p.relative_to(W))
with zipfile.ZipFile(zpath) as z:
    assert z.testzip() is None;assert len(z.namelist())==len(set(z.namelist()))
    assert set(n for n in z.namelist() if '/' not in n)==set(required)
    assert all(hashlib.sha256(z.read(n)).hexdigest()==h for n,h in manifest.items())
print(json.dumps({'zip':str(zpath),'sha256':hashlib.sha256(zpath.read_bytes()).hexdigest(),'bytes':zpath.stat().st_size,'files':len(files),'top_level_deliverables_exact':True,'archive_manifest_verified':True,'no_credentials_or_provided_grader_files':True},indent=2))
