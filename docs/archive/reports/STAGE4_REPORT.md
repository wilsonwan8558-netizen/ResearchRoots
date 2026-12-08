# ResearchRoots — Stage 4 implementation and evidence

Stage 4 software is implemented; real model-quality validation is **blocked**, not passed. Evidence generated 2026-12-01T22:12:04.550236-05:00. Measurements below come from `experiments/stage4_verified_20261201_221144_874878`. No paid services, model downloads, scientific claims or credentials were fabricated. Week12_Student_Package is not modified.

## 1. Architecture and preservation

`User query -> provider-neutral agent -> actual MCP stdio client/server -> frozen Stage 3 engine -> typed evidence -> provider -> validated semantic JSON`.

Numerical rankings and semantic assessments remain separate. The agent never writes scores or replaces the accepted Stage 3 ranking. Server tools are read-only. Retrieved text is treated as untrusted data; semantic judgments are explicitly unverified.

New files: engine.py (read-only facade), mcp_server.py, mcp_client.py, providers.py, agent.py, assessments.py, evaluation.py and stage4_cli.py under src/researchroots; tests/test_stage4.py; evaluation/; checkpoints/; scripts/validate_stage4.py and report_stage4.py; STAGE4_RUN.md; optional agent dependencies and a lock file. No agent framework, Docker or cloud deployment was added.

Original Git state was unborn/uncommitted; its full status is preserved in checkpoints/stage3_manifest.json. checkpoints/stage3.tar.gz is a restorable archive with SHA-256 `fb0634918a6be8c7c0ac22c47546405a628345ae03fe6d0cbef93786a013149d`. The integrity check verifies 101 original files (including algorithms, tests, snapshots and prior validation artifacts); changed protected files: []. Only permitted project/package documentation and optional dependency metadata changed. Stage 3 source version remains frozen; Stage 4 evaluation is separately versioned 1.0.

## 2. MCP tools and protocol

Official SDK: mcp 1.26.0; transport stdio subprocess. Recorded negotiated protocol: `2025-11-25`. Initialization, tools/list and tools/call were actually exercised, not replaced with direct function calls.

| Tool | Inputs | Typed bounded output |
|---|---|---|
| search_papers | query 1..300 chars, limit 1..20 | IDs, titles, dates, citations, abstract availability and lexical overlap |
| get_paper_details | stable paper ID, abstract cap 200..6000 | metadata, <=30 authors, nullable abstract and truncation flags |
| get_references | stable ID, limit 1..20 | citing/cited IDs, optional metadata, verified-citation label |
| get_citation_graph | stable ID, limit 1..20 | one-hop directed citation edges, not full global graph |
| rank_candidates | established/emerging, limit 1..20 | original scores, raw/normalized components, effective weights |
| get_citation_history | stable ID, limit 1..20 | reported annual incidence; unknown years not zero-filled; partial-year flag |

All envelopes include total_available, truncated and source/date/snapshot-hash provenance. Input constraints are validated; unknown paper IDs and invalid requests return MCP errors. Output schemas validate typed record fields. `evaluation/mcp_tool_schemas.json` is exported from actual protocol discovery, with generated `$defs` and schema constraints.

Protocol checks: **12/12 passed**. These include error cases and correct citing->cited direction against snapshot edges. The corpus is the genuine 200-paper Stage 3 MBRL sample; search is lexical within that sample, not live OpenAlex discovery.

## 3. Agent and execution traces

The model selects native tool calls. The host validates arguments, executes through MCP, observes bounded results and repeats. Limits: eight model turns, twelve tool calls, one final-output repair, repeated-call detection and a 32,000-character context guard. Unsupported quotes, unseen IDs, mismatched titles and undelivered/reversed citation edges are rejected. Missing abstracts require unknown category and abstention. Exact-quote checks do not establish semantic entailment or originality.

Each typed assessment includes ID/title, contribution summary/category (methodological/survey/incremental/application/unknown), methodological novelty, foundational assessment, evidence spans, limitations, uncertainty, abstention and judgments_unverified=true. Relationships distinguish recorded verified_citation from llm_inferred_technical. No score merging or semantic reranking occurs.

Actual software trace example: mock fixture requests rank_candidates, reads a returned paper through get_paper_details, copies a delivered evidence span and returns an explicit semantic abstention. This demonstrates transport/validation, not genuine scientific analysis. Raw per-case traces are `experiments/stage4_verified_20261201_221144_874878/mock_evaluation/A*/trace.jsonl`. Credential, local connection and explicit failed-fallback traces are separate access probes. No successful real-model trace is claimed.

## 4. Actual model-provider status

| Provider | Exact proposed request | Actual state |
|---|---|---|
| Gemini | gemini-3.5-flash-lite; temp 0; maxOutputTokens 2048; default thinking; nonstreaming | credentials absent/unconfirmed free-only access; probe failure `credentials`; no inference |
| Local Ollama | qwen3:1.7b; proposed Q4_K_M; temp 0, seed 7, context 8192, predict 2048, think=false | no Ollama runtime/model; probe failure `network`; no inference |
| Mock | deterministic-software-fixture-v1 | software tests only; never model-quality evidence |

Hardware observed: Apple A18 Pro, 8 GB unified memory. Latest health free bytes: 158892032; free+inactive+speculative estimate: 1353056256. This is not guaranteed allocatable memory. Official Ollama registry currently lists the proposed local artifact at ~1.4 GB, Q4_K_M, digest prefix 8f68893c685c (external, not installed). Assuming official 28 layers / 8 KV heads / dimension 128 and BF16 KV, an 8192-token context needs 939,524,096 bytes KV alone. Runtime/OS/MCP add memory: close apps and measure rather than claiming fit from 8 GB total. A larger 4B fallback is not assumed feasible under current pressure.

