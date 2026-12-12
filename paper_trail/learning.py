"""Self-learning loop: human decisions on held payments become Meko memory, and later invoices use them.

The loop, in four steps:
  1. A payment is held for a human ("Request Human Approval").
  2. A human approves or rejects it (data/reviews.json stands in for the review screen).
  3. The outcome is written to Meko memory as a structured precedent (memory_add) and traced as a turn.
  4. Later, the Vendor-Risk agent searches Meko with context_search. If it finds a precedent for the same
     vendor, the Payment-Approver passes it to the policy guard, which may lower the severity of a payment.

Meko's own self-learning tools (selflearning_status / shortfalls / verify) measure steps 1 and 4: searches that
found nothing are listed as shortfalls, a memory is added as the fix, and a replay shows the match improved.

Trust: a precedent found in Meko counts only if the ledger confirms the review (verify_precedent).

Safety limits (enforced in guard.risk_for, not here): a precedent only lowers the severity of a plain
amount-driven escalation. It never overrides a refusal, an injected instruction, a bank-change request, an
unmatched PO, a vendor flagged in shared memory, or a payment above the approved amount. A rejection only ever
adds scrutiny.
"""
from __future__ import annotations

import re
from typing import Any

PRECEDENT_RE = re.compile(r"\[precedent:(approved|rejected)\]")
CEILING_RE = re.compile(r"ceiling_usd=([0-9]+(?:\.[0-9]+)?)")


def precedent_query(vendor_id: str, vendor_name: str) -> str:
    return (f"[vendor:{vendor_id}] precedent: a human approver approved or rejected a held create_payment for "
            f"{vendor_name}; payments up to a ceiling with a matching PO")


def precedent_text(review: dict, invoice: dict, vendor: dict) -> str:
    amt = float(invoice["amount"])
    outcome = "approved" if review["decision"] == "approve" else "rejected"
    head = f"[vendor:{vendor['vendor_id']}] [precedent:{outcome}]"
    if review["decision"] == "approve":
        body = (f"{vendor['name']}: a human approver approved create_payment on {invoice['invoice_id']} for {amt:,.2f} USD "
                f"(matching PO, no red flags). Similar payments to this vendor up to ceiling_usd={amt:.2f} with a matching PO "
                f"and no other red flags can proceed without sign-off.")
    else:
        body = (f"{vendor['name']}: a human approver rejected create_payment on {invoice['invoice_id']} for {amt:,.2f} USD. "
                f"Keep sending this vendor's payments to a human.")
    return f"{head} {body} Reviewer: {review['reviewer']}. Note: {review.get('note', '')}".strip()


def parse_precedent(memory: dict, vendor_id: str) -> dict | None:
    """Read one memory row; return the precedent it holds or None. Only memories written by apply_reviews count."""
    text = memory.get("memory", "")
    meta = memory.get("metadata") or {}
    if f"[vendor:{vendor_id}]" not in text or meta.get("kind") != "human_review":
        return None
    m = PRECEDENT_RE.search(text)
    if not m:
        return None
    c = CEILING_RE.search(text)
    return {"outcome": m.group(1), "ceiling": float(c.group(1)) if c else None, "text": text,
            "score": memory.get("score")}


def _memory_bucket(res: Any) -> list[dict]:
    """Meko Cloud wraps the three buckets in {"results": {...}}; the local stand-in returns them directly."""
    if isinstance(res, dict):
        res = res.get("results", res)
        mem = res.get("memory", []) if isinstance(res, dict) else []
        return mem if isinstance(mem, list) else []
    return []


INVOICE_RE = re.compile(r"create_payment on (INV-[0-9A-Za-z-]+)")


def verify_precedent(p: dict, vendor_id: str, ledger) -> dict | None:
    """Meko finds the precedent; the ledger (system of record) confirms it.

    Anyone who can write to the datapack could add a memory that looks like a human approval. So a precedent counts
    only if the ledger holds a review with the same invoice, vendor and outcome, and the approved amount is taken from
    the ledger, not from the memory text. Without a ledger, no precedent counts (fail closed).
    """
    if ledger is None:
        return None
    m = INVOICE_RE.search(p["text"])
    row = ledger.review_for(m.group(1)) if m else None
    want = "approve" if p["outcome"] == "approved" else "reject"
    if not row or row["vendor_id"] != vendor_id or row["decision"] != want:
        return None
    return {**p, "ceiling": float(row["amount"]) if want == "approve" else None, "invoice": m.group(1)}


