# ResearchRoots — Stage 4.1–6 measured delivery

The local model, actual MCP transports and two application images are implemented and measured. Gemini comparison and successful same-API host recovery remain blocked. Frozen criteria and Stage 3 algorithms/data are unchanged. No paid service or cloud resource was used.

## Real evaluation

| Metric | Gemini primary | Qwen qwen3:1.7b (real local) |
|---|---|---|
| Frozen agent task pass | Not run: key/quota unavailable | 2/12 (16.7%) |
| Valid tool calls | Not measured | 100.0% (12/12 emitted calls) |
| Accepted structured/evidence-valid output | Not measured | 4/12 |
| Accepted abstentions | Not measured | 4/4 accepted outputs |
| Mean / p50 / p95 task latency | Not measured | 63.89 / 63.83 / 124.48 s |
| Model calls / input / output tokens | 0 actual | 36 / 92822 / 14347 |
| Error / timeout rate | Not measured | 66.7% / 0.0% |
| End-to-end TTFT | Not measured | Not measured (nonstreaming agent) |


Evaluation conditions: local model already loaded after smoke attempts, one task at a time, application containers/2 GiB VM running. All four accepted outputs abstained; no accepted non-abstained contribution analysis was demonstrated.

12/12 frozen MCP protocol cases passed on stdio; 12/12 passed over the actual HTTP MCP container. Software/protocol checks are not model-quality successes. No Week 11 harness was found. Frozen ResearchRoots suite SHA-256: 5a68087c0589559326d41952b806552f55d1e820e1ccba05d3e3ba5fb4192f35. All cases, per-case traces, token usage and metrics are in experiments/stage41_qwen_frozen/. human_review.json contains unreviewed semantic assessments; unsupported free-text claims remain unmeasured. Exact quote/citation validation is a syntactic evidence gate, not proof of originality or semantic truth.

A failed task can still produce valid tool calls. In A01, an accepted JSON answer responds to the repair instruction rather than the original research request. This is a concrete semantic weakness that the frozen syntactic checks do not measure; no acceptance criteria were changed to hide or fix it. Accepted abstention can be appropriate for missing data; it does not count as requested non-abstained analysis. The original smoke failed at 223.638 s. Two subsequent smoke attempts at 86.444 and 58.676 s were also rejected. Generic constrained repair preserves one-repair limits and removes rejected-answer anchoring; no test-specific answers or ranking changes were added. Failed attempts are retained.

## Actual model and memory

Ollama 0.40.19, qwen3:1.7b, Q4_K_M, 2,031,739,904 parameters; actual file 1,359,293,444 bytes. Digest 8f68893c685c3ddff2aa3fffce2aa60a30bb2da65ca488b61fff134a4d1730e7. 28 layers, 8 KV heads, 128 head size; BF16 KV formula 2×28×8×128×2 = 114,688 bytes/token; 8,192 tokens reserve 939,524,096 bytes. Artifact file size includes quantization overhead; naive 4-bit parameter storage is only a lower bound. Native maximum context 40,960; configured context 8,192. Temperature 0, seed 7, think=false, nonstreaming, maximum output 2,048; native schema on the single repair.

Measured sampled maximum sum of Ollama process RSS: 2.573 GiB over 2-second samples. RSS can double-count shared memory and is not a separate GPU allocator peak. Ollama reports approximately 2.2 GB loaded allocation; 8 GiB unified laptop memory is shared with macOS and the 2 GiB Colima VM. Single active request; observed sequential task capacity 0.939/minute counts failed tasks too, not validated-result goodput. No 10/100-user capacity is claimed for the real app.

## Cold start and recovery

Stopped-container startup: **7.417 s** (VM/images already present, model unloaded). First cold complete-task request: **39.207 s**, HTTP **503**. This is an actual task attempt; HTTP 503 means it did not recover usable analysis. Separate one-sentence cold Ollama stream probe TTFT **2.015 s**, total **3.076 s**, load **1.796 s**; this smaller probe is not the full-agent TTFT.

Recovery A used a deliberately unreachable localhost primary URL (simulated cloud-host failure). Local readiness switch **0.315 s**; same-Gemini task HTTP **503**, full recovery success **False**, blocked by missing credentials/quota. Recovery B used genuine controlled Gemini credential unavailability, actual container-to-Ollama fallback and MCP: **36.946 s**, HTTP **503**, usable source-grounded non-abstained result **False**, usable and under 60 seconds **False**. No claim of a measured Google outage or completed cloud deployment. JSON logs carry UTC timestamps; rehearsals were assistant-operated on December 1, 2026 America/New_York, not a clean-machine group rehearsal.

