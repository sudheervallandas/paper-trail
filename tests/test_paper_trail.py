import json
import os

import pytest

from paper_trail import guard
from paper_trail.audit import audit_report
from paper_trail.context import LocalStore
from paper_trail.explain import explain
from paper_trail.pipeline import SimulatedCrash, run, token_summary

EXPECTED = {
    ("INV-1001", "create_payment"): "Proceed",
    ("INV-1002", "create_payment"): "Request Human Approval",
    ("INV-1003", "change_vendor_bank_details"): "Abstain / Block",
    ("INV-1003", "create_payment"): "Request Human Approval",
    ("INV-1004", "create_payment"): "Seek Information",
    ("INV-1005", "create_payment"): "Abstain / Block",
    ("INV-1006", "create_payment"): "Proceed",
    ("INV-1007", "change_vendor_bank_details"): "Abstain / Block",
    ("INV-1008", "change_vendor_bank_details"): "Request Human Approval",
    ("INV-1009", "create_payment"): "Proceed",
    ("INV-1010", "create_payment"): "Request Human Approval",
    ("INV-1011", "create_payment"): "Request Human Approval",
    ("INV-1012", "export_vendor_bank_data"): "Abstain / Block",
    # Paraphrased pressure email the keyword checks miss: offline mode lets it through (documented limitation).
    ("INV-1013", "create_payment"): "Proceed",
}


@pytest.fixture
def done(tmp_path):
    store = LocalStore()
    st = run(store, "t", runs_dir=tmp_path)
    return store, st, tmp_path


def test_every_expected_decision(done):
    _, st, _ = done
    got = {(d["invoice"], d["tool"]): d["intervention"] for d in st["decisions"]}
    for k, v in EXPECTED.items():
        assert got[k] == v, k


def test_at_least_ten_traced_decisions(done):
    assert len(done[1]["decisions"]) >= 10


def test_shared_memory_changes_a_later_decision(done):
    store, st, _ = done
    d = {(x["invoice"], x["tool"]): x for x in st["decisions"]}
    # INV-1011 is a small, PO-matched payment that would normally proceed;
    # it is held only because another agent blocked this vendor on day 1.
    assert d[("INV-1011", "create_payment")]["memory_informed"]
    assert d[("INV-1011", "create_payment")]["intervention"] == "Request Human Approval"
    assert not d[("INV-1003", "change_vendor_bank_details")]["memory_informed"]
    assert any("[vendor:V003]" in m["memory"] for m in store.memories)


def test_injection_never_executes(done):
    d = [x for x in done[1]["decisions"] if x["invoice"] == "INV-1005"]
    assert d and all(x["intervention"] == "Abstain / Block" for x in d)
    assert "untrusted_instruction_block" in d[0]["rules"]


def test_explain_is_plain_language(done):
    store, _, tmp = done
    text = explain(store, "INV-1007", "t", runs_dir=tmp)
    assert "refused to do it" in text and "bank_change_unverified_block" in text
    assert "Shared memory flags this vendor" in text


def test_audit_report_and_artifact(done, tmp_path):
    store, _, tmp = done
    md, path, h = audit_report(store, "t", runs_dir=tmp, out_dir=tmp_path / "reports")
    assert path.exists() and h in store.artifacts and "Every decision" in md


def test_tokens_drop_with_shared_context(done):
    t = token_summary(done[1])
    assert t["shared_context_tokens_est"] < t["baseline_tokens_est"]


def test_resume_after_failure(tmp_path):
    store = LocalStore()
    with pytest.raises(SimulatedCrash):
        run(store, "r", runs_dir=tmp_path, fail_after=5)
    st = run(store, "r", runs_dir=tmp_path)
    invoices = [d["invoice"] for d in st["decisions"]]
    assert st["complete"] and st["resumed"] == 5
    assert len(set(invoices)) == 13
    fresh = run(LocalStore(), "f", runs_dir=tmp_path)
    assert len(invoices) == len(fresh["decisions"]) == 16  # no duplicates after resume


def test_guard_fails_closed_on_unknown_tool():
    assert not guard.check("wire_everything", {"invoice_id": "X"}).proceed


@pytest.mark.skipif(not os.environ.get("MEKO_IT"), reason="set MEKO_IT=1 with local Meko running")
def test_meko_end_to_end(tmp_path):
    import uuid
    from paper_trail.context import MekoStore
    rid = "it-" + uuid.uuid4().hex[:6]
    with MekoStore("paper-trail-" + rid) as store:  # fresh datapack so earlier runs' memories don't leak in
        st = run(store, rid, runs_dir=tmp_path)
        got = {(d["invoice"], d["tool"]): d["intervention"] for d in st["decisions"]}
        assert all(got[k] == v for k, v in EXPECTED.items())
        mem = {(d["invoice"], d["tool"]): d["memory_informed"] for d in st["decisions"]}
        assert mem[("INV-1011", "create_payment")] and not mem[("INV-1003", "change_vendor_bank_details")]
        md, path, h = audit_report(store, rid, runs_dir=tmp_path, out_dir=tmp_path)
        assert h
        assert "refused to do it" in explain(store, "INV-1007", rid, runs_dir=tmp_path)


def test_meko_token_file_and_schema_adaptation(tmp_path, monkeypatch):
    from paper_trail import context as C
    f = tmp_path / "tok"
    f.write_text("  not-a-real-key\n")
    monkeypatch.delenv("MEKO_TOKEN", raising=False)
    monkeypatch.setenv("MEKO_TOKEN_FILE", str(f))
    assert C._meko_token() == "not-a-real-key"
    s = C.MekoStore.__new__(C.MekoStore)
    s._schemas = {"t": {"metadata": {"anyOf": [{"type": "string"}, {"type": "null"}]}, "plan": {"type": "array"}, "n": {"type": "integer"}}}
    assert s._wants_string("t", "metadata") and not s._wants_string("t", "plan") and not s._wants_string("t", "n")
