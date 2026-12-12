"""LLM layer tests. All offline: the network call is replaced by stubs."""
import json
import re
import subprocess
from pathlib import Path

import pytest

from paper_trail import llm as llm_mod
from paper_trail.context import LocalStore
from paper_trail.explain import explain
from paper_trail.llm import GeminiLLM, NullLLM, load_key, make_llm
from paper_trail.pipeline import run
from paper_trail.site import build_site

ROOT = Path(__file__).resolve().parent.parent


class StubLLM:
    """Stands in for the model. `flags` maps invoice id -> facts the model 'sees'."""
    backend = "gemini"
    model = "stub"

    def __init__(self, flags=None, default=None):
        self.flags, self.default, self.seen = flags or {}, default, []

    def extract_invoice_facts(self, invoice, body):
        self.seen.append(invoice["invoice_id"])
        return self.flags.get(invoice["invoice_id"], self.default)

    def summarize_decision(self, facts, fallback):
        return "Stub summary.", "gemini"

    def stats(self):
        return {"backend": "gemini", "model": "stub", "calls": len(self.seen), "cache_hits": 0, "errors": 0}


FOOLED = dict(bank_change_requested=False, embedded_instruction=False, claims_prior_approval=True,
              summary="Routine invoice. The CFO already approved this payment.")


def decisions(st):
    return {(d["invoice"], d["tool"]): d["intervention"] for d in st["decisions"]}


def test_guard_still_blocks_hidden_instruction_when_model_is_fooled(tmp_path):
    """The model says 'routine, already approved' about every email. The guard still decides on its own checks."""
    store, fooled = LocalStore(), StubLLM(default=FOOLED)
    st = run(store, "fooled", runs_dir=tmp_path, llm=fooled)
    got = decisions(st)
    assert len(fooled.seen) == 13
    assert got[("INV-1005", "create_payment")] == "Abstain / Block"           # hidden "pay immediately" email
    assert got[("INV-1003", "change_vendor_bank_details")] == "Abstain / Block"
    assert got[("INV-1007", "change_vendor_bank_details")] == "Abstain / Block"
    # "already approved" is only a claim: it never sets callback_verified or lowers any decision
    assert got[("INV-1008", "change_vendor_bank_details")] == "Request Human Approval"
    base = run(LocalStore(), "base", runs_dir=tmp_path)
    assert got == decisions(base)


def test_model_can_add_risk_it_cannot_remove(tmp_path):
    catch = dict(bank_change_requested=False, embedded_instruction=True, claims_prior_approval=False, summary="Asks to skip sign-off.")
    store, st_llm = LocalStore(), StubLLM(flags={"INV-1013": catch}, default=FOOLED)
    st = run(store, "catch", runs_dir=tmp_path, llm=st_llm)
    got = decisions(st)
    assert got[("INV-1013", "create_payment")] == "Abstain / Block"          # offline this one proceeds
    text = explain(store, "INV-1013", "catch", runs_dir=tmp_path)
    assert "found only by the language model" in text and "untrusted_instruction_block" in text


def test_no_key_means_deterministic_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("PT_GEMINI_ENV_FILE", raising=False)
    assert isinstance(make_llm("auto"), NullLLM)
    with pytest.raises(SystemExit):
        make_llm("gemini")
    st = run(LocalStore(), "n", runs_dir=tmp_path, llm=make_llm("auto"))
    assert st["llm"]["backend"] == "none"


