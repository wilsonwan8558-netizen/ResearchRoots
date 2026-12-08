# Final Week 12 improvement sprint — December 2, 2026

Accepted baseline ZIP preserved byte-for-byte as ResearchRoots_Week12_ACCEPTED_BASELINE_20261202.zip (SHA-256 4080a89012d720d14303fa7db1006e71a43a3d044b742d1ac155e9cffef82799). New fallback is opt-in; original agent.py, providers.py, evaluation.py, assessments.py, Stage 3 algorithms, tool schemas and snapshots are unchanged. Original traces/results remain intact.

## Gemini priority

No key in process, project .env or interactive login shell. No account quota file. Public free-tier documentation was checked December2, but it does not establish this account's model eligibility or RPM/TPM/RPD. Zero Gemini generation requests, zero Gemini tokens and $0 API/cloud charges. No paid billing or credits activated. Exact private setup instructions remain in DEPLOYMENT_RUN.md. Gemini evaluation and same-Gemini Docker rehearsal remain blocked.

## Original failure diagnosis

Trace extraction: experiments/sprint/baseline_diagnosis.json. Wrong first requested-tool selections: 0; missing details-read in requested semantic tasks: 3; schema rejections: 10; evidence rejections: 10. All four accepted outputs abstained. A01 answered a repair instruction instead of the research request. Full schemas/provenance and repeated output increase latency and context load, but actual context-window truncation is not established; summed per-task tokens must not be mistaken for per-call context. Source traces do not justify blaming incorrect tool selection or asserting truncation.

## Separate compact pipeline and unchanged evaluation

Explicit workflow routes the request, executes real MCP retrieval/graph/ranking and reads one candidate's details. Runtime code imports no evaluation cases and contains no paper-specific answers. Qwen receives at most four original abstract spans (<=1,200 characters total), a bounded query and six-field schema: category, contribution, methodology, foundational, evidence_index, supported. Paper IDs/titles and exact selected quotes are inserted from delivered data, then the original AgentAnswer/evidence validators run. Same qwen3:1.7b Q4_K_M artifact; temperature0/seed7, context2048/output512 instead of baseline8192/2048, no thinking, no retry or repair; bounded55-second pipeline. Different policy/prompt/schema/settings mean this compares systems, not model-only quality.

Informational citation/history and missing-data tasks are deterministic; only five cases with available abstract evidence invoke Qwen. Tool-call validity is workflow validity, not evidence of LLM tool selection. The original evaluator function is temporarily supplied the alternate runner, then restored; its source and all acceptance criteria are byte-identical. Protocol checks12/12 pass. Source/checker hashes and per-case results/prompts are exported.

| Metric | Accepted Qwen baseline | Separate compact mode |
|---|---:|---:|
| Frozen task pass | 2/12 | 11/12 |
| Requested non-abstained semantic tasks | 0/6 | 5/6 |
| Accepted structured/evidence-valid output | 4/12 | 12/12 |
| Accepted outputs abstaining | 4/4 | 5/12 |
| Mean / p95 task seconds | 63.893 / 124.477 | 5.664 / 13.475 |
| Input / output tokens, full 12-case run | 92822 / 14347 | 1751 / 788 |
| Model calls total / per task | 36 / 3.000 | 5 / 0.417 |
| Valid tool argument schemas | 12/12 model-selected | 25/25 deterministic workflow calls |
| Degraded numerical-only results counted as semantic success | 0 | 0 |


The first compact evaluation scored10/12. Its history formatter attempted a factual answer without withholding semantic judgment; the unchanged evidence guard rejected it. Fixing that explicit abstention produced the separate v2 run above. All earlier smoke/evaluation attempts are retained. No score substitution or weakened criteria.

A03 still fails: the frozen work W2580909119 has abstract=null, while the task requires non-abstained abstract-based analysis and the evidence validator requires abstention without an abstract. The fallback correctly returns unknown/abstains; this is an incompatible data/criterion requirement, not a reason to invent an abstract. The final run's 11/12 is not the unavailable original Week11 harness or a Gemini score. CHOICE.harness_pass_rate remains None and selfcheck53/55; B5 cannot legitimately use this mixed deterministic/quantized fallback result as primary Gemini evidence.

The checker does not adjudicate semantics. Assistant inspection flags application labels on an abstract proposing a new algorithm. These contribution categories may be wrong despite a supported contribution summary. Human review of category/novelty/foundational claims is pending; automated11/12 is not91.7% scientific accuracy or proof of originality.

## Actual Docker recovery and cold local workflow

Real separate /compact route; /analyze unchanged. Controlled absent-credential Gemini failure then switch to compact. Both services stopped and model explicitly unloaded; VM and prebuilt images retained. Ready: 7.548s. Controlled failure + first cold source-grounded, non-abstained task: 8.286s, under60: True. Established semantic candidate, emerging semantic candidate, then verified graph relationship completed: True, total from stopped services 20.939s. This is operationally usable provisional reporting, not adjudicated scientific classification. All HTTP responses/provenance/timestamps in experiments/sprint/full_cold_docker_rehearsal.json. TTFT remains unmeasured at the nonstreaming agent boundary. Not a clean-machine install or20-minute group rehearsal; cloud/same-Gemini recovery still blocked.

A separate real unavailable-Ollama-port probe returned no answer, verified numerical ranks with provenance and an explicit degraded warning. Numerical degradation remains outside answer and cannot pass a semantic task. Unit failures are labeled synthetic fixtures and are not model evidence.

## Grading audit

Full audit: deploy/final_rubric_audit.md in the updated package. Eight report sections, two candidates/five questions, placement, sourced conditional budget/cost/capacity, preserved CONFIG/trials, toy limitations, reliability/runbook, two distinct recoveries,20-minute plan and roles are present. Improved model-API fallback evidence strengthens D/E. Missing: primary Gemini access/quotas/evaluation and same-API host recovery; original Week11 harness; human semantic review; personal contributions/reflections; full20-minute clean-laptop group rehearsal. Cloud deployment remains optional stretch and unprovisioned. No contributions/reflections or cloud status invented.

New files: compact_fallback.py, compact CLI/evaluator/rehearsal/diagnosis/report scripts, tests/test_compact.py and sprint evidence. service.py adds only /compact.63 tests pass. Accepted ZIP remains intact; improved ZIP is separately named and includes original baseline plus new evidence, original deliverables and bundled runtime. Instructor-provided toyserve.py/shop.py/selfcheck.py, CONFIG and loadtest_results.json are preserved. No submission performed.

Extracted improved-ZIP reproduction also passed actual /ready and returned a source-grounded, non-abstained /compact HTTP200 in12.272s using only bundled runtime. Current Ollama loaded allocation after that request was1,469,809,949 bytes at2048 context; this is an allocation observation, not peak RSS, and is not directly comparable with baseline sampled process RSS.
