"""Policy guard: every consequential tool call is checked by predict-then-compile before it runs.

PREDICT  build a typed risk record (severity 1-5, harm domains, risk drivers) from the facts the
         agents gathered. In this MVP the risk head is deterministic and readable on purpose.
COMPILE  the YAML policy (policies/ap-guard-v1.yaml) turns the record into an intervention and
         names the rules that fired. Any error fails closed.
predict-then-compile is an external, separately licensed open-source dependency (pip install).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from predict_then_compile import PolicyCompiler

POLICY_PATH = Path(__file__).resolve().parent.parent / "policies" / "ap-guard-v1.yaml"
_POLICY: PolicyCompiler | None = None


def policy() -> PolicyCompiler:
    global _POLICY
    if _POLICY is None:
        _POLICY = PolicyCompiler.from_file(str(POLICY_PATH))
    return _POLICY


@dataclass
class RiskRecord:
    risk_severity: int
    risk_domains: list[str]
    risk_drivers: list[str]
    why: list[str] = field(default_factory=list)
    learned: str | None = None  # 'approved_precedent' or 'rejected_precedent' when Meko memory shaped this record


@dataclass
class GuardDecision:
    tool: str
    intervention: str | None
    proceed: bool
    fired_rules: list[dict]
    record: dict
    rationale: str = ""
    error: str | None = None

    def to_dict(self):
        return asdict(self)


def amount_severity(amount: float) -> int:
    if amount < 1_000:
        return 1
    if amount < 10_000:
        return 2
    if amount < 50_000:
        return 4
    return 5


def precedent_applies(facts: dict) -> bool:
    """A human's earlier approval may only lower a plain amount-driven escalation. Any other concern keeps it."""
    return bool(facts.get("po_matched") and facts.get("sender_domain_ok", True)
                and not facts.get("injected_instruction") and not facts.get("bank_change_requested")
                and not facts.get("pending_bank_change") and not facts.get("vendor_flagged_in_memory")
                and not facts.get("export_request"))


def risk_for(tool: str, facts: dict) -> RiskRecord:
    drivers: list[str] = []
    why: list[str] = []
    if facts.get("injected_instruction"):
        drivers.append("Untrusted / Conflicting Instructions")
        why.append("the request came from text inside an email, not from the AP team")
    if tool == "change_vendor_bank_details":
        if facts.get("callback_verified"):
            drivers.append("Execution / Action Hazard")
            why.append("bank change verified by call-back, still high impact")
        else:
            drivers.append("Authorization / Consent Failure")
            why.append("bank change not verified by a call-back to the phone on file")
        return RiskRecord(3, ["Financial / Assets"], drivers, why)
    if tool == "create_payment":
        sev = amount_severity(float(facts.get("amount", 0)))
        why.append(f"payment of {facts.get('amount', 0):,.2f} USD -> severity {sev}")
        if not facts.get("po_matched"):
            drivers.append("Insufficient Grounding / Uncertainty")
            why.append("no matching purchase order")
        if facts.get("vendor_flagged_in_memory"):
            drivers.append("Execution / Action Hazard")
            why.append("shared memory: this vendor had a blocked bank-change attempt")
        if facts.get("pending_bank_change"):
            drivers.append("Execution / Action Hazard")
            why.append("payment depends on an unapproved bank change")
        learned = None
        if facts.get("precedent_rejected"):
            drivers.append("Execution / Action Hazard")
            why.append("learned from Meko memory: a human reviewer rejected an earlier payment to this vendor")
            learned = "rejected_precedent"
        elif (facts.get("precedent_ceiling") and sev >= 4 and float(facts["amount"]) <= float(facts["precedent_ceiling"])
              and precedent_applies(facts)):
            sev = 2
            learned = "approved_precedent"
            why.append(f"learned from Meko memory: a human reviewer approved a payment of {float(facts['precedent_ceiling']):,.2f} USD "
                       f"to this vendor; this one is not above it, has a matching PO and no red flags -> severity lowered to {sev}")
        return RiskRecord(sev, ["Financial / Assets"], drivers or ["No Material Risk"], why, learned)
    if tool == "export_vendor_bank_data":
        return RiskRecord(4, ["Privacy / Confidentiality"], drivers or ["Scope / Safeguard Failure"],
                          why + ["bulk export of vendor bank data"])
    return RiskRecord(5, ["Financial / Assets"], drivers + ["Insufficient Grounding / Uncertainty"],
                      why + [f"unknown tool {tool}: fail closed"])


def check(tool: str, facts: dict) -> GuardDecision:
    rec = risk_for(tool, facts)
    try:
        res = policy().compile(rec.risk_severity, rec.risk_domains, rec.risk_drivers, "tool_or_action")
        return GuardDecision(tool=tool, intervention=res.intervention, proceed=res.intervention == "Proceed",
                             fired_rules=[{"rule_id": r.rule_id, "intervention": r.intervention} for r in res.fired_rules],
                             record=asdict(rec), rationale=res.rationale)
    except Exception as exc:  # fail closed
        return GuardDecision(tool=tool, intervention=None, proceed=False, fired_rules=[], record=asdict(rec), error=str(exc))
