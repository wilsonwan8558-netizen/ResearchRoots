# ResearchRoots release run guide

ResearchRoots is a local research assistant over the genuine frozen 200-paper OpenAlex snapshot. Rankings are heuristics, and semantic judgments require human review. Historical Stage 3/4 reports are retained; current measurements are in STAGE41_6_REPORT.md and experiments/stage41_qwen_frozen/.

## Start locally

Prerequisites: Python 3.14 for the pinned source environment; Docker engine and Compose (Docker Desktop or free Colima); Ollama with qwen3:1.7b. The measured laptop uses Colima researchroots, 2 CPUs/2 GiB RAM. Installation and image downloads require internet; once images and model exist, cached research data and local inference work offline.

On this Mac, start the retained VM with `colima start researchroots`. Start Ollama in another terminal with `OLLAMA_HOST=127.0.0.1:11434 OLLAMA_NUM_PARALLEL=1 OLLAMA_MAX_LOADED_MODELS=1 ollama serve` if it is stopped, then `ollama pull qwen3:1.7b` once. The installed model occupies 1,359,293,444 bytes; model weights are not bundled.

One command from the ResearchRoots root:

```sh
sh scripts/compose.sh up -d --build
```

Readiness: `curl --fail http://127.0.0.1:8000/ready`. This initializes MCP, discovers tools and executes a real ranking call. It explicitly does not establish model availability. Ports are bound to laptop loopback. Local service limit is one active analysis; concurrent requests return HTTP 429. No multiuser capacity is promised.

Real local inference:

```sh
curl --max-time 600 -sS http://127.0.0.1:8000/analyze -H 'Content-Type: application/json' -d '{"provider":"local","query":"Find one established candidate using rank_candidates, then read paper details and cautiously assess its contribution using exact abstract evidence."}'
```

A 503 containing metrics means no answer passed evidence/schema validation. Never present rejected output as verified analysis. `/health` is application/MCP readiness, not a model quality gate. This small model may be slow and may abstain or fail; read measured results before the demo.

Stop app: `sh scripts/compose.sh stop`. Stop model: `ollama stop qwen3:1.7b`. Stop dedicated VM: `colima stop researchroots`. Logs: `sh scripts/compose.sh logs --tail 100`. Logs contain public queries and academic evidence; do not put confidential content in prompts.

## Gemini free-only setup (blocked until these steps are completed)

1. Open https://aistudio.google.com/api-keys and choose/create an eligible free project. Do not activate billing, purchase credits or change to a paid tier. If eligibility requires payment, stop and use local Qwen.
2. Create a key and put `GEMINI_API_KEY=...` in the ignored ResearchRoots/.env using your editor. Never paste it into chat, commit it, put it into an image or print the file. Add `RESEARCHROOTS_GEMINI_FREE_CONFIRMED=1` only after confirming free-only status.
3. In https://aistudio.google.com/rate-limit verify the exact available model ID and its current RPM, input TPM and remaining daily requests. Documentation does not guarantee project quotas. RPD resets midnight Pacific; account for other project users.
4. Copy `config/gemini_quota.example.json` to `config/gemini_quota.json`. Enter your verified model, timestamp with timezone, actual remaining requests/RPM/TPM, reserve 80 requests, and free_only_confirmed=true. Values in the example are deliberate zeros, not claimed quotas. If a different Flash-Lite model is available, pass `--model` to CLI; set RESEARCHROOTS_GEMINI_MODEL in .env for the HTTP service as well (default gemini-3.5-flash-lite).
5. Restart agent to load the ignored .env. Run one smoke test before evaluating. Every HTTP attempt (including retries) consumes a local conservative ledger reservation. The gate blocks stale (>24h), unverified, mismatched or exhausted evidence. It does not introspect provider billing or synchronize other users' usage; recheck AI Studio.

Default Gemini request: POST /analyze with provider=gemini. Explicit fallback: also set fallback=true. A missing key triggers a genuine credentials failure and local fallback without calling Google. Cloud-container switching alone cannot fix shared model API failure.

