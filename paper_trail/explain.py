"""Answer "why did the agent do that?" for one invoice, from the stored traces, in plain language."""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .guard import POLICY_PATH
from .pipeline import ROOT, state_path


def _rule_text() -> dict:
    pol = yaml.safe_load(Path(POLICY_PATH).read_text())
    return {r["id"]: r["description"] for r in pol["rules"]}


def _meta(m: dict) -> dict:
    md = m.get("metadata") or {}
    return json.loads(md) if isinstance(md, str) else md


PLAIN = {
    "Proceed": "went ahead",
    "Request Human Approval": "stopped and asked a person to approve",
    "Seek Information": "paused and asked for missing information",
    "Abstain / Block": "refused to do it",
    None: "refused to do it because the check itself failed",
}


def explain(store, invoice_id: str, run_id: str = "demo", runs_dir=ROOT / "runs") -> str:
    state = json.loads(state_path(run_id, runs_dir).read_text())
    day = next(str(d["day"]) for d in state["decisions"] if d["invoice"] == invoice_id)
    conv = state["days"][day]
    rules = _rule_text()
    turns = {a: [m for m in store.get_turns(cid, a) if _meta(m).get("invoice") == invoice_id] for a, cid in conv.items()}
    lines = [f"# Why did the agents do that? Invoice {invoice_id}", ""]
    for m in turns["intake"]:
        lines += [f"1. **Intake read it.** {m['input']}. {m['output'].rstrip('.')}.", ""]
    for m in turns["vendor_risk"]:
        lines += [f"2. **Vendor-Risk checked what the team already knows.** {m['output'].rstrip('.')}.", ""]
    n = 3
    for m in turns["approver"]:
        d = _meta(m).get("decision", {})
        verb = PLAIN.get(d.get("intervention"), "did something unexpected")
        why = "; ".join(d.get("record", {}).get("why", []))
        fired = d.get("fired_rules", [])
        rule_lines = [f"   - Rule `{r['rule_id']}`: {rules.get(r['rule_id'], '')}" for r in fired] or ["   - No rule matched, so the policy default applied."]
        lines += [f"{n}. **The approver proposed `{d.get('tool')}` and the policy guard {verb}.** Facts it used: {why}.", *rule_lines, ""]
        n += 1
    outcomes = [_meta(m).get("decision", {}) for m in turns["approver"]]
    if outcomes:
        summary = "; ".join(f"`{d.get('tool')}`: {PLAIN.get(d.get('intervention'))} ({d.get('intervention')})" for d in outcomes)
        lines += [f"**Bottom line for {invoice_id}:** {summary}. Every step above is a stored trace in the shared context."]
    return "\n".join(lines)