## Cost and budget

Actual Gemini generation/API tokens: 0; API/model/cloud charges: $0. Local electricity was not measured. Paid Gemini proxy using Qwen workload tokens: (7735.17×0.30 + 1195.58×2.50)/1000 = $5.309508/1,000 attempted tasks. Different tokenizer, thinking tokens and failed tasks prevent treating this as measured Gemini cost. Current standard Gemini prices $0.30/M input, $2.50/M output, cached input $0.03/M plus storage $1/M-token-hour, checked December 1, 2026 at https://aistudio.google.com/docs/pricing#gemini-3.5-flash-lite . Free context caching is unavailable; none was achieved.

The separate course workload 62,400 input/1,800 output tokens costs $23.22/1,000 uncached; the grader's hypothetical 55,000 cached tokens gives $8.37 excluding storage. CHOICE retains that explicitly conditional calculation, not an achieved production saving. Lambda single H100 SXM $4.89/hour (https://lambda.com/pricing), 720-hour month $3,520.80 including idle. Break-even = monthly GPU bill / API cost per task: 151,628 tasks/month uncached, 420,645 with the grader cache assumption. At assumed 100 tasks/month an always-on GPU is $35,208/1,000 tasks; do not rent it. H100 simulator throughput cannot establish Qwen or Gemini throughput.

Quota worst-case: 8 steps×2 HTTP attempts =16 requests/task; 12 agent cases=192, smoke=16, 3 demo tasks×4 runs=192, reserve=80; need 480 verified remaining requests for this conservative whole-day plan. Protocol cases use zero model calls. With measured Qwen mean 3.000 calls/task, nominal eval and nominal 12 demo tasks each need 36 calls, before retries. Gemini RPM/TPM/RPD/headroom are unknown, not assumed. Quota gate requires current (<24h) account evidence, paces every attempt and protects a reserve. Complete AI Studio setup in DEPLOYMENT_RUN.md; never enable billing to pass the checkpoint.

## Deployment and readiness

Agent→MCP streamable HTTP→frozen engine; model primary Gemini (conditional), local fallback Qwen through Ollama. Agent/MCP image definitions are shared across local/cloud plans. Measured images are Linux ARM64; a compatible cloud host or native architecture rebuild is required. AMD64 builds and cloud execution are unvalidated. Local loopback ports 8000/8001; six read-only tools, genuine offline snapshot; state volume retains run traces/quota ledger. Health requires real MCP discovery/ranking and explicitly separates model readiness. One command sh scripts/compose.sh up -d --build; detailed installation, request examples, tests, evaluation, stop commands and secrets handling in DEPLOYMENT_RUN.md.

Cloud Run requires billing enablement, unauthorized. Render Free evaluated but not provisioned: https://render.com/docs/free gives 750 shared service-hours/month, 15-minute idle sleep, about a minute wake, ephemeral disk. Two always-on services in 720 hours need 1,440>750; three-task short demos fit compute-hour arithmetic (e.g. two services×4 runs×1 hour=8 hours), but actual workspace remaining hours, bandwidth/build budgets, authentication and durable quota state must be checked before deployment. Same images do not make an unconfigured public endpoint safe or deployed. Cloud stretch is optional checkpoint work.

## Verification and remaining work

Final original Week12 self-check: 53/55; B5 missing qualifying evidence, B7 passes the explicitly hypothetical cached-token calculation. The extracted submission ZIP successfully started its bundled app and passed actual /ready without a neighboring source repository. No model-quality success is implied by this packaging check.

56 tests pass (30 baseline, 22 Stage 4, 4 new quota-safety checks). Stage 3 integrity: 101 files checked, changed protected files []; original archive preserved. Tool input/output schemas match the frozen export exactly. Week12 original CONFIG and A–C functions/protected provided files are preserved; new report/runbook/packaged actual runtime supplement the simulator.

Missing: Gemini key visibility and eligible project/model/quota evidence; original Week 11 harness/results; human semantic review; verified cloud account/deployment if choosing the stretch; successful complete <60-second recovery where measurements fail; each member's confirmed contributions/reflections; full 20-minute clean-laptop group rehearsal. DEMO_PLAN.md allocates all 20 minutes, four questions, proposed roles and planted failure. No individual reflections or contributions were invented.
