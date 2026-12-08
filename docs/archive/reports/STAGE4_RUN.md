# Stage 4 local operation

The accepted Stage 3 CLI, numerical algorithms, snapshots and validation outputs are frozen. Restore its original files from checkpoints/stage3.tar.gz in a **new directory**, not on top of current work. stage3_manifest.json records the original unborn Git state/untracked files and file hashes; stage3_archive.sha256 verifies the complete archive. No commit or author attribution is fabricated.

## Install and start

From ResearchRoots, use its existing isolated environment:

```bash
.venv/bin/python -m pip install -r requirements-stage4.lock.txt
.venv/bin/python -m pip install --no-deps -e '.[agent]'
.venv/bin/researchroots-stage4 health
```

**One-command startup:** `.venv/bin/researchroots-stage4 serve` starts the actual official-SDK MCP server over stdio and waits for a protocol client. Stdout is reserved for MCP messages; this is not a web service. `health` starts its own real client/server session, initializes, discovers six tools and executes rank_candidates. It tests startup/engine readiness, not the liveness of another running process and not cloud/model availability. Models have independent status fields.

```bash
# Actual protocol tests (new directory)
.venv/bin/researchroots-stage4 protocol-test --output-dir experiments/my_protocol

# Entire reproducible Stage 4 software validation, with raw logs and original regressions
.venv/bin/python scripts/validate_stage4.py

# Deterministic end-to-end SOFTWARE DEMO ONLY, not semantic research analysis
.venv/bin/researchroots-stage4 agent --provider mock \
  --query 'Find established model-based reinforcement learning candidates and assess one cautiously.' \
  --output-dir experiments/my_mock_demo
```

Mock answers deliberately abstain. They exercise the same MCP transport and evidence-validation loop but provide no genuine model-quality result. Generated schemas and traces are under the latest run identified by experiments/STAGE4_RESULTS.json. All nonempty agent/evaluation output directories are protected against overwriting.

## Real Gemini setup — requires user-provided free-only access

No Gemini credential was found or invented. First verify eligible access to `gemini-3.5-flash-lite` in your own AI Studio project, free-only operation without paid billing, regional eligibility and actual RPM/TPM/RPD. Do not enable billing, buy quota or paste your key into chat, source or reports. Free-tier terms can allow product-improvement use: submit only public academic metadata. Using a key cannot programmatically prove your billing tier; `--free-tier-confirmed` is an explicit user assertion, not an automatic guarantee.

In your terminal, set the key without echoing or storing it in shell history:

```bash
read -s 'GEMINI_API_KEY?Gemini free-project key: '; export GEMINI_API_KEY; echo
.venv/bin/researchroots-stage4 agent --provider gemini --free-tier-confirmed \
  --query 'Find established candidates, read their abstracts and assess contributions cautiously.' \
  --output-dir experiments/my_gemini_run
.venv/bin/researchroots-stage4 evaluate --provider gemini --free-tier-confirmed \
  --output-dir experiments/my_gemini_evaluation
```

The read command above is for macOS zsh. In bash, use `read -s -p 'Gemini free-project key: ' GEMINI_API_KEY; export GEMINI_API_KEY; echo`. .env files are not automatically loaded. Keys are passed only in an HTTP header, never URLs or logs, and are not forwarded to MCP subprocesses. Provider error bodies are omitted. Quota exhaustion stops or explicitly switches to an available local fallback; no paid upgrade is attempted.

Gemini settings: requested model `gemini-3.5-flash-lite`, temperature 0, maxOutputTokens 2048, provider-default thinking, nonstreaming, 30-second per-attempt deadline, at most one retry (two attempts). Native returned content, including thought signatures, is replayed in the conversation. Exact returned modelVersion and reported usage are retained when actual access exists; neither is claimed measured today. Thinking-token usage is separate from visible output and relevant to any later cost calculation.

## Local Qwen setup — install/download only after approval

