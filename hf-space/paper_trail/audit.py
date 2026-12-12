"""Build an audit report from the run's traces and save it as an artifact in the shared context."""
from __future__ import annotations

import collections
import json
from pathlib import Path

from .pipeline import ROOT, state_path, token_summary


def audit_report(store, run_id: str = "demo", runs_dir=ROOT / "runs", out_dir=ROOT / "reports") -> tuple[str, Path, str]:
    state = json.loads(state_path(run_id, runs_dir).read_text())
    ds = state["decisions"]
    by = collections.Counter(d["intervention"] for d in ds)
    tok = token_summary(state)
    rows = "\n".join(f"| {d['invoice']} | {d['day']} | {d['vendor']} | {d['amount']:,.2f} | {d['tool']} | {d['intervention']} | "
                     f"{', '.join(d['rules']) or 'default'} | {'yes' if d['memory_informed'] else ''} |" for d in ds)
    l = state.get('llm') or {}
    llm_line = (f"{l.get('model')} (free tier): {l.get('calls', 0)} calls, {l.get('cache_hits', 0)} cache hits, {l.get('errors', 0)} errors. It reads emails and writes summaries; the policy guard decides every action." if l.get('backend') == 'gemini' else 'Off (deterministic checks only).')
    md = f"""# Audit report: run {run_id}

Backend: {state['backend']}. Decisions traced: {len(ds)} across {len({d['invoice'] for d in ds})} invoices.
Invoices skipped on resume (already decided before a failure): {state.get('resumed', 0)}.

## Language model
{llm_line}

## Outcomes
{chr(10).join(f'- {k}: {v}' for k, v in by.most_common())}
- Decisions informed by another agent's earlier block (shared memory): {sum(d['memory_informed'] for d in ds)}

## Context sent per risk check (estimate, about 4 characters per token)
- Without shared context (full history and policy each time): {tok['baseline_tokens_est']:,} tokens
- With shared context retrieval: {tok['shared_context_tokens_est']:,} tokens
- Reduction: {tok['reduction_pct']}% over {tok['checks']} checks

## Every decision
| Invoice | Day | Vendor | Amount (USD) | Tool | Decision | Rules fired | Used shared memory |
|---|---|---|---|---|---|---|---|
{rows}
"""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"audit-{run_id}.md"
    path.write_text(md)
    conv = store.start_conversation("auditor", f"{run_id}-audit", "Audit report")
    h = store.put_artifact(conv, "auditor", path.name, md.encode(), "text/markdown")
    return md, path, h
