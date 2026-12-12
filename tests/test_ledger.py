"""Invoice ledger: SQLite always, Postgres too when PT_PG_DSN points at a server (e.g. postgresql://user@127.0.0.1:5432/db)."""
import csv
import io
import os
import uuid

import pytest

from paper_trail.context import LocalStore
from paper_trail.ledger import Ledger, sync_to_meko
from paper_trail.learning_demo import learning_loop, load_reviews
from paper_trail.pipeline import ROOT, load_data, run

PG = os.environ.get("PT_PG_DSN")
BATCH = ROOT / "data" / "week2.json"


@pytest.fixture(params=["sqlite"] + (["postgres"] if PG else []))
def ledger(request):
    if request.param == "sqlite":
        yield Ledger(":memory:")
        return
    import psycopg
    schema = "t_" + uuid.uuid4().hex[:8]
    admin = psycopg.connect(PG, autocommit=True)
    admin.execute(f"CREATE SCHEMA {schema}")
    sep = "&" if "?" in PG else "?"
    lg = Ledger(f"{PG}{sep}options=-csearch_path%3D{schema}")
    yield lg
    lg.close()
    admin.execute(f"DROP SCHEMA {schema} CASCADE")
    admin.close()


def test_roundtrip_matches_json_files(ledger):
    ledger.seed_files(ROOT / "data")
    ledger.seed_files(ROOT / "data")  # idempotent
    a, b = ledger.load_data(), load_data()
    assert a["invoices"] == b["invoices"] and a["vendors"] == b["vendors"]
    assert a["purchase_orders"] == b["purchase_orders"] and a["emails"] == b["emails"]


def test_run_from_ledger_gives_same_decisions_and_records_them(ledger, tmp_path):
    plain = run(LocalStore(), "p", runs_dir=tmp_path)
    fromdb = run(LocalStore(), "db", runs_dir=tmp_path, ledger=ledger)
    assert [(d["invoice"], d["tool"], d["intervention"]) for d in plain["decisions"]] == \
           [(d["invoice"], d["tool"], d["intervention"]) for d in fromdb["decisions"]]
    rows = ledger.decisions("db")
    assert len(rows) == 16 and sum(r["executed"] for r in rows) == 4
    run(LocalStore(), "db", runs_dir=tmp_path, ledger=ledger)  # a rerun does not duplicate rows
    assert len(ledger.decisions("db")) == 16


def test_vendor_history_is_read_by_the_risk_agent(ledger, tmp_path):
    store = LocalStore()
    run(store, "one", runs_dir=tmp_path, ledger=ledger)
    h = ledger.vendor_history("V001")
    assert h["payments_executed"] == 2 and h["paid_total_usd"] == 3300.0
    run(store, "two", runs_dir=tmp_path, batch_file=BATCH, ledger=ledger)
    turns = [m for c in store.conversations.values() for m in c["messages"] if m["metadata"].get("stage") == "vendor_risk"]
    ledger_notes = [m for m in turns if m["metadata"].get("ledger_history")]
    assert ledger_notes and any("Ledger: 2 payments executed (3,300.00 USD)" in m["output"] for m in ledger_notes)
    assert ledger.vendor_history("V001", exclude_run="one")["payments_executed"] == 1  # only the week-2 INV-2004


def test_loop_with_ledger_records_reviews_and_feeds_meko(ledger, tmp_path):
    store = LocalStore()
    res = learning_loop(store, load_reviews(ROOT / "data" / "reviews.json"), BATCH, tag="l", runs_dir=tmp_path, ledger=ledger)
    assert res["summary"]["decisions_changed_by_learned_memory"] == 2
    after = {r["invoice"]: r for r in ledger.decisions("l-after")}
    assert after["INV-2001"]["intervention"] == "Proceed" and after["INV-2001"]["learned_applied"] == 1
    summary = {v["vendor_id"]: v for v in ledger.vendor_summary()}
    assert summary["V002"]["reviews"] == {"approve": 1} and summary["V005"]["reviews"] == {"reject": 1}
    out = sync_to_meko(store, ledger, "l-after")
    assert out["memories"] == 5 and out["artifact"] in store.artifacts
    assert any(m["memory"].startswith("[ledger:V002]") for m in store.memories)
    rows = list(csv.DictReader(io.StringIO(store.artifacts[out["artifact"]].decode())))
    assert any(r["invoice_id"] == "INV-2001" and r["intervention"] == "Proceed" for r in rows)
