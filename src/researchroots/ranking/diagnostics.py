"""Title-family diagnostics only, never used by retrieval or ranking."""
import re

FAMILIES = {
    "PlaNet":[r"\bplanet\b", r"learning latent dynamics for planning from pixels"],
    "Dreamer":[r"\bdreamer\w*\b",r"dream to control",r"mastering diverse domains through world models",r"mastering atari with discrete world models"],
    "TD-MPC":[r"temporal difference learning for model predictive control",r"\btd[ -]?mpc(?![ -]?2)\b"],
    "TD-MPC2":[r"\btd[ -]?mpc[ -]?2\b"],
}


def inspect_families(papers, established, emerging):
    er = {r["id"]:r["rank"] for r in established}
    mr = {r["id"]:r["rank"] for r in emerging}
    return {name:[{"id":p.id,"title":p.title,"established_rank":er.get(p.id),"emerging_rank":mr.get(p.id),
                   "match_kind":"ambiguous_name_only" if name in ("Dreamer","PlaNet") and not any(re.search(pattern,p.title or "",re.I) for pattern in patterns[1:]) else "family_title_match",
                   "caveat":"Title-based diagnostic, not verified authorship/lineage."}
                  for p in papers if any(re.search(pattern,p.title or "",re.I) for pattern in patterns)]
            for name,patterns in FAMILIES.items()}