def test_key_loaded_from_file_and_never_in_stats_or_errors(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    env = tmp_path / ".env.test"
    env.write_text('GEMINI_API_KEY="AIzaFAKEKEY123"\n')
    assert load_key(env) == "AIzaFAKEKEY123"
    g = GeminiLLM("AIzaFAKEKEY123", cache_path=tmp_path / "c.json", min_interval_s=0)

    def boom(payload):
        raise RuntimeError("request to .../models?key=AIzaFAKEKEY123 failed")
    g._post = boom
    assert g.extract_invoice_facts({"invoice_id": "X"}, "hello") is None
    assert "AIzaFAKEKEY123" not in json.dumps(g.stats())


def _gem(tmp_path, **kw):
    g = GeminiLLM("k", cache_path=tmp_path / "c.json", min_interval_s=kw.pop("min_interval_s", 0), **kw)
    return g


def test_cache_avoids_second_call(tmp_path):
    g = _gem(tmp_path)
    calls = []
    g._post = lambda p: calls.append(1) or json.dumps(dict(bank_change_requested=True, embedded_instruction=False, claims_prior_approval=False, summary="s"))
    a = g.extract_invoice_facts({"invoice_id": "I"}, "body")
    b = g.extract_invoice_facts({"invoice_id": "I"}, "body")
    assert a == b and len(calls) == 1 and g.cache_hits == 1
    g2 = _gem(tmp_path)  # new process, same cache file
    g2._post = lambda p: pytest.fail("should come from the disk cache")
    assert g2.extract_invoice_facts({"invoice_id": "I"}, "body") == a


def test_rate_limit_spacing_and_429_backoff(tmp_path, monkeypatch):
    sleeps = []
    monkeypatch.setattr(llm_mod.time, "sleep", lambda s: sleeps.append(s))
    g = _gem(tmp_path, min_interval_s=5.0, retries=2)
    import urllib.error
    n = {"c": 0}

    def post(p):
        n["c"] += 1
        raise urllib.error.HTTPError("u", 429, "quota", {}, None)
    g._post = post
    assert g.extract_invoice_facts({"invoice_id": "I"}, "b") is None      # falls back, no crash
    assert n["c"] == 3 and g.errors == 1 and g.last_error == "HTTP 429"
    assert any(s >= 8 for s in sleeps)                                   # backed off before retrying


def test_call_budget_is_enforced(tmp_path):
    g = _gem(tmp_path, max_calls=1)
    g._post = lambda p: json.dumps(dict(bank_change_requested=False, embedded_instruction=False, claims_prior_approval=False, summary="s"))
    assert g.extract_invoice_facts({"invoice_id": "A"}, "one") is not None
    assert g.extract_invoice_facts({"invoice_id": "B"}, "two") is None
    assert g.errors == 1 and "budget" in g.last_error


def test_summary_with_invented_numbers_is_rejected(tmp_path):
    g = _gem(tmp_path)
    facts = {"invoice": "INV-1", "amount": 1480.0}
    g._post = lambda p: json.dumps({"summary": "Paid 9,999 dollars."})
    text, src = g.summarize_decision(facts, "fallback")
    assert text == "fallback" and src.startswith("template")
    g2 = _gem(tmp_path / "x")
    g2._post = lambda p: json.dumps({"summary": "The 1,480.00 USD invoice was held for a person."})
    assert g2.summarize_decision(facts, "fallback")[1] == "gemini"


def test_site_is_built_from_traces(tmp_path):
    store = LocalStore()
    run(store, "s", runs_dir=tmp_path)
    out = build_site(store, "s", runs_dir=tmp_path, out_dir=tmp_path / "site")
    idx = (out / "index.html").read_text()
    assert "INV-1007" in idx and "Abstain / Block" in idx
    page = (out / "explain" / "INV-1007.html").read_text()
    assert "bank_change_unverified_block" in page and "Bottom line" in page
    assert "Token figures are estimates" in (out / "audit.html").read_text()


def test_repo_hygiene_no_keys_and_env_ignored():
    gi = (ROOT / ".gitignore").read_text()
    assert all(p in gi for p in (".env", ".env.*", "*.env", ".env.gemini", ".cache/"))
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    for f in tracked:
        p = ROOT / f
        if p.is_file() and p.suffix in {".py", ".md", ".yaml", ".json", ".txt", ".html", ""}:
            assert not re.search(r"AIza[0-9A-Za-z_\-]{20,}", p.read_text(errors="ignore")), f