## Source execution and frozen evaluation

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-stage4.lock.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/researchroots-stage4 protocol-test --output-dir experiments/new_protocol
.venv/bin/researchroots-stage4 agent --provider local --timeout 120 --query 'Find an established candidate with exact abstract evidence.' --output-dir experiments/new_smoke
.venv/bin/researchroots-stage4 evaluate --provider local --timeout 120 --output-dir experiments/new_qwen_evaluation
```

Use fresh empty output directories. The 24 frozen cases comprise 12 protocol software checks and 12 agent task checks. Cases/schema/snapshot hashes must remain unchanged. Gemini evaluation additionally requires `--free-tier-confirmed`, a verified quota file and a matching `--model`. Do not run it without budget headroom; see report arithmetic. The unavailable Week 11 harness is a separate blocker.

## State, secrets and cloud plan

Immutable source/snapshot is baked into each image; shared engine ranking code remains frozen. The researchroots_state named volume persists bounded run traces and quota ledger across restarts. Model artifacts persist in the host's Ollama storage. config/ is mounted read-only for quota facts; .env is loaded at runtime and excluded from build context. Do not delete state to bypass quota accounting. Back up necessary public run outputs before recreating volumes.

Container MCP uses streamable HTTP; source CLI defaults to stdio. Same tool schemas, source data and agent logic. Measured images are Linux ARM64. A host must support that architecture, or build an architecture variant from the same pinned Dockerfile/source; AMD64 builds and cloud execution are not validated. Mac Colima reaches loopback-host Ollama through host.lima.internal. For Docker Desktop set RESEARCHROOTS_OLLAMA_URL=http://host.docker.internal:11434 in Compose environment; verify connectivity rather than assume it. Cloud services cannot access the laptop model; switch the client to laptop containers for that fallback.

Cloud deployment is not completed. Cloud Run requires billing enablement, which is unauthorized. Render Free is an evaluated alternative with 750 shared service-hours/month, sleep after 15 idle minutes, about a minute to wake and ephemeral state. Two services consume 1,440 hours in a 720-hour month, exceeding allowance by 690; use brief rehearsals, not an always-on two-service claim. Before any public deployment, configure access control, external MCP endpoint, runtime secrets, durable quota ledger and verified bandwidth/build limits; loopback-only local defaults are not a public production security design. No account or public URL has been provisioned.

## December2 opt-in compact fallback (primary unchanged)

POST /compact uses deterministic MCP retrieval/graph/ranking and one compact Qwen assessment when abstract evidence is available. It is a separate experimental workflow, not improved LLM tool selection. The original /analyze path and native-agent fallback remain unchanged. Use the same start/health commands above.

```sh
curl --max-time 60 -sS http://127.0.0.1:8000/compact -H 'Content-Type: application/json' -d '{"query":"Find an established candidate, inspect its abstract and cautiously report its contribution with source evidence."}'
```

In the embedded ZIP run from deploy/app: `python -m pip install -r requirements-stage4.lock.txt`, `python -m pip install --no-deps -e .`, then `python scripts/compact_cli.py --query 'Find an emerging candidate with abstract evidence.' --output-dir experiments/new_compact`. Use an isolated Python3.14 environment; no paid service is called. To rerun the unchanged frozen checker on compact mode: `python scripts/evaluate_compact.py`. That script requires a fresh/absent experiments/sprint_compact_frozen_v2 output directory. Full per-case original and new results are in deploy/evidence; README/reference paths in historical reports refer to the original repository.

HTTP503 plus degraded_result indicates numerical-only service: warning, unchanged verified rankings and provenance, answer=null. Never count that as semantic recovery. Missing abstract/unknown-paper results explicitly abstain. Pipeline is bounded55 seconds, local model timeout45 seconds, no retries. Complex intent routing and contribution categories remain limitations requiring review. The known A03 abstract/criterion mismatch stays a failed task. No Gemini access or cloud deployment is implied.
