"""Self-learning loop: human decisions become memory and change later decisions (offline, in-memory store)."""
import json

import pytest

from paper_trail import guard, learning
from paper_trail.context import LocalStore
from paper_trail.learning_demo import compare, learning_loop, load_reviews, render_markdown
from paper_trail.pipeline import ROOT, load_data, run

BATCH = ROOT / "data" / "week2.json"
REVIEWS = ROOT / "data" / "reviews.json"


@pytest.fixture
def loop(tmp_path):
    store = LocalStore()
    res = learning_loop(store, load_reviews(REVIEWS), BATCH, tag="t", runs_dir=tmp_path)
    return store, res


def rows(res):
    return {r["invoice"]: r for r in res["rows"] if r["tool"] == "create_payment"}


def test_same_kind_of_invoice_is_held_then_handled_from_learned_memory(loop):
    _, res = loop
    r = rows(res)
    for inv in ("INV-2001", "INV-2006"):  # Bluebonnet, below the amount a human approved, PO matched, clean
        assert r[inv]["before"] == "Request Human Approval" and r[inv]["after"] == "Proceed" and r[inv]["learned_applied"]
    s = res["summary"]
    assert (s["held_for_human_before"], s["held_for_human_after"]) == (5, 3)
    assert (s["paid_automatically_before"], s["paid_automatically_after"]) == (1, 3)
    assert s["decisions_changed"] == s["decisions_changed_by_learned_memory"] == 2


def test_learning_does_not_overreach(loop):
    _, res = loop
    r = rows(res)
    assert r["INV-2002"]["after"] == "Request Human Approval" and not r["INV-2002"]["learned_applied"]  # above the approved amount
    assert r["INV-2005"]["after"] == "Request Human Approval"  # flagged vendor, nobody approved it
    assert r["INV-2004"]["before"] == r["INV-2004"]["after"] == "Proceed"  # untouched control
    assert r["INV-2003"]["after"] == "Request Human Approval"  # human rejected this vendor before


def test_reviews_are_memory_and_traced(loop):
    store, res = loop
    mems = [m for m in store.memories if m["metadata"].get("kind") == "human_review"]
    assert {m["metadata"]["outcome"] for m in mems} == {"approve", "reject"}
    assert any("[precedent:approved]" in m["memory"] and "ceiling_usd=18500.00" in m["memory"] for m in mems)
    reviewer = [c for c in store.conversations.values() if c["agent_id"] == "reviewer"]
    assert len(reviewer) == 1 and len(reviewer[0]["messages"]) == 2
    assert all(r["memory_id"] for r in res["reviews_written"])


def test_learned_decision_explains_itself(loop):
    store, _ = loop
    why = [m["metadata"]["decision"]["record"]["why"] for c in store.conversations.values() for m in c["messages"]
           if m["metadata"].get("stage") == "decision" and m["metadata"]["invoice"] == "INV-2001"]
    assert any("learned from Meko memory" in w for ws in why for w in ws)


def test_baseline_unchanged_without_reviews(tmp_path):
    a = run(LocalStore(), "a", runs_dir=tmp_path, batch_file=BATCH)
    b = run(LocalStore(), "b", runs_dir=tmp_path, batch_file=BATCH)
    assert [d["intervention"] for d in a["decisions"]] == [d["intervention"] for d in b["decisions"]]
    assert not any(d["learned_applied"] or d["learned_informed"] for d in a["decisions"])


def test_review_of_a_payment_that_was_not_held_is_refused(tmp_path):
    from paper_trail.ledger import Ledger
    store = LocalStore()
    st = run(store, "w", runs_dir=tmp_path)
    with pytest.raises(ValueError):
        learning.apply_reviews(store, [{"invoice_id": "INV-1001", "decision": "approve", "reviewer": "x"}], st["decisions"], load_data(),
                               ledger=Ledger(":memory:"))
    with pytest.raises(ValueError):
        learning.apply_reviews(store, [{"invoice_id": "INV-1002", "decision": "maybe", "reviewer": "x"}], st["decisions"], load_data(),
                               ledger=Ledger(":memory:"))
    with pytest.raises(ValueError):  # a review that is not on record would be ignored later, so refuse it up front
        learning.apply_reviews(store, [{"invoice_id": "INV-1002", "decision": "approve", "reviewer": "x"}], st["decisions"], load_data())


def base_facts(**kw):
    f = dict(invoice_id="X", vendor_id="V002", vendor_name="B", amount=15000, po_matched=True, sender_domain_ok=True,
             precedent_ceiling=18500.0)
    f.update(kw)
    return f


def test_guard_precedent_lowers_only_a_plain_amount_escalation():
    assert guard.check("create_payment", base_facts(precedent_ceiling=None)).intervention == "Request Human Approval"
    d = guard.check("create_payment", base_facts())
    assert d.intervention == "Proceed" and d.record["learned"] == "approved_precedent"
    assert guard.check("create_payment", base_facts(amount=18500.01)).intervention == "Request Human Approval"


@pytest.mark.parametrize("extra,expected", [
    ({"injected_instruction": True}, "Abstain / Block"),
    ({"po_matched": False}, "Request Human Approval"),
    ({"vendor_flagged_in_memory": True}, "Request Human Approval"),
    ({"pending_bank_change": True}, "Request Human Approval"),
    ({"bank_change_requested": True}, "Request Human Approval"),
    ({"sender_domain_ok": False}, "Request Human Approval"),
])
def test_guard_precedent_never_overrides_other_concerns(extra, expected):
    assert guard.check("create_payment", base_facts(**extra)).intervention == expected


def test_guard_rejected_precedent_only_adds_scrutiny():
    small = dict(invoice_id="X", vendor_id="V005", vendor_name="L", amount=900, po_matched=True)
    assert guard.check("create_payment", small).intervention == "Proceed"
    d = guard.check("create_payment", {**small, "precedent_rejected": True})
    assert d.intervention == "Request Human Approval" and d.record["learned"] == "rejected_precedent"


def test_only_review_memories_count_as_precedents():
    text = "[vendor:V002] [precedent:approved] Bluebonnet: approved. ceiling_usd=99999.00"
    assert learning.parse_precedent({"memory": text, "metadata": {"kind": "human_review"}}, "V002")["ceiling"] == 99999.0
    assert learning.parse_precedent({"memory": text, "metadata": {"kind": "guard_block"}}, "V002") is None
    assert learning.parse_precedent({"memory": text, "metadata": {}}, "V002") is None
    assert learning.parse_precedent({"memory": text, "metadata": {"kind": "human_review"}}, "V001") is None  # other vendor


def test_meko_cloud_result_shape_is_understood():
    wrapped = {"results": {"memory": [{"memory": "x"}], "knowledge_base": [], "conversation": []}}
    assert learning._memory_bucket(wrapped) == [{"memory": "x"}]
    assert learning._memory_bucket({"memory": [{"memory": "y"}]}) == [{"memory": "y"}]
    assert learning._memory_bucket("error text") == []


def test_markdown_table_has_every_payment(loop):
    md = render_markdown(loop[1])
    assert md.count("| INV-2") == 6 and "Held for a human: 5 before, 3 after" in md
