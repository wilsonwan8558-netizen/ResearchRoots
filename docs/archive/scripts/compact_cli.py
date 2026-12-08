"""Explicit local fallback CLI, no change to primary CLI or provider."""
import argparse,asyncio,json
from researchroots.compact_fallback import CompactQwen,run_compact
p=argparse.ArgumentParser();p.add_argument('--query',required=True);p.add_argument('--output-dir',required=True);a=p.parse_args()
r=asyncio.run(run_compact(a.query,CompactQwen(),a.output_dir))
print(json.dumps(r,indent=2));raise SystemExit(0 if r['answer'] else 1)
