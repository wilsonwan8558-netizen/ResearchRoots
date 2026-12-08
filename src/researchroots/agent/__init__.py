"""Agent module (owner: Kevin): LLM providers, on-demand paper analysis and the MCP agents.

Other modules use `make_provider`, `summarize`, `relate`, `expand_query`, `run_agent`
and `run_compact`. With LLM_PROVIDER=none every function reports that AI is disabled
instead of producing an answer.
"""
from .analysis import AIDisabled, expand_query, filter_relevant, make_provider, relate, summarize
