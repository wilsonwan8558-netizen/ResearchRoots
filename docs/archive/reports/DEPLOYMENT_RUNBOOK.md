# ResearchRoots and checkpoint recovery runbook

Scope: actual laptop agent/MCP containers, real local Qwen, conditional Gemini access, and the separate provided toy Shop. No cloud endpoint exists. Timings/results are in experiments/recovery/*.json; successful switching does not establish successful task recovery.

## Failure 1: cloud agent or MCP endpoint unavailable

Detect: client connection deadline, HTTP 5xx, or failed /ready. On laptop, `curl --max-time 5 --fail http://127.0.0.1:8000/ready` performs MCP initialization/tool discovery/ranking; it does not test Gemini. Inspect `sh scripts/compose.sh logs --tail 100 mcp agent`. A missing model credential is a different failure.

Act: proposed operator Hairui switches client URL to http://127.0.0.1:8000 and runs `sh scripts/compose.sh up -d --no-build` with already downloaded identical images. Keep the same Gemini runtime secrets and freshly verified quota facts; POST /analyze with provider=gemini and the normal research query. Require a validated, evidence-grounded task response. Rehearsal uses a controlled unreachable localhost port as the primary URL, explicitly a simulated cloud-host failure. The real same-API task remains blocked if Gemini access/quota is unavailable. Target is <60 seconds including the task; do not replace that target with readiness-only timing.

Roll back: return the client to primary only after /ready and a grounded Gemini query succeed. Preserve state volume, quota reservations and evidence provenance. Never delete quota state to force requests. If MCP snapshot integrity fails, stop analyses and rebuild from the protected snapshot; do not silently substitute synthetic papers.

## Failure 2: Gemini API unavailable, rate-limited or quota exhausted

Detect: provider metrics distinguish credentials, quota_unverified, rate_limit, timeout and network errors. Inspect API status and account quota without printing keys. HTTP 429 uses bounded Retry-After; retry wait >10 seconds stops rather than hanging. No retries for auth errors. Container readiness alone does not diagnose the model.

Act: proposed operator Kevin enables explicit local fallback by POST /analyze with provider=gemini,fallback=true. The fallback selects qwen3:1.7b via Ollama and records fallback_switch; it never substitutes mock output. Start Ollama/pull weights beforehand. If cloud cannot reach the laptop model, switch client to laptop application first. A usable recovery requires a validated non-abstained paper assessment with source evidence, not merely a fallback event. Inspect real latency and pass rates before presenting it as a <60-second recovery. If no accepted result is produced, say the semantic service is degraded; actual MCP numerical rankings remain available and must be labeled numerical output.

Roll back: disable fallback only after a real Gemini smoke task and current free-tier quota verification. Do not create extra accounts or activate billing to avoid quotas. Retain model/snapshot/evaluation versions. Model inferences and exact quotes still require human semantic review.

## Failure 3: side-effect response is lost (provided Shop exercise)

Detect: the unmodified Shop intentionally raises TimeoutError after charging on every fourth attempt. Run `python3 -B deploy/run_local.py --health` in the Week12 package: 20 intended sequential orders should produce 20 charges with keys, compared with 26 without keys.

Act: construct make_key(run_id, intended_step) once and retry identical payload with the same key. deploy_lab.place_order checks shop.results before charging. All six ResearchRoots MCP tools are read-only; the research app has no paper-purchase or saved-list mutation tool. Local run traces/exports are separate filesystem outputs, not real charges.

Roll back: stop writes when a durable outcome is ambiguous; reconcile charge/order records. The toy ledger is in-memory and covers sequential retries only. Production writes would need durable atomic unique keys, payload validation and charge/result commit. Restarting the toy store loses its keys; reverting code cannot reverse a charge. Do not claim this exercise proves concurrent or crash-safe financial correctness.

## December2 verified opt-in compact recovery

Detect: primary /analyze returns unavailable/credentials/quota/timeout, while /ready confirms actual MCP access. The original native-agent Qwen path has poor measured quality; its provider-switch event alone is not recovery.

Act: keep the primary code unchanged and explicitly POST /compact with the same research query. This performs deterministic MCP ranking/retrieval and uses compact local Qwen only for abstract-based semantic reporting. December2 assistant-operated cold rehearsal: ready7.548s; controlled missing-key primary plus first non-abstained source-grounded task8.286s; three-task workflow20.939s from stopped services. VM/prebuilt images retained; model unloaded before start. These are operational successes, with human semantic review pending and suspect category labels disclosed. No same-Gemini cloud-host recovery is claimed.

Roll back: point the client back to /analyze only after a grounded primary smoke and verified free quota. /compact failure yields answer=null plus a numerical-only warning/rankings/provenance and503; stop semantic claims rather than counting degraded ranking output as recovery. Retain original and new traces. Source guardrails and all frozen acceptance criteria remain unchanged.
