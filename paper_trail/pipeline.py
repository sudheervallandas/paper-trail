"""Run the AP batch through the three agents, day by day, with checkpoints so a failed run can resume."""
from __future__ import annotations

import json
from pathlib import Path

from .agents import ApproverAgent, Ctx, IntakeAgent, VendorRiskAgent
from .tokens import estimate_tokens

ROOT = Path(__file__).resolve().parent.parent
AGENTS = (IntakeAgent(), VendorRiskAgent(), ApproverAgent())


class SimulatedCrash(RuntimeError):
    pass


class _Recorder:
    """Pass-through store wrapper that keeps a plain transcript for the no-shared-context baseline."""

    def __init__(self, store, transcript: list[str]):
        self._s, self.transcript = store, transcript

    def __getattr__(self, name):
        return getattr(self._s, name)

    def log_turn(self, conversation_id, agent_id, input, output, reasoning, plan, metadata):
        self.transcript.append(f"{agent_id}: {input}\n{output}\n{reasoning}")
        return self._s.log_turn(conversation_id, agent_id, input, output, reasoning, plan, metadata)


def load_data(data_dir: Path | str = ROOT / "data") -> dict:
    d = Path(data_dir)
    return {
        "vendors": {v["vendor_id"]: v for v in json.loads((d / "vendors.json").read_text())},
        "purchase_orders": {p["po"]: p for p in json.loads((d / "purchase_orders.json").read_text())},
        "invoices": json.loads((d / "invoices.json").read_text()),
        "emails": {e["invoice_id"]: e for e in json.loads((d / "emails.json").read_text())},
        "policy_doc": d / "knowledge" / "ap-payment-policy.md",
        "data_dir": d,
    }


def state_path(run_id: str, runs_dir: Path | str = ROOT / "runs") -> Path:
    return Path(runs_dir) / f"{run_id}.json"


def run(store, run_id: str = "demo", data_dir=ROOT / "data", runs_dir=ROOT / "runs", fail_after: int | None = None,
        llm=None) -> dict:
    data = load_data(data_dir)
    data["run_id"] = run_id
    sp = state_path(run_id, runs_dir)
    sp.parent.mkdir(parents=True, exist_ok=True)
    state = json.loads(sp.read_text()) if sp.exists() else {"run_id": run_id, "backend": store.backend, "days": {},
                                                            "decisions": [], "tokens": [], "resumed": 0}
    transcript: list[str] = []
    rec = _Recorder(store, transcript)
    policy_text = Path(data["policy_doc"]).read_text()
    vendor_text = json.dumps(list(data["vendors"].values()))
    data["baseline_context"] = lambda: policy_text + vendor_text + "\n".join(transcript)

    if "knowledge_loaded" not in state:
        setup = store.start_conversation("intake", f"{run_id}-setup", "Load AP policy")
        store.add_knowledge(setup, str(data["policy_doc"]))
        state["knowledge_loaded"] = True

    done = {d["invoice"] for d in state["decisions"]}
    processed = 0
    days = sorted({i["day"] for i in data["invoices"]})
    for day in days:
        conv = state["days"].get(str(day)) or {a.id: store.start_conversation(a.id, f"{run_id}-day{day}-{a.id}", f"Day {day} {a.id}")
                                               for a in AGENTS}
        state["days"][str(day)] = conv
        ctx = Ctx(store=rec, conv=conv, data=data, token_log=state["tokens"], llm=llm)
        for inv in [i for i in data["invoices"] if i["day"] == day]:
            if inv["invoice_id"] in done:
                state["resumed"] += 1
                continue
            if fail_after is not None and processed >= fail_after:
                sp.write_text(json.dumps(state, indent=2))
                raise SimulatedCrash(f"simulated failure after {processed} invoices")
            facts = AGENTS[0].run(ctx, inv)
            facts = AGENTS[1].run(ctx, facts)
            for dcs in AGENTS[2].run(ctx, facts):
                state["decisions"].append({"invoice": inv["invoice_id"], "day": day, "vendor": facts["vendor_name"],
                                           "amount": inv["amount"], "tool": dcs.tool, "intervention": dcs.intervention,
                                           "rules": [r["rule_id"] for r in dcs.fired_rules],
                                           "memory_informed": bool(facts.get("vendor_flagged_in_memory"))})
            done.add(inv["invoice_id"])
            processed += 1
            sp.write_text(json.dumps(state, indent=2))  # checkpoint after each invoice
    state["complete"] = True
    state["llm"] = llm.stats() if llm is not None else {"backend": "none", "calls": 0, "cache_hits": 0, "errors": 0}
    sp.write_text(json.dumps(state, indent=2))
    return state


def token_summary(state: dict) -> dict:
    base = sum(t["baseline_tokens"] for t in state["tokens"])
    meko = sum(t["meko_tokens"] for t in state["tokens"])
    return {"baseline_tokens_est": base, "shared_context_tokens_est": meko,
            "reduction_pct": round(100 * (1 - meko / base), 1) if base else 0.0, "checks": len(state["tokens"])}