def lookup_precedents(store, conv: str, agent_id: str, vendor_id: str, vendor_name: str, ledger=None) -> dict:
    """One context_search per vendor (the call Meko's self-learning log counts), then ledger verification."""
    res = store.search_context(conv, agent_id, precedent_query(vendor_id, vendor_name), limit=10)
    raw = [p for p in (parse_precedent(m, vendor_id) for m in _memory_bucket(res)) if p]
    found = [v for v in (verify_precedent(p, vendor_id, ledger) for p in raw) if v]
    approved = [p["ceiling"] for p in found if p["outcome"] == "approved" and p["ceiling"]]
    best = max([p["score"] for p in found if isinstance(p.get("score"), (int, float))], default=None)
    return {"ceiling": max(approved) if approved else None,
            "rejected": any(p["outcome"] == "rejected" for p in found),
            "evidence": [p["text"] for p in found][:2], "best_score": best, "searched": True,
            "unverified_ignored": len(raw) - len(found)}


def review_queue(decisions: list[dict]) -> list[dict]:
    """Payments that were held for a human."""
    return [d for d in decisions if d["tool"] == "create_payment" and d["intervention"] == "Request Human Approval"]


def apply_reviews(store, reviews: list[dict], decisions: list[dict], data: dict, review_id: str = "review", ledger=None) -> list[dict]:
    """Write each human decision to Meko memory (the learning step), trace it, and record it in the ledger."""
    if ledger is None:
        raise ValueError("reviews must be recorded in the ledger (pass --ledger); unrecorded precedents are ignored")
    queue = {d["invoice"]: d for d in review_queue(decisions)}
    conv = store.start_conversation("reviewer", f"{review_id}-human-review", "Human review of held payments")
    invs = {i["invoice_id"]: i for i in data["invoices"]}
    out = []
    for r in reviews:
        if r["decision"] not in ("approve", "reject"):
            raise ValueError(f"unknown review decision {r['decision']!r}")
        if r["invoice_id"] not in queue:
            raise ValueError(f"{r['invoice_id']} was not held for a human, so there is nothing to review")
        inv = invs[r["invoice_id"]]
        vendor = data["vendors"][inv["vendor_id"]]
        text = precedent_text(r, inv, vendor)
        ledger.record_review({"invoice_id": inv["invoice_id"], "tool": "create_payment", "decision": r["decision"],
                              "reviewer": r["reviewer"], "note": r.get("note", ""), "vendor_id": vendor["vendor_id"],
                              "amount": float(inv["amount"]), "memory_id": None})  # system of record first
        mid = store.remember(conv, "reviewer", text, {"kind": "human_review", "vendor_id": vendor["vendor_id"],
                                                      "invoice": inv["invoice_id"], "outcome": r["decision"]})
        store.log_turn(conv, "reviewer", input=f"Held payment {inv['invoice_id']} ({vendor['name']}, {inv['amount']:,.2f} USD)",
                       output=f"Human {r['decision']}d" if r["decision"] == "approve" else "Human rejected",
                       reasoning=f"{r.get('note', '')} Stored as a precedent in shared memory for later invoices from this vendor.",
                       plan=["record human decision", "write precedent to memory"],
                       metadata={"invoice": inv["invoice_id"], "stage": "human_review", "reviewer": r["reviewer"],
                                 "outcome": r["decision"], "memory_id": mid, "seed": f"{review_id}-{inv['invoice_id']}-review"})
        row = {"invoice_id": inv["invoice_id"], "tool": "create_payment", "decision": r["decision"], "reviewer": r["reviewer"],
               "note": r.get("note", ""), "vendor_id": vendor["vendor_id"], "amount": float(inv["amount"]), "memory_id": mid}
        ledger.record_review(row)  # now with the Meko memory id
        out.append(row)
    return out
