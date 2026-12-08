# December 10 final demo: proposed 20-minute plan

This is a proposed team schedule, not a claim that these members have rehearsed or authored the implementation. Confirm assignments and each member's contributions before submission. Current run evidence comes from assistant-operated local tests. A successful full group rehearsal and human semantic review remain required.

| Minute | Presenter (proposed) | Audience action/evidence |
|---|---|---|
| 0–1 | Wilson | State the user need: researchers finding seminal-paper candidates, not just a citation viewer. |
| 1–2 | Wilson | Explain heuristics cannot establish scientific originality; show dated provenance. |
| 2–3 | Ruihao | Show 200 genuine cached MBRL papers, retrieval scope and missing coverage. |
| 3–4 | Ruihao | Show citation direction citing→cited; explain external nodes and PageRank. |
| 4–5 | Ruihao | Discover six tools through real MCP, not direct function substitutes. |
| 5–6 | Kevin | Explain bounded model/tool loop and why tool results return to the model. |
| 6–7 | Kevin | Run Established Roots request; show numerical score components. |
| 7–8 | Kevin | Open paper details and an exact abstract quote before semantic judgment. |
| 8–9 | Kevin | Explain category/uncertainty and unsupported-claim rejection; acknowledge failed cases. |
| 9–10 | Wilson | Show Emerging Roots; age-normalized impact is not measured citation growth. |
| 10–11 | Kevin | Query relationships: verified citation differs from uncertain technical inference. |
| 11–12 | Wilson | Compare frozen 12-agent results, protocol results, pending human review and Gemini blocker/results. |
| 12–13 | Hairui | Show container images, actual readiness, persistence and deployment status. |
| 13–14 | Hairui | Plant unavailable model provider; submit explicit fallback request. |
| 14–15 | Kevin | Inspect fallback_switch and actual Qwen answer; report if not usable or >60 seconds. |
| 15–16 | Hairui | Explain host failure separately: same containers, same Gemini API; cannot cure API outage. |
| 16–17 | Wilson | Show measured latency, cold loading, sequential concurrency and capacity limits. |
| 17–18 | Wilson | Distinguish actual $0 API spending, free quotas and hypothetical paid/GPU costs. |
| 18–19 | Ruihao | Show original tests, protected hashes and exact reproduction commands. |
| 19–20 | All | Limitations, what remains before scientific validation, audience questions. |

Four questions: what/for whom (0–4); which model/environment/why (5–6,11–13); how fast/how much (16–18); what fails/how recovered (13–16).

Preflight: free-only project and fresh quota evidence if Gemini is enabled; model/image/snapshot predownloads; wake laptop; ready check; one grounded smoke task; record image/model digests; reserve sufficient quota; prepare visible genuine traces with timestamps. Warm the local model before presentation; label replayed traces explicitly if used. Do not present recorded answers as fresh inference.

Planted failure is controlled provider unavailability, with real Qwen inference and MCP calls. Missing credentials in current rehearsal is explicitly not a measured Google outage. Do not cut shared Wi-Fi and expect Gemini host fallback to work. Stop the relevant cloud endpoint only if it actually exists; otherwise label the host-failure scenario simulated.

If a task exceeds its segment: show its running trace, then an explicitly dated earlier measured run and its failure/pass status. Numerical offline outputs remain legitimate but do not demonstrate restored LLM analysis. No guaranteed sub-minute task recovery until genuine measurements satisfy it.

A full 20-minute clean-laptop group rehearsal is still needed. Local component/complete-task attempts and cold container measurements are recorded under experiments/recovery; they do not imply all four presenters rehearsed successfully.
