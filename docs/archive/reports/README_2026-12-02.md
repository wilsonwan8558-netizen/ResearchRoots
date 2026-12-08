# ResearchRoots — Stage 3

A local, explainable **seminal-paper candidate discovery** MVP. Established Roots combines citations, internal citation-graph PageRank and age-normalized impact. Emerging Roots separately ranks recent candidates. Neither ranking proves originality, causality or future scientific impact. No LLM, MCP server, dashboard, Docker stack, GPU or paid service is required or implemented.

## Install and run

Python 3.10+ (validated on Python 3.14.6). NetworkX 3.6.1 is the only runtime dependency; unittest is built in. From this repository:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e .
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/researchroots --help
```

Live metadata retrieval (use a new output directory each time):

```bash
.venv/bin/researchroots \
  --topic 'model-based reinforcement learning' \
  --max-papers 200 --mode both \
  --config config/default.json \
  --cache-dir data/cache --output-dir experiments/my_live_run
```

Defaults: quoted phrase in titles/abstracts; round-robin relevance, citation-count and publication-date search streams. `--search-scope fulltext --match terms` reproduces the broader, noisier search policy. `--sampling relevance` disables the other streams. No family/paper names are inserted into these queries. Search matching is delegated to OpenAlex, not a guaranteed topicality test.

Replay the shipped genuine snapshot without any network or credentials:

```bash
.venv/bin/researchroots \
  --topic 'model-based reinforcement learning' \
  --max-papers 200 --mode both --offline \
  --config config/default.json \
  --cache-dir data/snapshots/mbrl_2026-12-02 \
  --output-dir experiments/my_offline_replay
```

Do not reuse an existing nonempty output directory: experiments are never silently overwritten. `--refresh` fetches fresh responses into the cache; preserve the old experiment's snapshot_cache first. Default behavior reuses existing cached responses indefinitely and reports their dates; it does not pretend they are fresh. `--max-requests` bounds all attempted HTTP calls including retries (default 20). No paid endpoints, account creation or prepaid top-ups are performed.

Optional credentials: `export OPENALEX_API_KEY=...` with your own verified free key. Never commit it; .env.example is documentation, not automatically loaded. Key travels in an Authorization header, never in cached URLs. The December 1, 2026 [authentication docs](https://help.openalex.org/api/authentication/) allow anonymous first-page queries and require a verified key for cursor continuation. The client starts authenticated pagination at cursor `*`, follows next_cursor and detects repeats. Offline replay of keyed cached pages needs no key. Without a key, each stream is limited to its first 100 results; fewer than the requested unique count may be available. Current [budgets/limits](https://help.openalex.org/api/llm-quick-reference/) must be checked on the user's account; the client spaces requests, honors Retry-After up to 60 s, bounds retries for 429/5xx/network failure, and stops on authentication errors rather than inventing credentials. It never prints response bodies or secret headers as errors.

## Structure

```text
src/researchroots/
  client.py       OpenAlex requests, pagination, retries and raw-response cache
  models.py       parsing, abstract reconstruction and stable-ID deduplication
  graph.py        NetworkX citation graph, PageRank and coverage statistics
  ranking.py      separate Established/Emerging scoring functions
  validation.py   title-family diagnostics, separate from scores/retrieval
  cli.py          pipeline, exports and provenance
  interfaces.py   Stage 4 Protocol contracts only
