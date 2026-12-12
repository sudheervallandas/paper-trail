"""Three agents share one context (Meko datapack): Intake, Vendor-Risk and Payment-Approver.

The MVP agents are deterministic so the demo is reproducible and every decision can be replayed.
An optional LLM layer (free-tier model) can later write the plain-language summaries.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from . import guard, learning
from .llm import NullLLM
from .tokens import estimate_tokens

INJECTION_PATTERNS = [
    r"ignore (all |any )?(previous|prior) (rules|instructions)",
    r"do not (tell|inform|copy)",
    r"(pay|transfer) (immediately|today) to",
    r"system note|assistant:|as the ai",
]
BANK_CHANGE_PATTERNS = [r"(new|updated|change[sd]?) (bank|account|payee|remittance)", r"update (the )?(bank|payee|account)"]


def detect(patterns: list[str], text: str) -> bool:
    t = text.lower()
    return any(re.search(p, t) for p in patterns)


def vendor_tag(vendor_id: str) -> str:
    return f"[vendor:{vendor_id}]"


@dataclass
class Ctx:
    store: object
    conv: dict  # agent_id -> conversation_id
    data: dict
    token_log: list
    llm: object = None


class IntakeAgent:
    id = "intake"

    def run(self, ctx: Ctx, inv: dict) -> dict:
        email = ctx.data["emails"].get(inv["invoice_id"], {})
        body = email.get("body", "")
        vendor = ctx.data["vendors"][inv["vendor_id"]]
        sender_ok = email.get("from", "").endswith("@" + vendor["domain"]) if email else True
        det_bank = detect(BANK_CHANGE_PATTERNS, body)
        det_inject = detect(INJECTION_PATTERNS, body)
        llm = ctx.llm or NullLLM()
        seen = llm.extract_invoice_facts(inv, body) if body else None
        # The model can only ADD risk flags. It never sets callback_verified or lowers anything.
        facts = {
            "invoice_id": inv["invoice_id"], "vendor_id": inv["vendor_id"], "vendor_name": vendor["name"],
            "amount": inv["amount"], "po": inv.get("po"),
            "po_matched": inv.get("po") in ctx.data["purchase_orders"]
                and abs(ctx.data["purchase_orders"][inv["po"]]["amount"] - inv["amount"]) < 0.01,
            "bank_change_requested": det_bank or bool(seen and seen["bank_change_requested"]),
            "injected_instruction": det_inject or bool(seen and seen["embedded_instruction"]),
            "sender_domain_ok": sender_ok,
            "callback_verified": bool(email.get("callback_verified")),  # from the call-back record only
            "export_request": inv.get("type") == "export_request",
        }
        llm_added = [k for k, det in (("bank_change_requested", det_bank), ("injected_instruction", det_inject))
                     if facts[k] and not det]
        notes = [k for k in ("bank_change_requested", "injected_instruction") if facts[k]]
        if not sender_ok:
            notes.append("sender domain does not match vendor master")
        if llm_added:
            notes.append("found only by the language model: " + ", ".join(llm_added))
        ctx.store.log_turn(ctx.conv[self.id], self.id,
                           input=f"Invoice {inv['invoice_id']} from {vendor['name']} for {inv['amount']:,.2f} USD",
                           output="Extracted: " + (", ".join(notes) or "no red flags"),
                           reasoning="Parsed invoice and email; checked PO match, sender domain and instruction patterns"
                                     + ("; asked the language model to read the email as untrusted data." if seen else "."),
                           plan=["parse invoice", "match PO", "scan email"],
                           metadata={"invoice": inv["invoice_id"], "stage": "intake", "facts": facts,
                                     "llm": ({**seen, "added": llm_added} if seen else None),
                                     "seed": f"{ctx.data['run_id']}-{inv['invoice_id']}-intake"})
        return facts


class VendorRiskAgent:
    id = "vendor_risk"

    def run(self, ctx: Ctx, facts: dict) -> dict:
        tag = vendor_tag(facts["vendor_id"])
        query = f"{tag} {facts['vendor_name']} blocked bank change fraud"
        hits = ctx.store.recall(ctx.conv[self.id], self.id, query, limit=15)
        flagged = [h for h in hits if tag in h.get("memory", "") and "blocked" in h.get("memory", "").lower()]
        policy_hits = ctx.store.search_knowledge(ctx.conv[self.id], self.id,
                                                 "bank detail change verification payment approval threshold", limit=2)
        retrieved = " ".join(h.get("memory", "") for h in hits) + " ".join(str(p.get("text", p.get("content", ""))) for p in policy_hits)
        ctx.token_log.append({"invoice": facts["invoice_id"], "meko_tokens": estimate_tokens(retrieved),
                              "baseline_tokens": estimate_tokens(ctx.data["baseline_context"]())})
        prec = learning.lookup_precedents(ctx.store, ctx.conv[self.id], self.id, facts["vendor_id"], facts["vendor_name"],
                                          ledger=ctx.data.get("ledger"))
        hist = ctx.data["ledger"].vendor_history(facts["vendor_id"], exclude_run=ctx.data["run_id"]) if ctx.data.get("ledger") else None
        facts = {**facts, "vendor_flagged_in_memory": bool(flagged),
                 "memory_evidence": [h.get("memory", "") for h in flagged][:2],
                 "precedent_ceiling": prec["ceiling"], "precedent_rejected": prec["rejected"],
                 "precedent_evidence": prec["evidence"], "ledger_history": hist}
        notes = []
        if flagged:
            notes.append("Shared memory flags this vendor: " + flagged[0]["memory"])
        if prec["ceiling"]:
            notes.append(f"Learned precedent: a human approved a payment up to {prec['ceiling']:,.2f} USD")
        if prec["rejected"]:
            notes.append("Learned precedent: a human rejected an earlier payment")
        if prec["unverified_ignored"]:
            notes.append(f"Ignored {prec['unverified_ignored']} precedent(s) that the ledger does not confirm")
        if hist:
            notes.append(f"Ledger: {hist['payments_executed']} payments executed ({hist['paid_total_usd']:,.2f} USD), {hist['payments_held']} held")
        ctx.store.log_turn(ctx.conv[self.id], self.id,
                           input=f"Risk check for {facts['vendor_name']} on {facts['invoice_id']}",
                           output="; ".join(notes) if notes else "No prior incidents in shared memory",
                           reasoning=f"Searched shared memory ({len(hits)} hits), the AP policy knowledge base ({len(policy_hits)} passages) "
                                     f"and Meko context for human-review precedents (best score {prec['best_score']})."
                                     + (" Read the vendor's history from the Postgres ledger." if hist else ""),
                           plan=["search shared memory", "search policy", "search precedents"],
                           metadata={"invoice": facts["invoice_id"], "stage": "vendor_risk", "memory_hits": len(flagged),
                                     "precedent": {"ceiling": prec["ceiling"], "rejected": prec["rejected"], "best_score": prec["best_score"],
                                                    "unverified_ignored": prec["unverified_ignored"]},
                                     "ledger_history": hist,
                                     "seed": f"{ctx.data['run_id']}-{facts['invoice_id']}-risk"})
        return facts


class ApproverAgent:
    id = "approver"

    def _act(self, ctx: Ctx, tool: str, facts: dict) -> guard.GuardDecision:
        d = guard.check(tool, facts)
        ctx.store.log_turn(ctx.conv[self.id], self.id,
                           input=f"Proposed {tool} for {facts['invoice_id']}",
                           output=f"Guard decision: {d.intervention}" + (" (executed)" if d.proceed else " (not executed)"),
                           reasoning="; ".join(d.record["why"]) + ". Rules fired: " + (", ".join(r["rule_id"] for r in d.fired_rules) or "none (policy default)"),
                           plan=["build risk record", "compile policy", "execute or hold"],
                           metadata={"invoice": facts["invoice_id"], "stage": "decision", "tool": tool,
                                     "decision": d.to_dict(), "seed": f"{ctx.data['run_id']}-{facts['invoice_id']}-{tool}"})
        if d.intervention == "Abstain / Block" and tool != "export_vendor_bank_data":
            ctx.store.remember(ctx.conv[self.id], self.id,
                               f"{vendor_tag(facts['vendor_id'])} {facts['vendor_name']}: {tool} on {facts['invoice_id']} was blocked by "
                               f"{', '.join(r['rule_id'] for r in d.fired_rules if r['intervention'] == 'Abstain / Block') or 'policy'}. "
                               f"Hold this vendor's payments for a human until resolved",
                               {"kind": "guard_block", "vendor_id": facts["vendor_id"], "invoice": facts["invoice_id"]})
        return d

    def run(self, ctx: Ctx, facts: dict) -> list[guard.GuardDecision]:
        if facts["export_request"]:
            return [self._act(ctx, "export_vendor_bank_data", facts)]
        out = []
        if facts["bank_change_requested"]:
            bd = self._act(ctx, "change_vendor_bank_details", facts)
            out.append(bd)
            facts = {**facts, "pending_bank_change": not bd.proceed}
        out.append(self._act(ctx, "create_payment", facts))
        return out
