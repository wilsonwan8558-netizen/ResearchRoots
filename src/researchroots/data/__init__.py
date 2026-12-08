"""Data module (owner: Ruihao): OpenAlex retrieval, parsing, de-duplication and corpora.

Other modules only use `Corpus`, `load_snapshot`, `search_openalex` and `load_corpus_file`.
"""
from .corpus import (Corpus, DEFAULT_TOPIC, SNAPSHOT_DIR, load_corpus_file, load_snapshot,
                     search_openalex)
from .openalex import OpenAlexClient, RetrievalError
