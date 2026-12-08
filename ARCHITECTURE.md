# ResearchRoots architecture (V3)

Principles: simple, modular, reproducible, zero cost. A **modular monolith**: one Python
application, one Docker image, clear module boundaries so each member can change their
module without understanding the rest.

```
Browser (frontend/: HTML + CSS + JS + Cytoscape.js)
   │  REST /api/...
   ▼
app.py ── api/ (routes, corpus registry, status)
            ├── data/     Corpus: snapshot or live OpenAlex  ──► OpenAlex (free)
            ├── ranking/  graph + PageRank + scores (frozen formulas)
            ├── agent/    LLM providers, summary, relation, MCP agents ──► Ollama / Groq / Gemini (free)
            └── mcp/      MCP server (stdio subprocess) reads the same Corpus
```

## Modules and owners

| Folder | Owner | Responsibility | Public interface |
|---|---|---|---|
| `src/researchroots/data/` | Ruihao | OpenAlex client and cache, parsing, de-duplication, corpus building | `load_snapshot()`, `search_openalex(topic, keywords, max_papers, api_key)`, `Corpus`, `load_corpus_file(path)` |
| `src/researchroots/ranking/` | Wilson | citation graph, PageRank, Established/Emerging scores | `analyze(papers, as_of, config) -> {graph, stats, established, emerging, components}` |
| `src/researchroots/agent/` | Kevin | providers, on-demand summary and relation, native and compact MCP agents, frozen evaluation | `make_provider()`, `summarize()`, `relate()`, `expand_query()`, `native.run_agent()`, `compact.run_compact()` |
| `src/researchroots/mcp/` | Kevin / Ruihao | six read-only MCP tools (protocol unchanged) | `python -m researchroots.mcp.server`, `client.connect(corpus_file=...)` |
| `src/researchroots/api/` + `app.py` + `frontend/` | Hairui | HTTP API, website, status, deployment | routes below |
| `models.py` | shared | `Paper` record and the OpenAlex parsing rules | change only after group agreement |
| `config.py` | shared | all settings from environment variables | `settings()` |

## Shared data

- `Paper` (`models.py`): `id` (OpenAlex URL), `title`, `authors`, `publication_date`, `citation_count`, `doi`,
  `referenced_works`, `abstract`, `references_available`, `counts_by_year`, `aliases`, `source_updated_date`.
  Unknown values stay `null`, never invented zeros.
- `Corpus` (`data/corpus.py`): the current paper set plus its graph and rankings, `topic`, `as_of`, `provenance`
  (`mode` = `snapshot` or `live`). Its `id` is `snapshot` or a content hash.
- Ranking rows: `rank`, `id`, `title`, `score`, `normalized_components`, `raw`, `effective_weights`.

**One corpus for API and MCP.** The API keeps live corpora in memory. Before an agent run it writes
the corpus to `STATE_DIR/corpora/<id>.json`, and the MCP subprocess loads exactly that file through
`RESEARCHROOTS_CORPUS_FILE`. Without the variable, MCP serves the snapshot.

## REST API

| Method and path | Purpose |
|---|---|
| `GET /health`, `GET /ready` | liveness; real MCP handshake and tool call |
| `GET /api/status` | data source, snapshot, LLM provider, MCP |
| `POST /api/explore` `{topic, keywords[], source, max_papers}` | build a corpus (live, or snapshot fallback with `notice`) |
| `POST /api/keywords` `{topic}` | AI keyword suggestions (topic only when AI is off) |
| `GET /api/corpus/{id}?top=50` | provenance, stats, rankings, graph nodes and edges |
| `GET /api/corpus/{id}/search?q=` | lexical search in the corpus |
| `GET /api/corpus/{id}/paper/{paper_id}` | details, yearly citations, ranks, references and cited-by in the corpus |
| `POST /api/corpus/{id}/summary` `{paper_id}` | LLM summary; quote verified against the abstract |
| `POST /api/corpus/{id}/relation` `{a, b}` | verified citation facts and, if AI is enabled, a labelled inference |
| `POST /api/corpus/{id}/agent` `{query, mode}` | native or compact MCP agent over that corpus |
| `GET /api/evaluation` | existing measured agent-evaluation results |

## Run modes and failure demos

The same code runs everywhere, and only environment variables change.

| Failure | What still works | How to demo |
|---|---|---|
| Cloud host down | the whole site on localhost | `python -m researchroots.app` or `docker compose up` |
| LLM unavailable | search, rankings, graph, details; AI panels say AI is unavailable | `LLM_PROVIDER=none`, or stop Ollama |
| OpenAlex unavailable | frozen MBRL snapshot with an explicit notice | disconnect the network and run a live search |

## Frozen evidence (do not modify)

`models.py`, `ranking/graph.py`, `ranking/ranking.py`, `data/openalex.py` (moved unchanged from
`models.py`, `graph.py`, `ranking.py`, `client.py`), `config/default.json`, `data/snapshots/`,
`evaluation/` (cases, schemas, protocol), `experiments/`, `checkpoints/`.
Old paths of moved files: `engine.py → data/corpus.py`, `mcp_server.py → mcp/server.py`,
`mcp_client.py → mcp/client.py`, `agent.py → agent/native.py`, `compact_fallback.py → agent/compact.py`,
`assessments.py → agent/schemas.py`, `evaluation.py → agent/evaluation.py`, `stage4_cli.py → agent/cli.py`,
`service.py → api/routes.py + app.py`. Archived scripts in `docs/archive/scripts/` still use the old paths.

**Cross-platform note:** the replay gives identical papers, graph, statistics and ranking order on
every OS, but a few scores differ in the last 1–2 float bits (`math.log1p` comes from the platform C
library), so byte hashes of ranking files are not portable. `tests/test_agent.py::test_rankings_match_archived_reference`
checks every value against the archived run in `checkpoints/stage3.tar.gz` instead.

## Development rules

- Change only your own module. Changing `models.py`, the corpus or ranking row format, or the API needs group agreement and a PR.
- Reuse code instead of rewriting it, and add no extra abstraction layers or helper scripts.
- Use English names that say what the code does; no stage or sprint names in code.
- Store results as JSON or CSV under `experiments/<descriptive_name>/`, from real runs only. Add an allow-list line in `.gitignore`.
- Never commit `.env` or keys. Use free tiers only; when a quota runs out, stop instead of paying.
- Documentation: this file and `README.md` only.
