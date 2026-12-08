# Git repository contents and reproduction

This repository tracks the current validated source, tests, configuration examples,
Docker setup, project-authored documentation, frozen evaluation definitions, genuine
OpenAlex snapshots, and selected immutable experiment evidence. It intentionally
excludes live caches, model weights, environments, secrets, temporary artifacts,
duplicate exploratory graph exports, instructor handouts, and the neighboring
Week12_Student_Package submission. Exclusions keep those files local; nothing was
deleted or rewritten to prepare this repository.

The existing .env.example contains empty credential fields. Keep real keys in the
ignored .env file and account-specific quota evidence in the ignored
config/gemini_quota.json. Never commit either file. No hosted model calls are needed
for unit tests, offline numerical ranking or local Qwen execution.

## Fresh clone

Use Python 3.14 for the pinned environment:

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install -r requirements-stage4.lock.txt
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m unittest discover -s tests -q
.venv/bin/researchroots-stage4 protocol-test --output-dir experiments/new_protocol_run
```

Docker/Ollama prerequisites and commands are in DEPLOYMENT_RUN.md. Weights are not
bundled: download qwen3:1.7b through Ollama when needed. Gemini requires separately
verified eligible free-only access and project quotas; no access is implied by cloning.

Historical evaluation directories are tracked evidence. Do not overwrite them when
rerunning. The compact experiment script uses a fixed historical output path, so use
this equivalent invocation with a new empty output directory:

```sh
.venv/bin/python - <<'PY'
import asyncio
from researchroots import evaluation
from researchroots.compact_fallback import CompactQwen, run_compact
original = evaluation.run_agent
evaluation.run_agent = run_compact
try:
    asyncio.run(evaluation.evaluate(CompactQwen(), 'experiments/new_compact_run'))
finally:
    evaluation.run_agent = original
PY
```

The original checker and frozen cases remain unchanged. Informational tasks handled
by the deterministic pipeline are not evidence of LLM reasoning; human semantic
review is still pending. Read SPRINT_REPORT.md for limitations and measured results.

## Historical integrity and course-only helpers

Canonical data/snapshots files are sufficient for offline execution and unit tests.
checkpoints/stage3.tar.gz is retained because it is the immutable original baseline
used by the integrity records; its contents were included in the secret audit.
Its SHA-256 must match checkpoints/stage3_archive.sha256.

The old full-workspace baseline_integrity helper also expects historical cache and
duplicate output paths deliberately excluded from Git. Inspect the archive in a
separate temporary directory if those historical files are needed; do not unpack it
over current source. The absence of a working cache in a fresh clone is intentional,
not evidence that frozen algorithms or results changed.

Week12 packaging/grading scripts refer to the separate course package, which is not
uploaded. Those optional course-only commands need the user's local package and
pristine instructor files. The research runtime, canonical snapshots and tests are
self-contained in this repository.