Hardware inspection: MacBook Neo, Apple A18 Pro, 8 GB unified memory. Recorded physical hardware is in config/hardware_observation.json; health separately measures currently free and reclaimable-estimate memory. These are not an inference capacity test. Current free memory was low, so close other applications before any model test.

Proposed smaller fallback is `qwen3:1.7b`, not the larger Stage 2 proposed 4B model. The official Ollama page currently lists Q4_K_M, approximately 1.4 GB and digest prefix 8f68893c685c; this is **external metadata**, not an installed artifact. Official architecture: 28 layers, 8 KV heads, head dimension 128. BF16 KV at 8192 tokens alone is 2*28*8*128*2*8192 = 939,524,096 bytes. Model file + KV + runtime/OS/MCP memory can still exceed currently available memory. Fit, speed and semantic quality remain unmeasured.

After you approve installing the free runtime and downloading the model, install Ollama from its official macOS download, open/start its local server, then:

```bash
ollama pull qwen3:1.7b
.venv/bin/researchroots-stage4 agent --provider local --model qwen3:1.7b \
  --query 'Find established candidates and assess one using available abstract evidence.' \
  --output-dir experiments/my_local_run
.venv/bin/researchroots-stage4 evaluate --provider local --model qwen3:1.7b \
  --output-dir experiments/my_local_evaluation
```

No cloud Ollama key/login is needed or used. The adapter only permits loopback URLs. It reads /api/show and /api/tags before inference, recording actual model digest/quantization/settings rather than trusting a mutable tag. Settings: temperature 0, seed 7, num_ctx 8192, num_predict 2048, think=false, nonstreaming. The agent also limits context to 32,000 JSON characters; this is a software character guard, **not** a tokenizer-certified fit. If the runtime rejects think=false or context limits, record the error and version; do not silently change model settings across comparisons.

Explicit operational failover, once both real providers work:

```bash
.venv/bin/researchroots-stage4 agent --provider gemini --free-tier-confirmed --fallback local \
  --query 'Find candidates with source-grounded analysis.' --output-dir experiments/my_failover
```

No fallback occurs by default and mock is never substituted for a real model. Fallback switches are logged. Mixed-provider runs are operational tests, not isolated model-quality benchmarks.

## Limits, errors and recovery

- MCP process failure: stop the run, inspect trace.jsonl, rerun health and start a new run. Server tools are read-only, so restarting does not duplicate academic writes.
- API 429/5xx/network timeout: one retry maximum, honors numeric/date Retry-After up to a 10-second local wait budget; longer waits return an error. Respect actual daily quotas. Explicit local fallback requires a ready installed model; otherwise return unavailable.
- Invalid or ungrounded final JSON: at most one repair, then reject. Never fill scientific judgments with fixtures. Missing abstracts require unknown category and abstention. Quotes and citation direction are checked, but semantic entailment needs human review.
- Resource bounds: eight model turns, twelve tool calls, at most 20 records per tool, abstracts <=6000 characters, authors <=30, bounded history/edges. Repeated exact calls do not execute again. New output directories avoid overwriting experiments.

Stage 5 Docker/cloud and public endpoints are deliberately absent. No neighboring Week12 files should be edited until separately authorized.

Sources checked December 1, 2026: [official Python MCP SDK](https://github.com/modelcontextprotocol/python-sdk), [Gemini function calls](https://ai.google.dev/gemini-api/docs/function-calling), [Gemini model](https://ai.google.dev/gemini-api/docs/models/gemini-3.5-flash-lite), [Gemini pricing/free tier](https://ai.google.dev/gemini-api/docs/pricing), [Ollama local model](https://ollama.com/library/qwen3:1.7b), [Qwen architecture](https://huggingface.co/Qwen/Qwen3-1.7B/raw/main/config.json), [Ollama chat API](https://docs.ollama.com/api/chat), [Ollama setup](https://docs.ollama.com/quickstart).