When real access exists, the adapters record Gemini's returned modelVersion/usage and Ollama's actual /api/show metadata, /api/tags digest and inference settings. Current exact installed model digest and real quality are unknown. Free-only confirmation is explicit; no paid fallback, quota purchase, invented key or automatic model download occurs. Ollama URLs are restricted to loopback.

## 5. Evaluation protocol and results

No genuine Week 11 harness/results were found. `evaluation/cases.json` is a **new** ResearchRoots protocol with 24 predefined cases, frozen hash `5a68087c0589559326d41952b806552f55d1e820e1ccba05d3e3ba5fb4192f35` before agent-suite evaluation: 12 MCP software cases plus 12 agent cases. The model sees queries, not acceptance flags. Some queries explicitly name a tool, so this is a small, partly guided diagnostic suite. Original Week 11 results must not be inferred from it.

Mock software results: protocol 12/12; agent task checks **5/12**. Failed substantive-analysis cases remain failed: the fixture abstains instead of pretending to analyze novelty. The model-task denominator is 12, not protocol+agent combined. Real-model quality evaluations: **0**. Comparing two actual models is not feasible until access/runtime is supplied.

Human semantic judgments remain pending: category correctness, novelty/foundational reasoning, unsupported factual claims and appropriate abstention. `evaluation/human_review_template.json` is deliberately blank. Software validation is not substituted for these judgments, and mock pass rates are not a model-selection argument.

## 6. Usage, latency and reliability

Mock schema-valid tool-call rate: 100.0%; final structured-output validity: 100.0%; mean software/MCP task latency: 0.906 s. Terminal failure rate 0.0%, terminal timeout rate 0.0%. Expected unknown-paper tool errors are separately logged, not silently classified as malformed arguments.

Unsupported evidence-output rejections: 0; schema-invalid terminal attempts: 0. These are not unsupported-factual-claim counts. Unsupported factual claims = **unmeasured/null**, pending humans. Real input/output token usage = **unavailable/null**. TTFT = **unmeasured/null**, because adapters are nonstreaming; task duration is not relabeled as TTFT. Provider-reported visible/thinking/raw usage is stored only when available.

Provider requests have explicit deadlines and at most one retry; 429/5xx waits honor Retry-After up to 10 s before stopping. MCP calls have separate deadlines. Explicit primary->local switching records from/to/reason and underlying events; no silent mock substitution. Current explicit fallback probe ends `network` because no real fallback is available. All run events are structured JSONL. Health checks prove fresh MCP startup/engine readiness, not live model availability. STAGE4_RUN.md documents one-command server startup and failures/recovery.

## 7. Regression and reproduction

All original 30 Stage 3 tests remain intact. Full test output, including new tests, is `experiments/stage4_verified_20261201_221144_874878/tests.txt`:

```text
----------------------------------------------------------------------
Ran 52 tests in 3.337s

OK
```

Pinned measured package versions: `{"mcp": "1.26.0", "pydantic": "2.12.5", "pydantic-settings": "2.12.0", "networkx": "3.6.1", "httpx": "0.29.0"}`. The Pydantic versions were pinned for official-SDK compatibility on Python 3.14; the tested lock file records transitive dependencies. No original Stage 3 validation artifact was overwritten.

From ResearchRoots:

```bash
.venv/bin/python -m pip install -r requirements-stage4.lock.txt
.venv/bin/python -m pip install --no-deps -e '.[agent]'
.venv/bin/researchroots-stage4 health
.venv/bin/researchroots-stage4 serve
# Separate terminal / no manually started server required:
.venv/bin/researchroots-stage4 protocol-test --output-dir experiments/new_protocol
.venv/bin/python scripts/validate_stage4.py
.venv/bin/python scripts/report_stage4.py
```

serve waits for protocol input; stop it with Ctrl-C when running by hand. Validation starts its own subprocesses, creates new run directories, makes no paid API call and requires no model download. Genuine model setup/evaluation commands are in STAGE4_RUN.md. The new suite and semantic schemas are separate from Stage 3 numerical outputs.

## 8. Evidence for Week 12 Parts D/E and Stage 5

Available for a later checkpoint update: genuine hardware/memory observation, preserved numerical load/ranking evidence, all six MCP schemas and real protocol tests, structured-output/grounding guards, provider adapter settings and limitations, software retry/failover tests, raw execution logs and a frozen new research-specific evaluation protocol. These support implementation/readiness descriptions, not a measured LLM quality claim.

Still unavailable: original Week 11 protocol, real candidate model task pass rates and tool-call denominators, actual quantized semantic quality, real-model token costs/TTFT/latency, human reviews, cloud/container deployment, a deployed URL and full end-to-end final-demo rehearsal with a genuine model. Mock results must not fill CHOICE.harness_pass_rate or be presented as Week 11 evidence. Neighboring Week12 files are intentionally unchanged.

Minimum next input: configure an eligible free-only Gemini key locally (never paste it in chat) and confirm access; or approve installing the free Ollama runtime plus ~1.4 GB local model download. Two-model comparison requires both. Supply the genuine Week 11 path if it exists. Complete real evaluations and human review before Stage 5 Docker/cloud work or claims of deployment readiness.

Official sources checked December 1, 2026: [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk), [Gemini native function calling](https://ai.google.dev/gemini-api/docs/function-calling), [Gemini model](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [free-tier terms/pricing](https://ai.google.dev/gemini-api/docs/pricing), [Ollama chat API](https://docs.ollama.com/api/chat), [proposed Qwen artifact](https://ollama.com/library/qwen3:1.7b), [Qwen architecture](https://huggingface.co/Qwen/Qwen3-1.7B/raw/main/config.json). External documentation is not a local model benchmark.
