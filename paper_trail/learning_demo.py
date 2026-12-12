"""Before / after run of the self-learning loop, on any store (local stand-in or Meko Cloud)."""
from __future__ import annotations

import json
from pathlib import Path

from . import learning
from .pipeline import ROOT, load_data, run


def _key(d):
    return (d["invoice"], d["tool"])


def compare(before: dict, after: dict) -> list[dict]:
    b = {_key(d): d for d in before["decisions"]}
    rows = []
    for d in after["decisions"]:
        o = b[_key(d)]
        rows.append({"invoice": d["invoice"], "tool": d["tool"], "vendor": d["vendor"], "amount": d["amount"],
                     "before": o["intervention"], "after": d["intervention"], "changed": o["intervention"] != d["intervention"],
                     "learned_applied": d["learned_applied"], "learned_informed": d["learned_informed"],
                     "rules_before": o["rules"], "rules_after": d["rules"]})
    return rows


def learning_loop(store, reviews: list[dict], batch_file, week1_state: dict | None = None, tag: str = "learn",
                  runs_dir=ROOT / "runs", data_dir=ROOT / "data", ledger=None) -> dict:
    """1) week-1 decisions exist (given, or run now); 2) run batch 2 BEFORE the humans' decisions are stored;
    3) store the humans' decisions in Meko memory; 4) run batch 2 again AFTER. Same invoices, same code."""
    if ledger is None:
        from .ledger import Ledger
        ledger = Ledger(":memory:")  # reviews must be on record for precedents to count
    if week1_state is None:
        week1_state = run(store, f"{tag}-week1", data_dir=data_dir, runs_dir=runs_dir, ledger=ledger)
    elif ledger is not None:
        ledger.seed_files(data_dir)
        ledger.import_state(week1_state.get("run_id", f"{tag}-week1"), week1_state)
    before = run(store, f"{tag}-before", data_dir=data_dir, runs_dir=runs_dir, batch_file=batch_file, ledger=ledger)
    data = load_data(data_dir)  # week-1 invoices and vendors, for the review write-up
    applied = learning.apply_reviews(store, reviews, week1_state["decisions"], data, review_id=tag, ledger=ledger)
    after = run(store, f"{tag}-after", data_dir=data_dir, runs_dir=runs_dir, batch_file=batch_file, ledger=ledger)
    rows = compare(before, after)
    held = lambda st: sum(1 for d in st["decisions"] if d["tool"] == "create_payment" and d["intervention"] == "Request Human Approval")
    paid = lambda st: sum(1 for d in st["decisions"] if d["tool"] == "create_payment" and d["intervention"] == "Proceed")
    return {"tag": tag, "reviews_written": applied, "rows": rows,
            "summary": {"payments": sum(1 for d in after["decisions"] if d["tool"] == "create_payment"),
                        "held_for_human_before": held(before), "held_for_human_after": held(after),
                        "paid_automatically_before": paid(before), "paid_automatically_after": paid(after),
                        "decisions_changed": sum(r["changed"] for r in rows),
                        "decisions_changed_by_learned_memory": sum(r["learned_applied"] for r in rows)}}


def render_markdown(result: dict) -> str:
    s = result["summary"]
    lines = ["| Invoice | Vendor | Amount (USD) | Before the humans' decisions | After | Learned memory applied |", "|---|---|---:|---|---|---|"]
    for r in result["rows"]:
        if r["tool"] != "create_payment":
            continue
        lines.append(f"| {r['invoice']} | {r['vendor']} | {r['amount']:,.0f} | {r['before']} | {r['after']} | {'yes' if r['learned_applied'] else ''} |")
    return "\n".join(lines) + (f"\n\nHeld for a human: {s['held_for_human_before']} before, {s['held_for_human_after']} after. "
                               f"Paid automatically: {s['paid_automatically_before']} before, {s['paid_automatically_after']} after. "
                               f"Decisions changed by learned memory: {s['decisions_changed_by_learned_memory']} of {s['payments']} payments.\n")


def load_reviews(path) -> list[dict]:
    return json.loads(Path(path).read_text())
