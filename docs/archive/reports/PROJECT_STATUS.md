# ResearchRoots status — December 1, 2026 (America/New_York)

Stage 3 core MVP implemented; independent repository, no dependency on course checkpoint code. No member's personal contribution is inferred: this implementation/validation was performed by the coding assistant at the user's request.

| Component | Status | Evidence |
|---|---|---|
| Local package, isolated environment | Implemented | pyproject.toml, requirements.txt, .venv |
| OpenAlex parsing, cache, bounded requests | Implemented; live first pages verified, credentialed pagination unit-tested only | client.py, tests, experiment provenance |
| Stable-ID deduplication | Implemented | DOI/OpenAlex/transitive/incremental tests |
| Citation graph and internal PageRank | Implemented | graph.py, analytic direction test and exports |
| Established/Emerging baselines | Implemented, heuristic only | ranking.py and component exports |
| Actual domain retrieval | 200 unique scoped-topic records, no credentials fabricated | experiments/mbrl_scoped/summary.json |
| Reproducible replay | Verified across separate Python processes | experiments/reproducibility.json |
| PlaNet / canonical Dreamer / TD-MPC | Not found in retrieved sample | family_diagnostics.json; no forced inclusion |
| TD-MPC2 | Found: Established #8, Emerging #1 | same |
| LLM, MCP, eval harness, providers | Interfaces only, not implemented | interfaces.py |
| Dashboard, Docker/cloud | Not implemented; out of Stage 3 scope | no deployment claimed |

Read experiments/VALIDATION.md for all measurements and limitations. No API keys, paid resources or LLM inference were used. Scores do not establish scientific originality. Stage 4 may build on the stable data/graph/ranking interfaces, but research-quality claims need a curated reference set, better topic recall and semantic analysis.

## Stage 4 update — December 1, 2026

The earlier table is the Stage 3 checkpoint. Stage 4 implementations now exist in engine.py, mcp_server.py, mcp_client.py, assessments.py, providers.py, agent.py, evaluation.py and stage4_cli.py. The official SDK transports actual MCP messages over stdio; all six tools use explicit typed input/output schemas. Semantic outputs never overwrite numerical rankings.

The evaluation protocol is NEW, frozen before model-suite evaluation, with 12 protocol and 12 agent cases. Real scientific/model quality is blocked by missing Gemini free-only credentials and missing local runtime/model. A deterministic fixture demonstrates plumbing and deliberately abstains. Current measured software results and access probes are in experiments/STAGE4_RESULTS.json; source/model tokens and TTFT remain unknown unless actually reported/measured. Human semantic review remains pending.

No Docker/cloud deployment, paid services, fabricated credentials, scientific judgments or member contributions were introduced. Week12_Student_Package remains unchanged. See STAGE4_RUN.md for exact setup and minimum user input.

## Stage 4.1–6 measured update — December 1, 2026

- Installed Ollama qwen3:1.7b Q4_K_M, Docker/Colima/Compose/buildx.
- 56 unit tests pass; 12/12 MCP protocol checks on each stdio and HTTP; 101 protected Stage 3 files unchanged.
- Frozen real local evaluation:2/12 task pass,36 model calls,92,822 input/14,347 output tokens;4/12 accepted outputs all abstained; mean63.89s. Not reliable semantic fallback.
- Actual stopped-container readiness7.417s; cold complete task39.207s failed. Separate small cold-stream TTFT2.015s. Host switch readiness0.315s, same-Gemini task blocked. Controlled API→Qwen recovery attempt36.946s, no usable result.
- Gemini key absent in process/login shell/project .env, quota unknown,zero external generation calls and$0 API/cloud spend. Free-only quota gate implemented. Cloud optional stretch not deployed; measured images ARM64.
- Eight-section Week12 report/runbook/runtime/evidence/ZIP prepared; original CONFIG/A–C and protected files preserved. Original selfcheck53/55,B5 missing genuine original harness evidence.
- Remaining: Gemini setup/verified quota/evaluation, reliable semantic fallback/recovery, human review, original Week11 evidence, member contributions/reflections, full group rehearsal.

Authoritative current report:STAGE41_6_REPORT.md. Numerical baseline unchanged. The prior plans are historical, not current deployment assertions.

## December2 final improvement sprint

Accepted ZIP backed up with original SHA4080a89012d720d14303fa7db1006e71a43a3d044b742d1ac155e9cffef82799. Separate compact mode11/12 frozen acceptance,5/6 semantic tasks,12/12 structured outputs,5 model calls/1,751 input/788 output tokens; mean5.664s. All63 unit tests pass. Original primary agent/provider/checker/data and Qwen baseline untouched. Operational cold controlled-primary→compact recovery8.286s; three-task Docker workflow20.939s with retained VM/images. Categories remain suspect and human review pending; no scientific accuracy claim. Gemini credentials/free quotas missing; no original Week11 harness. B5 remains None and score53/55. Personal contributions/reflections/full group rehearsal remain open. Current evidence:SPRINT_REPORT.md and experiments/sprint/.
