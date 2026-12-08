# ResearchRoots

A free, interactive research-literature explorer. Ask a research question: the app picks
search queries, finds a few strong seed papers in OpenAlex, grows the set along their
citations (like Connected Papers), ranks the papers, draws their citation graph and
lets an agent answer from the abstracts through six read-only MCP tools. Papers the agent
cites are ringed in the graph; click any paper for details and citation history. Verified
citations always come from OpenAlex data; anything the model writes is labelled as inferred.

If OpenAlex is unreachable, the app falls back to the frozen 200-paper model-based RL
dataset with a visible notice. Running cost: $0. Only free tiers are used.

Module layout and interfaces: [ARCHITECTURE.md](ARCHITECTURE.md).

## Run locally (conda)

```bash
conda env create -f environment.yml      # once; Python 3.12, env name "researchroots"
conda activate researchroots
copy .env.example .env                   # Windows (macOS/Linux: cp); optional, defaults work
python -m researchroots.app              # -> http://127.0.0.1:8000
```

If PowerShell was not set up with `conda init powershell`, `conda activate` may not change PATH.
This works without activating anything:

```bash
conda run -n researchroots --no-capture-output python -m researchroots.app
```

Tests: `python -m unittest discover -s tests`

Without conda: `python -m venv .venv`, activate it, then `pip install -r requirements.lock -e .` (Python 3.11 or newer).

## Run with Docker

```bash
docker compose up --build                # -> http://127.0.0.1:8000
```

One image, one service. The same image runs on any container host: set the environment
variables below in the host's dashboard. The app listens on `$PORT`.

## Configuration (.env or environment variables)

| Variable | Values | Default |
|---|---|---|
| `DATA_PROVIDER` | `snapshot` (frozen MBRL) / `openalex` (live search) | `snapshot` |
| `MAX_PAPERS` | papers shown (snapshot) / retrieved (live) | `50` |
| `OPENALEX_API_KEY` | optional; without it each keyword returns its first result pages only | empty |
| `LLM_PROVIDER` | `none` / `ollama` / `groq` / `gemini` | `none` |
| `OLLAMA_BASE_URL`, `OLLAMA_MODEL` | local Ollama | `http://localhost:11434`, `qwen3:1.7b` |
| `GROQ_API_KEY`, `GROQ_MODEL` | Groq free tier | empty, `openai/gpt-oss-20b` |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Gemini free tier | empty, `gemini-3.5-flash-lite` |
| `GEMINI_RPM`, `GEMINI_TPM`, `GEMINI_RPD` | client-side free-tier limits; AI pauses when reached | `15`, `250000`, `500` |
| `AUTH_ENABLED`, `AUTH_USERNAME`, `AUTH_PASSWORD` | HTTP Basic password for the site and API (`/health` stays public) | `0`, empty, empty |
| `HOST`, `PORT`, `STATE_DIR` | server binding and runtime state folder | `127.0.0.1`, `8000`, `./state` |

With missing keys the app still starts. Live search falls back to the snapshot with a visible
notice, and AI buttons explain that AI is disabled instead of producing an answer.

## Enabling the optional services

1. **OpenAlex live search**: set `DATA_PROVIDER=openalex`, or pick "Live OpenAlex" in the page. An API key (free) is optional.
2. **Local LLM**: install [Ollama](https://ollama.com), `ollama pull qwen3:1.7b`, set `LLM_PROVIDER=ollama`. In Docker the app reaches the host at `host.docker.internal`.
3. **Free cloud LLM**: create a Groq key without adding a payment method, set `LLM_PROVIDER=groq` and `GROQ_API_KEY`.
4. **Cloud deployment (Render Free)**: New → Web Service → this repo → Docker runtime, no payment method. Set the variables above. Render provides `PORT`. Free instances sleep after 15 minutes idle, so the first request after that is slow.

## Reproducing existing results

```bash
# Frozen ranking replay (no network); compare with experiments/reproducibility.json
python -m researchroots --topic "model-based reinforcement learning" --max-papers 200 --mode both --offline \
  --config config/default.json --cache-dir data/snapshots/mbrl_2026-12-02 --output-dir experiments/replay_<date>

# Frozen 12-task agent evaluation (evaluation/cases.json, unchanged checker)
researchroots-agent protocol-test --output-dir experiments/protocol_<date>
researchroots-agent evaluate --provider local --output-dir experiments/native_<date>
researchroots-agent evaluate --provider local --pipeline compact --output-dir experiments/compact_<date>
```

Never reuse an output directory. Historical reports and scripts are kept unchanged in `docs/archive/`.
