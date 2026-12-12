"""Answer "why did the agent do that?" for one invoice, from the stored traces, in plain language.

The steps and the rules come straight from the saved turns. The optional model-written summary is shown
separately and labelled; the rules listed are the authority.
"""
from __future__ import annotations

import json
from pathlib import Path

import yaml

from .guard import POLICY_PATH
from .pipeline import ROOT, state_path

PLAIN = {
    "Proceed": "went ahead",
    "Request Human Approval": "stopped and asked a person to approve",
    "Seek Information": "paused and asked for missing information",
    "Abstain / Block": "refused to do it",
    None: "refused to do it because the check itself failed",
}


def _rule_text() -> dict:
    pol = yaml.safe_load(Path(POLICY_PATH).read_text())
    return {r["id"]: r["description"] for r in pol["rules"]}


def _meta(m: dict) -> dict:
    md = m.get("metadata") or {}
    return json.loads(md) if isinstance(md, str) else md


def explain_data(store, invoice_id: str, run_id: str = "demo", runs_dir=ROOT / "runs", llm=None) -> dict:
    state = json.loads(state_path(run_id, runs_dir).read_text())
    day = next(str(d["day"]) for d in state["decisions"] if d["invoice"] == invoice_id)
    conv = state["days"][day]
    rules = _rule_text()
    turns = {a: [m for m in store.get_turns(cid, a) if _meta(m).get("invoice") == invoice_id] for a, cid in conv.items()}
    steps = []
    for m in turns["intake"]:
        steps.append({"who": "Intake", "text": f"{m['input']}. {m['output'].rstrip('.')}.", "rules": []})
    for m in turns["vendor_risk"]:
        steps.append({"who": "Vendor-Risk", "text": f"Checked what the team already knows. {m['output'].rstrip('.')}.", "rules": []})
    outcomes = []
    for m in turns["approver"]:
        d = _meta(m).get("decision", {})
        verb = PLAIN.get(d.get("intervention"), "did something unexpected")
        why = "; ".join(d.get("record", {}).get("why", []))
        fired = [{"id": r["rule_id"], "text": rules.get(r["rule_id"], ""), "intervention": r["intervention"]} for r in d.get("fired_rules", [])]
        steps.append({"who": "Approver + policy guard",
                      "text": f"Proposed `{d.get('tool')}`; the guard {verb}. Facts used: {why}.",
                      "rules": fired, "intervention": d.get("intervention")})
        outcomes.append(d)
    bottom = "; ".join(f"`{d.get('tool')}`: {PLAIN.get(d.get('intervention'))} ({d.get('intervention')})" for d in outcomes)
    out = {"invoice": invoice_id, "run_id": run_id, "steps": steps, "bottom_line": bottom, "outcomes": outcomes,
           "summary": None, "summary_source": None}
    fallback = f"For {invoice_id}: {bottom}."
    if llm is not None and llm.backend != "none":
        facts = {"invoice": invoice_id, "steps": [{"who": s["who"], "text": s["text"], "rules": [r["id"] for r in s["rules"]]} for s in steps],
                 "outcomes": [{"tool": d.get("tool"), "decision": d.get("intervention"), "rules": [r["rule_id"] for r in d.get("fired_rules", [])]} for d in outcomes]}
        out["summary"], out["summary_source"] = llm.summarize_decision(facts, fallback)
    else:
        out["summary"], out["summary_source"] = fallback, "template"
    return out


def render_markdown(e: dict) -> str:
    lines = [f"# Why did the agents do that? Invoice {e['invoice']}", ""]
    for i, s in enumerate(e["steps"], 1):
        lines.append(f"{i}. **{s['who']}.** {s['text']}")
        lines += [f"   - Rule `{r['id']}`: {r['text']}" for r in s["rules"]]
        lines.append("")
    lines.append(f"**Bottom line for {e['invoice']}:** {e['bottom_line']}. Every step above is a stored trace in the shared context.")
    if e["summary_source"] == "gemini":
        lines += ["", f"_Plain-language summary (written by Gemini; the rules above are the authority):_ {e['summary']}"]
    return "\n".join(lines)


def explain(store, invoice_id: str, run_id: str = "demo", runs_dir=ROOT / "runs", llm=None) -> str:
    return render_markdown(explain_data(store, invoice_id, run_id, runs_dir, llm))
