"""Generate delivery prose/arithmetic strictly from recorded local measurements."""
from datetime import datetime
from zoneinfo import ZoneInfo
import json
import os
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
W=Path(os.getenv('WEEK12_DIR',ROOT.parent/'Week12_Student_Package'))
def read(p):return json.loads((ROOT/p).read_text())
r=read('experiments/stage41_qwen_frozen/evaluation_results.json');m=read('experiments/stage41_qwen_frozen/measurements.json');mem=read('experiments/stage41_qwen_frozen/memory_samples.json')
cold=read('experiments/recovery/cold_services.json');first=read('experiments/recovery/cold_first_task.json');a=read('experiments/recovery/recovery_a.json');b=read('experiments/recovery/recovery_b.json');stream=read('experiments/recovery/cold_stream_probe.json')
d=read('config/deployment_assumptions.json');integrity=read('experiments/deployment_integrity.json')
meanin=m['input_tokens']/12;meanout=m['output_tokens']/12;mean_calls=m['model_calls']/12
paid=(meanin*.30+meanout*2.50)/1000
prices=d['prices_usd'];month=prices['gpu_h100_sxm_single_hour']*720
budget={'scope':'planning upper bounds, not actual usage','max_attempts_per_task':8*2,'frozen_evaluation_attempts_max':12*8*2,'smoke_attempts_max':8*2,'demo_rehearsal_attempts_max':3*4*8*2,'reserve_requests':80,'total_remaining_requests_required_worst_case':12*16+16+12*16+80,'nominal_evaluation_calls_using_qwen_mean':12*mean_calls,'nominal_demo_calls_using_qwen_mean':12*mean_calls,'gemini_account_remaining':None,'headroom':None,'gemini_requests_made':0,'paid_api_token_consumption':0,'note':'Qwen calls/tokens are a workload proxy, not Gemini measurements. Failed tasks are included; successful Gemini tasks may cost more. 12 protocol cases make no model calls.'}
cost={'price_checked_local':'2026-12-01','actual_api_spend_usd':0,'gemini_generation_requests':0,'gemini_input_output_tokens':0,'qwen_evaluation_input_tokens':m['input_tokens'],'qwen_evaluation_output_tokens':m['output_tokens'],'measured_qwen_mean_calls_task':mean_calls,'measured_qwen_mean_input_task':meanin,'measured_qwen_mean_output_task':meanout,'paid_gemini_proxy_usd_1k_tasks':paid,'proxy_limitation':'Ollama tokenizer and failed/abstained tasks; not a successful Gemini cost measurement. Assumes no thinking tokens or additional service charges.','course_workload_uncached_usd_1k':23.22,'grader_cached_token_only_usd_1k':8.37,'cache_storage_excluded':True,'cache_achieved':False,'gpu_hour':4.89,'gpu_toy_capacity_tasks_hr':4920,'gpu_toy_busy_usd_1k':1000*4.89/4920,'gpu_toy_quarter_utilization_usd_1k':1000*4.89/(4920*.25),'gpu_month_720_hours':month,'gpu_breakeven_course_uncached_tasks_month':month/(23.22/1000),'gpu_breakeven_grader_cached_tasks_month':month/(8.37/1000),'gpu_breakeven_measured_workload_proxy_tasks_month':month/(paid/1000) if paid else None,'gpu_capacity_source':'simulator only, not measured H100 ResearchRoots throughput','expected_tasks_month_assumption':100,'gpu_usd_1k_at_100_tasks_month':month/100*1000,'local_kv_bytes_token':2*28*8*128*2,'local_kv_bytes_8192':2*28*8*128*2*8192,'local_ollama_sampled_peak_rss_bytes':mem['max_sampled_rss_bytes'],'request_budget':budget,'source_urls':d['price_sources']}
(ROOT/'experiments/deployment_costs.json').write_text(json.dumps(cost,indent=2)+'\n')
review_count=sum(bool(c.get('passed')) for c in r['cases']);accepted=m['accepted_output_count']
qtable=f"""| Metric | Gemini primary | Qwen qwen3:1.7b (real local) |
|---|---|---|
| Frozen agent task pass | Not run: key/quota unavailable | {r['agent_task_passed']}/12 ({r['agent_task_pass_rate']:.1%}) |
| Valid tool calls | Not measured | {r['valid_tool_call_rate']:.1%} ({sum(c['metrics']['valid_tool_calls'] for c in r['cases'])}/{sum(c['metrics']['tool_calls'] for c in r['cases'])} emitted calls) |
| Accepted structured/evidence-valid output | Not measured | {accepted}/12 |
| Accepted abstentions | Not measured | {m['accepted_abstention_count']}/{accepted} accepted outputs |
| Mean / p50 / p95 task latency | Not measured | {r['mean_task_latency_s']:.2f} / {m['p50_latency_s']:.2f} / {m['p95_latency_nearest_rank_s']:.2f} s |
| Model calls / input / output tokens | 0 actual | {m['model_calls']} / {m['input_tokens']} / {m['output_tokens']} |
| Error / timeout rate | Not measured | {r['error_rate']:.1%} / {r['timeout_rate']:.1%} |
| End-to-end TTFT | Not measured | Not measured (nonstreaming agent) |
"""
recovery=f"""Stopped-container startup: **{cold['healthy_seconds']:.3f} s** (VM/images already present, model unloaded). First cold complete-task request: **{first['result']['seconds']:.3f} s**, HTTP **{first['result']['status']}**. This is an actual task attempt; HTTP 503 means it did not recover usable analysis. Separate one-sentence cold Ollama stream probe TTFT **{stream['ttft_content_s']:.3f} s**, total **{stream['complete_s']:.3f} s**, load **{(stream['usage']['load_duration'] or 0)/1e9:.3f} s**; this smaller probe is not the full-agent TTFT.

Recovery A used a deliberately unreachable localhost primary URL (simulated cloud-host failure). Local readiness switch **{a['infrastructure_switch_s']:.3f} s**; same-Gemini task HTTP **{a['same_api_task']['status']}**, full recovery success **{a['recovery_success']}**, blocked by missing credentials/quota. Recovery B used genuine controlled Gemini credential unavailability, actual container-to-Ollama fallback and MCP: **{b['complete_recovery_s']:.3f} s**, HTTP **{b['result']['status']}**, usable source-grounded non-abstained result **{b['usable_result']}**, usable and under 60 seconds **{b['under_60_seconds_and_usable']}**. No claim of a measured Google outage or completed cloud deployment. JSON logs carry UTC timestamps; rehearsals were assistant-operated on December 1, 2026 America/New_York, not a clean-machine group rehearsal."""
summary=f'''# ResearchRoots — Stage 4.1–6 measured delivery

The local model, actual MCP transports and two application images are implemented and measured. Gemini comparison and successful same-API host recovery remain blocked. Frozen criteria and Stage 3 algorithms/data are unchanged. No paid service or cloud resource was used.

## Real evaluation

{qtable}

Evaluation conditions: local model already loaded after smoke attempts, one task at a time, application containers/2 GiB VM running. All four accepted outputs abstained; no accepted non-abstained contribution analysis was demonstrated.

12/12 frozen MCP protocol cases passed on stdio; {integrity['http_protocol_passed']}/{integrity['http_protocol_total']} passed over the actual HTTP MCP container. Software/protocol checks are not model-quality successes. No Week 11 harness was found. Frozen ResearchRoots suite SHA-256: {r['suite_sha256']}. All cases, per-case traces, token usage and metrics are in experiments/stage41_qwen_frozen/. human_review.json contains unreviewed semantic assessments; unsupported free-text claims remain unmeasured. Exact quote/citation validation is a syntactic evidence gate, not proof of originality or semantic truth.

A failed task can still produce valid tool calls. In A01, an accepted JSON answer responds to the repair instruction rather than the original research request. This is a concrete semantic weakness that the frozen syntactic checks do not measure; no acceptance criteria were changed to hide or fix it. Accepted abstention can be appropriate for missing data; it does not count as requested non-abstained analysis. The original smoke failed at 223.638 s. Two subsequent smoke attempts at 86.444 and 58.676 s were also rejected. Generic constrained repair preserves one-repair limits and removes rejected-answer anchoring; no test-specific answers or ranking changes were added. Failed attempts are retained.

## Actual model and memory

Ollama 0.40.19, qwen3:1.7b, Q4_K_M, 2,031,739,904 parameters; actual file 1,359,293,444 bytes. Digest {d['models']['fallback_digest']}. 28 layers, 8 KV heads, 128 head size; BF16 KV formula 2×28×8×128×2 = 114,688 bytes/token; 8,192 tokens reserve 939,524,096 bytes. Artifact file size includes quantization overhead; naive 4-bit parameter storage is only a lower bound. Native maximum context 40,960; configured context 8,192. Temperature 0, seed 7, think=false, nonstreaming, maximum output 2,048; native schema on the single repair.

Measured sampled maximum sum of Ollama process RSS: {mem['max_sampled_rss_bytes']/1024**3:.3f} GiB over 2-second samples. RSS can double-count shared memory and is not a separate GPU allocator peak. Ollama reports approximately 2.2 GB loaded allocation; 8 GiB unified laptop memory is shared with macOS and the 2 GiB Colima VM. Single active request; observed sequential task capacity {m['sequential_tasks_per_minute']:.3f}/minute counts failed tasks too, not validated-result goodput. No 10/100-user capacity is claimed for the real app.

## Cold start and recovery

{recovery}

## Cost and budget

Actual Gemini generation/API tokens: 0; API/model/cloud charges: $0. Local electricity was not measured. Paid Gemini proxy using Qwen workload tokens: ({meanin:.2f}×0.30 + {meanout:.2f}×2.50)/1000 = ${paid:.6f}/1,000 attempted tasks. Different tokenizer, thinking tokens and failed tasks prevent treating this as measured Gemini cost. Current standard Gemini prices $0.30/M input, $2.50/M output, cached input $0.03/M plus storage $1/M-token-hour, checked December 1, 2026 at https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite . Free context caching is unavailable; none was achieved.

The separate course workload 62,400 input/1,800 output tokens costs $23.22/1,000 uncached; the grader's hypothetical 55,000 cached tokens gives $8.37 excluding storage. CHOICE retains that explicitly conditional calculation, not an achieved production saving. Lambda single H100 SXM $4.89/hour (https://lambda.com/pricing), 720-hour month $3,520.80 including idle. Break-even = monthly GPU bill / API cost per task: {cost['gpu_breakeven_course_uncached_tasks_month']:,.0f} tasks/month uncached, {cost['gpu_breakeven_grader_cached_tasks_month']:,.0f} with the grader cache assumption. At assumed 100 tasks/month an always-on GPU is $35,208/1,000 tasks; do not rent it. H100 simulator throughput cannot establish Qwen or Gemini throughput.

Quota worst-case: 8 steps×2 HTTP attempts =16 requests/task; 12 agent cases=192, smoke=16, 3 demo tasks×4 runs=192, reserve=80; need 480 verified remaining requests for this conservative whole-day plan. Protocol cases use zero model calls. With measured Qwen mean {mean_calls:.3f} calls/task, nominal eval and nominal 12 demo tasks each need {12*mean_calls:.0f} calls, before retries. Gemini RPM/TPM/RPD/headroom are unknown, not assumed. Quota gate requires current (<24h) account evidence, paces every attempt and protects a reserve. Complete AI Studio setup in DEPLOYMENT_RUN.md; never enable billing to pass the checkpoint.

## Deployment and readiness

Agent→MCP streamable HTTP→frozen engine; model primary Gemini (conditional), local fallback Qwen through Ollama. Agent/MCP image definitions are shared across local/cloud plans. Measured images are Linux ARM64; a compatible cloud host or native architecture rebuild is required. AMD64 builds and cloud execution are unvalidated. Local loopback ports 8000/8001; six read-only tools, genuine offline snapshot; state volume retains run traces/quota ledger. Health requires real MCP discovery/ranking and explicitly separates model readiness. One command sh scripts/compose.sh up -d --build; detailed installation, request examples, tests, evaluation, stop commands and secrets handling in DEPLOYMENT_RUN.md.

Cloud Run requires billing enablement, unauthorized. Render Free evaluated but not provisioned: https://render.com/docs/free gives 750 shared service-hours/month, 15-minute idle sleep, about a minute wake, ephemeral disk. Two always-on services in 720 hours need 1,440>750; three-task short demos fit compute-hour arithmetic (e.g. two services×4 runs×1 hour=8 hours), but actual workspace remaining hours, bandwidth/build budgets, authentication and durable quota state must be checked before deployment. Same images do not make an unconfigured public endpoint safe or deployed. Cloud stretch is optional checkpoint work.

## Verification and remaining work

Final original Week12 self-check: 53/55; B5 missing qualifying evidence, B7 passes the explicitly hypothetical cached-token calculation. The extracted submission ZIP successfully started its bundled app and passed actual /ready without a neighboring source repository. No model-quality success is implied by this packaging check.

56 tests pass (30 baseline, 22 Stage 4, 4 new quota-safety checks). Stage 3 integrity: {integrity['stage3']['stage3_files_checked']} files checked, changed protected files {integrity['stage3']['changed']}; original archive preserved. Tool input/output schemas match the frozen export exactly. Week12 original CONFIG and A–C functions/protected provided files are preserved; new report/runbook/packaged actual runtime supplement the simulator.

Missing: Gemini key visibility and eligible project/model/quota evidence; original Week 11 harness/results; human semantic review; verified cloud account/deployment if choosing the stretch; successful complete <60-second recovery where measurements fail; each member's confirmed contributions/reflections; full 20-minute clean-laptop group rehearsal. DEMO_PLAN.md allocates all 20 minutes, four questions, proposed roles and planted failure. No individual reflections or contributions were invented.
'''
(ROOT/'STAGE41_6_REPORT.md').write_text(summary)
# Eight required report sections; no fake team contributions or reflections.
report=f'''# Week 12 deployment checkpoint: ResearchRoots

## 1. Team, roles and contributions

| Member | Proposed checkpoint role | Verified contribution status |
|---|---|---|
| Wilson | Coordination, evaluation; cost/cloud/reliability | User-supplied responsibility; personal completed work awaits confirmation |
| Ruihao | Academic collection/database/MCP; serving lead | User-supplied responsibility; personal completed work awaits confirmation |
| Kevin | Agent/relationships; model lead | User-supplied responsibility; personal completed work awaits confirmation |
| Hairui | Frontend/deployment/performance; demo/integration | User-supplied responsibility; personal completed work awaits confirmation |

Implementation and measurements in this delivery were assistant-operated, not attributed to team members. The group must verify/explain the code, numbers and prose and record its own contributions before submission. Proposed roles do not establish who performed the work.

## 2. Our project in one page

ResearchRoots helps researchers identify seminal-paper candidates, emerging influence and evolution of ideas. Primary objective is seminal discovery, not citation visualization. Established/Emerging Roots numerical scores remain transparent Stage 3 heuristics; LLM judgments are separate uncertain assessments. Data is a genuine frozen 200-paper OpenAlex MBRL sample, with 5,382 graph nodes (5,182 external), 8,347 directed edges (500 internal). Edge direction is citing→cited so PageRank rewards cited papers. Incomplete coverage limits all claims; citation/age is not measured citation growth and neither proves originality.

Six real MCP tools: search_papers, get_paper_details, get_references, get_citation_graph, rank_candidates, get_citation_history. Official SDK supports stdio and container streamable HTTP, typed bounded schemas and provenance. Largest unknown: semantic accuracy and reliable full-task recovery, particularly the small local model. Human review remains pending.

| Piece | Status | Runs today | Evidence |
|---|---|---|---|
| Agent loop | Working with measured failures | Laptop/source and HTTP container | deploy/evidence/qwen/evaluation_results.json |
| MCP server | Working | Separate laptop container | 12/12 stdio, 12/12 HTTP checks |
| Model access | Partly | Real Qwen; Gemini blocked | Exact model/digest and traces in evidence |
| Same-container/same-API fallback | Partly | Local containers healthy; Gemini task blocked | deploy/evidence/recovery/recovery_a.json |
| Cloud primary | Not started | No endpoint/account provisioned | Optional stretch; billing not authorized |

## 3. Model decision

| Five required questions | Gemini 3.5 Flash-Lite (conditional primary) | Qwen3 qwen3:1.7b Q4_K_M (fallback) |
|---|---|---|
| Data boundary/licence | Hosted proprietary API; free content may improve products [pricing](https://aistudio.google.com/docs/pricing). Public metadata/abstracts only | Apache-2.0; prompts remain on laptop Ollama in this setup |
| Quality evidence | No local harness run. External SWE-Bench Pro 54.2%, not research quality [model card](https://deepmind.google/models/model-cards/gemini-3-5-flash-lite/) | Genuine quantized frozen ResearchRoots task result {r['agent_task_passed']}/12; not Week 11 or scientific validation |
| Memory/context fit | Provider-managed, documented 1,048,576 input tokens; users at 8k depend on account caps, unknown | 1.359 GB file, {mem['max_sampled_rss_bytes']/1024**3:.3f} GiB sampled RSS; one 8k-context request, 8 GiB shared host |
| Valid tool calling | Documented native function calls/structured output [model docs](https://aistudio.google.com/docs/models/gemini-3.5-flash-lite); actual rate unmeasured | {r['valid_tool_call_rate']:.1%} of actual emitted calls valid; denominators/per-case traces provided; no invented n-of-20 result |
| Price/1,000 tasks | Eligible free-only $0; paid course workload $23.22 uncached | $0 API charges; local electricity/unified-memory opportunity cost unmeasured |

Prefer Gemini per the user/API-first plan, conditional on access, quotas and measured smoke/evaluation quality. Qwen is genuinely installed and evaluated, with schema/evidence failures retained. All four accepted Qwen outputs abstained; no accepted non-abstained contribution analysis was demonstrated in this run. No paired quality conclusion is supported yet. Switch/degrade when primary unavailable, quota reserve reached, or no valid answer; require a source-grounded smoke before calling either usable. The original Week 11 harness was not found; CHOICE.harness_pass_rate remains None. Our new frozen suite is not that harness. Quantization affects speed/quality; its actual model result above replaces hypothetical simulator quality as real evidence, without implying an FP16 comparison.

{qtable}

## 4. Where each piece runs

Target Stack A: laptop thin client, cloud agent and separate MCP container, Gemini free primary; identical containers on laptop for host failure; independent Ollama Qwen for API failure. Current delivery validates Linux ARM64 laptop images only; cloud hosts must support ARM64 or build an unvalidated native architecture variant from the same source. Agent/MCP immutable snapshot is inside images; secrets are runtime .env, excluded from Git/images/ZIP; named state volume retains traces and quota reservations. Readiness executes an actual MCP tool. One active task, extra concurrent analyses return 429.

Cloud Run billing enablement is prohibited ([setup](https://cloud.google.com/run/docs/setup)). Render Free is an alternative requiring actual account/deployment, access control and persistent quota state. It sleeps after 15 minutes, wakes in about one minute, and has ephemeral disk; protect demo time by prewarming, not promising immediate cold service. Local Colima uses 2 CPUs/2 GiB; model uses host acceleration. Setup took real installations/model/image downloads; measured prebuilt startup below excludes that time. Public academic data may go to Gemini; confidential work should remain local. No public deployment or cloud recovery is claimed.

| Free limit | Published/account evidence | Planned need | Headroom |
|---|---|---|---|
| Gemini RPD/RPM/input TPM | [Project-specific AI Studio limits](https://aistudio.google.com/docs/rate-limits); account unavailable | Worst case 16 attempts/task: 192 eval +16 smoke +192 demo/rehearsals +80 reserve =480 requests | Unknown; zero requests authorized by missing evidence gate |
| Gemini nominal workload | Measured Qwen mean {mean_calls:.3f} calls/task, a proxy only | 12 eval tasks×mean={12*mean_calls:.0f}; 3 demo tasks×4 runs×mean={12*mean_calls:.0f}, plus retries/reserve | Must compare fresh remaining quota; no guaranteed daily cap |
| Render shared instance hours | [750/month, shared workspace](https://render.com/docs/free) | 2 services×4 short runs×1h =8h estimate | 742h only if otherwise unused; actual dashboard unknown. Always-on 1,440h exceeds750 |
| Offline OpenAlex | Genuine frozen snapshot; no live API dependency | Zero retrieval requests during demo/eval | Unlimited repeat local reads; coverage fixed |

Capacity: 2×28 layers×8 KV heads×128 dim×2 bytes =114,688 bytes/token; ×8,192=939,524,096 KV bytes. Add quantized weights, runtime and macOS/VM memory; measured RSS is evidence, not a fit guarantee for more users. Observed sequential capacity {m['sequential_tasks_per_minute']:.3f} attempted tasks/minute includes failures. Demo presents one active request; no claim of 10/100-user real capacity. Gemini task throughput must satisfy requests/minute÷calls/task and inputTPM÷inputtokens/task, plus RPD; all dashboard values remain unknown.

Prices checked December 1, 2026: [Gemini](https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite) $0.30/M input, $2.50/M output; [Lambda single H100 SXM](https://lambda.com/pricing) $4.89/h. API cost/1,000 = [(input−cached)×inputprice+cached×cacheprice+output×outputprice]/1000. Course workload 62,400/1,800 uncached = $23.22; grader's hypothetical 55,000 cached at 10% input price = $8.37 excluding storage. Cache is not available free and was not achieved. B7 retains this explicitly conditional grader input, not production cost. Actual spending $0. Qwen-token proxy for paid Gemini = ${paid:.6f}/1,000 attempted tasks; tokenizer/thinking/failures limit comparability.

Always-on GPU monthly =4.89×720=$3,520.80 including idle. Break-even =3,520.80/(23.22/1000)=151,628 tasks/month uncached (420,645 with conditional caching); expected100/month is an assumption awaiting team confirmation. At100/month GPU cost/1,000=$35,208. Do not rent. GPU cost/1,000 =1000×hourlyprice×replicas/(capacity×utilization): at hypothetical simulator capacity4,920/h with current$4.89 quote, $0.994 busy or $3.976 at25% utilization. Simulator $3.99/h and 4,920 tasks/h are a separate hypothetical machine, not measured ResearchRoots throughput. Detailed actual/proxy/cached calculations are in deploy/evidence/deployment_costs.json.

## 5. What we measured

Final unchanged CONFIG: continuous batching, max_batch128, prefix_cache=True, weight_bits8, kv_bits16, replicas1. Continuous batching reduces idle slots; prefix reuse reduces prefill cost; 8-bit weights release KV headroom; BF16 KV avoids another quality penalty; batch128 admits demand. One replica passes; no smaller positive count exists. The saved 32-candidate search documents failures: no prefix caching/insufficient batches reduce goodput; more aggressive quantization trades hypothetical quality; extra replicas unnecessary. All settings are simulator-specific and do not configure Gemini or local Ollama.

| Simulated users | p95 TTFT steady | Cold TTFT | p95 TPOT | Tasks/120s | tokens/s | Targets |
|---|---|---|---|---|---|---|
| 10 | .039s | .128s | .0048s | 103 |1462.0| pass |
| 100 |1.109s|.128s|.0535s|164|2895.2| pass |

Toy assumptions omit network, API quotas, MCP/agent multiple rounds, actual prompt distributions, thermal/memory pressure, model-quality judgments and provider failures. Simulator quality is a hypothetical sensitivity function, never real academic evidence. Frozen actual agent means/percentiles/tokens and failure details are above and in deploy/evidence/qwen/. Unsupported free-text factual claims and novelty remain human-review work, not zero hallucinations.

{recovery}

Warm models/containers and check a real task before demo; keep timestamps and report any replay. The small streaming probe's TTFT cannot replace agent first-token latency. Original 52 tests plus four quota safety tests pass, tool schemas are identical, and protected Stage 3 files remain unchanged.

## 6. Reliability

Six research MCP tools are read-only; no academic purchase/save-list mutation exists. The separate Shop exercise uses make_key(run_id,step) to identify intended action; same key returns stored order and prevents sequential duplicate charge after response loss. Simultaneous/crash-safe real writes need durable atomic ledger and payload validation. In-memory keys do not survive process loss. Do not imply that toy implementation handles distributed financial writes.

See deploy/runbook.md for three Detect/Act/Roll back procedures: host/MCP outage, model API/quota failure, lost order response. Bounded retries protect request budgets; every model attempt is logged/reserved. Failure closes the answer rather than showing unsupported generated text. Recovery B's usable-result and60-second checks are explicitly recorded; a fallback event alone is insufficient.

## 7. Our Week 14 live demo

Proposed roles: Wilson problem/evaluation/cost, Ruihao data/MCP, Kevin model/semantic analysis, Hairui deployment/recovery. Confirm with members. Full minute-by-minute plan is deploy/demo_plan.md. Minutes0–2 problem/limitations;2–5 cached corpus, graph and MCP;5–6 agent loop;6–9 ranked candidate→details→exact evidence;9–11 emerging/relationships;11–13 measured model comparison/deployment;13–15 planted model failure and real fallback;15–16 separate host failure explanation;16–18 speed/cost/quota;18–20 reproducibility/limitations/questions. Four questions: what/for whom; model/environment/why; speed/cost; failures/recovery.

Plant controlled primary-model unavailability and show actual fallback event, source-grounded answer or honest degraded failure. The current experiment uses absent credentials rather than a fabricated Google outage. If cloud hosting is eventually deployed, also rehearse switching primary URL to same laptop images. Offline numerical ranking is an explicitly degraded capability, not equivalent model recovery. Detailed cold/task/recovery logs above are real assistant-operated component rehearsals. A full successful 20-minute clean-laptop group rehearsal is not yet completed; do not infer one from startup or a failed full-task attempt. Schedule before December10, verify Gemini budget, warm the model, and rehearse the exact failure with the presenters.

## 8. Reflection

Wilson: To complete personally: two sentences on what the numbers changed and what another week would enable.

Ruihao: To complete personally: two sentences on what the numbers changed and what another week would enable.

Kevin: To complete personally: two sentences on what the numbers changed and what another week would enable.

Hairui: To complete personally: two sentences on what the numbers changed and what another week would enable.

Missing evidence is deliberate: personal reflections/contributions cannot be fabricated; Gemini key/free quota, original Week11 harness, semantic human review, cloud stretch and successful timed recovery/full group rehearsal remain open. Automated B5 remains blocked rather than substituted with external/mock/new-harness scores. The protected self-check is authoritative for automated points, and manual rubric completion is limited by these honest gaps.
'''
(W/'REPORT.md').write_text(report)
(W/'deploy/evidence').mkdir(parents=True,exist_ok=True)
print('Generated current measurement-based ResearchRoots and Week12 reports')