tests/            unit tests; fixtures explicitly synthetic, test use only
config/           checked JSON ranking configuration
data/cache/       working cache (ignored by Git)
data/snapshots/   genuine frozen OpenAlex responses for offline reproduction
experiments/      actual runs, snapshot caches, validation report and test log
```

## Data, identifiers and missingness

Each normalized paper has OpenAlex ID, DOI where available, title, authors, publication date, cumulative cited_by_count, reconstructed abstract, referenced works, reported yearly citation counts and source update date. Unknown dates/counts/abstracts stay null, not fabricated zeros. Repeated DOI or OpenAlex IDs are unioned, including transitive aliases. One entire newest source record wins; citation counts from different versions are not added. Distinct preprint/journal records with no shared identifier may remain separate. Rejected records and deduplication counts are exported.

The cache stores the exact parsed API JSON, retrieval timestamp, request URL and SHA-256 integrity digest. Snapshots used by each experiment are copied into its own snapshot_cache. summary.json includes exact queries, software versions, data hashes, configuration, network/cache counts, missingness, elapsed time and warnings. Default scoring date is the **UTC snapshot date**, fixed for offline replay; the observed run was December 1 Eastern / December 2 UTC. `--as-of` may be later, but cannot predate the data snapshot, since current citation totals are not historical backtest observations. Keep Python/dependency versions pinned for exact replay; summaries intentionally differ in elapsed time and cache counters.

## Graph semantics

Edge **A → B means A cites B**. Retrieved papers have `retrieved=true`; external referenced IDs are explicit stub nodes with no invented metadata. Self-references are omitted and counted. External nodes are exported but not expanded by extra API requests.

Ranking PageRank runs on the retrieved **induced** subgraph only, not on unknown outgoing links of external stubs. It estimates importance within this sample, not global field influence. A pure-Python power iteration on the NetworkX graph avoids scipy/numpy dependencies; sorted accumulation makes separate-process results deterministic:

`P(v) = (1-d)/N + d * [sum(P(u)/out_degree(u), u→v) + dangling_mass/N]`, `d=0.85`.

Convergence uses total L1 change <1e-12, max 1000 iterations. Teleport and dangling distributions are uniform. A two-node analytic test checks that the cited node gets about .6491 and the citing node .3509. In-degree counts observed incoming citations in the sample; OpenAlex citation_count is global source metadata, a different quantity. Coverage is internal observed edges / all observed reference edges, not all references ever published or all incoming citations.

## Mathematical rankings

Let `C` be cumulative source citations, `a = days_since_publication/365.25`, and `I=C/max(1,a)`. **I is annualized cumulative impact, NOT measured citation growth.** The one-year floor reduces newborn-paper explosions. For nonnegative component x within the eligible ranking cohort:

`L(x) = log(1 + max(0,x)) / log(1 + max_cohort(max(0,x)))`.

If the maximum is zero, normalized known values are zero; unknowns remain null. The normalization is sample-dependent and scores are not comparable across different retrieved corpora.

- **Established:** `S = .45 L(C) + .35 L(P) + .20 L(I)`.
- **Emerging:** eligibility requires known nonfuture date, age <=5 years and >=3 citations. Recency `R=2^(-a/2)`. `S = .35 R + .50 L(I) + .15 L(max(0,g))`.
- Historical growth `g=(Y[t-1]-Y[t-2])/max(1,Y[t-2])` uses **two explicitly reported consecutive complete calendar years** of annual citation incidence from counts_by_year; absent years are not zero-filled. Current-year counts are excluded. Negative g is preserved raw, clipped to zero only for scoring. These are retrospective citation-history counts as retrieved now, not archived data available at that past date.
- For each paper, unavailable components receive zero weight and remaining configured weights renormalize to sum to one. Effective weights are exported. If growth is unavailable, the default emerging weights become .35/.85 and .50/.85. Differing evidence availability can affect comparability; inspect components rather than treating scores as calibrated probabilities.
- Established permits unknown dates using available components; future-dated papers are excluded from both rankings. Emerging rejects unknown dates/counts. Both modes can rank the same paper. Ties break by stable ID. No arbitrary title/author/family bonuses exist.

Settings, half-life, eligibility and weights are configurable in config/default.json and validated. Defaults are illustrative, not tuned against a seminal-paper gold set.

## Outputs and actual validation

Each run exports papers.json; citation_graph.json and .graphml; established_roots and emerging_roots in JSON/CSV; scoring_components.json; graph_statistics.json; family_diagnostics.json; summary.json; and snapshot_cache/. JSON is canonical; CSV strings that might trigger spreadsheet formulas are escaped.

See experiments/VALIDATION.md for exact top 10s, actual retrieval provenance, timing, family gaps and replay checks. The primary scoped run retrieved 200 unique papers, 500 internal citation edges and 5,182 external reference nodes; 36 papers qualify as Emerging. TD-MPC2 appears, but canonical PlaNet, Dreamer and TD-MPC were not found in this sample. Name-only “Dreamer” matches are labeled ambiguous. Family checks are diagnostics, never inclusion criteria or score adjustments. Synthetic unit fixtures are not mixed into these experiments.

## Limits and Stage 4 boundary

Search and small-sample graph coverage are the main risks. Surveys, indirect matches and high-citation application papers can outrank original methods. A five-year emerging window is a configurable convention; growth cohorts can lag by a year. No semantic assessment, expert-labelled ranking quality, retraction filtering, causal idea lineage or future-impact claim is implemented. The snapshot is not a historical backtest.

Stage 4 should implement the Protocols in interfaces.py with ID-linked evidence, then add read-only MCP wrappers around these existing modules, a dated expert evaluation set, Gemini/local-provider adapters and a dashboard consuming the exported JSON. Docker is a later packaging layer. These components intentionally do not exist yet. Neighboring Week12 files are not used or modified.

## Stage 4 extension

The Stage 3 description above records the frozen numerical baseline. Stage 4 now adds a genuine official-SDK MCP server, bounded provider-independent agent, evidence schemas and a new 24-case evaluation protocol. See [STAGE4_RUN.md](STAGE4_RUN.md), [STAGE4_REPORT.md](STAGE4_REPORT.md) and [evaluation/PROTOCOL.md](evaluation/PROTOCOL.md). Install the optional `agent` extra with the pinned Stage 4 lock file.

The core source algorithms, genuine snapshots and original validation artifacts are unchanged; checkpoints/ contains a restorable archive and original Git-state/file-hash manifest. Real Gemini access and the proposed local Qwen runtime/model are not available yet. Mock runs validate software only. No Stage 4 results should be relabeled as Week 11 harness evidence.

## Current deployment checkpoint (Stage 4.1–6)

See [STAGE41_6_REPORT.md](STAGE41_6_REPORT.md) for genuine Qwen evaluation, cold starts and failed recovery results. Historical Stage 3/4 reports remain as dated records. Current local container guide: [DEPLOYMENT_RUN.md](DEPLOYMENT_RUN.md); start with `sh scripts/compose.sh up -d --build` after Docker/Ollama prerequisites. Gemini free-only access and account quotas remain blocked; no paid APIs were called. Qwen passed 2/12 frozen agent tasks, so it is not a reliable semantic fallback yet.

## December2 improvement sprint

[SPRINT_REPORT.md](SPRINT_REPORT.md) compares the preserved2/12 Qwen baseline with a separate11/12 compact fallback (5/6 semantic cases; human category review pending). POST /compact is opt-in; the primary agent/providers/frozen evaluator are unchanged. New real cold local three-task workflow completed in20.939s. Gemini access/account quotas and original Week11 evidence remain unavailable; selfcheck remains53/55.
