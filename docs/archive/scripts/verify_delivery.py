"""Read-only guard for protected code, frozen tests and artifact consistency."""
import ast
import hashlib
import json
import os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
WEEK12=Path(os.getenv('WEEK12_DIR',ROOT.parent/'Week12_Student_Package'))
before=json.loads((ROOT/'delivery_before.json').read_text())
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
checks={}
for name in ['toyserve.py','shop.py','selfcheck.py','loadtest_results.json']:
    checks['week12_'+name]=digest(WEEK12/name)==before['week12'][name]
original=json.loads((ROOT/'checkpoints/week12_original_code.json').read_text())
b=ast.parse((WEEK12/'deploy_lab.py').read_text())
functions={n.name:ast.dump(n,include_attributes=False) for n in b.body if isinstance(n,ast.FunctionDef)}
config=next(ast.literal_eval(n.value) for n in b.body if isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id=='CONFIG' for x in n.targets))
checks['functions_A_C_unchanged']=hashlib.sha256(json.dumps(functions,sort_keys=True).encode()).hexdigest()==original['functions_sha256']
checks['config_unchanged']=config==original['CONFIG']
checks['frozen_evaluation_unchanged']=digest(ROOT/'evaluation/cases.json')==(ROOT/'evaluation/cases.sha256').read_text().split()[0]
checks['tool_schemas_unchanged']=json.loads((ROOT/'evaluation/mcp_tool_schemas.json').read_text())==json.loads((ROOT/'experiments/http_protocol/mcp_tool_schemas.json').read_text())
report={'checks':checks,'all_passed':all(checks.values())}
(ROOT/'experiments/delivery_checks.json').write_text(json.dumps(report,indent=2)+'\n')
print(json.dumps(report,indent=2))
if not report['all_passed']:raise SystemExit(1)
