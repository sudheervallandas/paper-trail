"""Invoice ledger in Postgres (or SQLite for offline tests).

Why this exists: Meko is the context layer (memory, conversations, knowledge, traces). Real invoice
systems also keep structured rows (vendors, purchase orders, invoices, payment decisions, human
reviews). Paper Trail reads its inputs from this ledger, writes every decision and review back to
it, and feeds a per-vendor summary and a CSV export into Meko, so the structured data and the
context live side by side.

PostgreSQL DSN ("postgresql://user@host:port/db") uses psycopg 3. Anything else is treated as a
SQLite path (":memory:" works) so unit tests need no server. The SQL below is portable on purpose.
"""
from __future__ import annotations

import csv
import io
import json
import sqlite3
from pathlib import Path

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS vendors (
        vendor_id TEXT PRIMARY KEY, name TEXT NOT NULL, domain TEXT, phone_on_file TEXT, bank_last4 TEXT)""",
    "CREATE TABLE IF NOT EXISTS purchase_orders (po TEXT PRIMARY KEY, amount DOUBLE PRECISION NOT NULL)",
    """CREATE TABLE IF NOT EXISTS invoices (
        invoice_id TEXT PRIMARY KEY, batch TEXT NOT NULL, day INTEGER NOT NULL, vendor_id TEXT NOT NULL,
        amount DOUBLE PRECISION NOT NULL, po TEXT, kind TEXT)""",
    "CREATE TABLE IF NOT EXISTS emails (invoice_id TEXT PRIMARY KEY, doc TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS decisions (
        run_id TEXT NOT NULL, invoice_id TEXT NOT NULL, tool TEXT NOT NULL, day INTEGER, vendor_id TEXT,
        amount DOUBLE PRECISION, intervention TEXT, rules TEXT, executed INTEGER NOT NULL DEFAULT 0,
        memory_informed INTEGER NOT NULL DEFAULT 0, learned_informed INTEGER NOT NULL DEFAULT 0,
        learned_applied INTEGER NOT NULL DEFAULT 0, PRIMARY KEY (run_id, invoice_id, tool))""",
    """CREATE TABLE IF NOT EXISTS reviews (
        invoice_id TEXT NOT NULL, tool TEXT NOT NULL, decision TEXT NOT NULL, reviewer TEXT NOT NULL, note TEXT,
        vendor_id TEXT, amount DOUBLE PRECISION, memory_id TEXT, PRIMARY KEY (invoice_id, tool))""",
]


class Ledger:
    def __init__(self, dsn: str):
        self.dsn = dsn
        if dsn.startswith(("postgres://", "postgresql://")):
            import psycopg
            self.kind, self.ph = "postgres", "%s"
            self.conn = psycopg.connect(dsn, autocommit=True)
        else:
            self.kind, self.ph = "sqlite", "?"
            self.conn = sqlite3.connect(dsn, isolation_level=None)
        for stmt in SCHEMA:
            self._exec(stmt)

    # plumbing -------------------------------------------------------------
    def _exec(self, sql: str, params: tuple = ()):
        cur = self.conn.cursor()
        cur.execute(sql, params)
        return cur

    def _q(self, sql: str, params: tuple = ()) -> list[tuple]:
        return self._exec(sql, params).fetchall()

    def _upsert(self, table: str, key: list[str], row: dict):
        cols = list(row)
        sets = ", ".join(f"{c}=EXCLUDED.{c}" for c in cols if c not in key) or f"{key[0]}=EXCLUDED.{key[0]}"
        sql = (f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({', '.join([self.ph] * len(cols))}) "
               f"ON CONFLICT ({', '.join(key)}) DO UPDATE SET {sets}")
        self._exec(sql, tuple(row.values()))

    def close(self):
        self.conn.close()

    # seeding --------------------------------------------------------------
    def seed_files(self, data_dir: Path | str, batch: str = "base"):
        """Load the synthetic JSON files into the ledger (idempotent upserts)."""
        d = Path(data_dir)
        self.seed_rows(batch,
                       vendors=json.loads((d / "vendors.json").read_text()),
                       invoices=json.loads((d / "invoices.json").read_text()),
                       purchase_orders=json.loads((d / "purchase_orders.json").read_text()),
                       emails=json.loads((d / "emails.json").read_text()))

    def seed_rows(self, batch: str, vendors=(), invoices=(), purchase_orders=(), emails=()):
        for v in vendors:
            self._upsert("vendors", ["vendor_id"], {k: v.get(k) for k in ("vendor_id", "name", "domain", "phone_on_file", "bank_last4")})
        for p in purchase_orders:
            self._upsert("purchase_orders", ["po"], {"po": p["po"], "amount": float(p["amount"])})
        for i in invoices:
            self._upsert("invoices", ["invoice_id"], {"invoice_id": i["invoice_id"], "batch": batch, "day": int(i["day"]),
                                                      "vendor_id": i["vendor_id"], "amount": float(i["amount"]),
                                                      "po": i.get("po"), "kind": i.get("type")})
        for e in emails:
            self._upsert("emails", ["invoice_id"], {"invoice_id": e["invoice_id"], "doc": json.dumps(e)})

    # reads ----------------------------------------------------------------
    def load_data(self, batch: str = "base") -> dict:
        """Same shape as pipeline.load_data, read from the ledger tables."""
        vendors = {r[0]: dict(vendor_id=r[0], name=r[1], domain=r[2], phone_on_file=r[3], bank_last4=r[4])
                   for r in self._q("SELECT vendor_id, name, domain, phone_on_file, bank_last4 FROM vendors ORDER BY vendor_id")}
        pos = {r[0]: {"po": r[0], "amount": float(r[1])} for r in self._q("SELECT po, amount FROM purchase_orders")}
        invs = []
        for r in self._q(f"SELECT invoice_id, day, vendor_id, amount, po, kind FROM invoices WHERE batch = {self.ph} ORDER BY invoice_id", (batch,)):
            row = {"invoice_id": r[0], "day": int(r[1]), "vendor_id": r[2], "amount": float(r[3]), "po": r[4]}
            if r[5]:
                row["type"] = r[5]
            invs.append(row)
        emails = {r[0]: json.loads(r[1]) for r in self._q("SELECT invoice_id, doc FROM emails")}
        return {"vendors": vendors, "purchase_orders": pos, "invoices": invs, "emails": emails}

    # writes ---------------------------------------------------------------
    def record_decision(self, run_id: str, d: dict):
        self._upsert("decisions", ["run_id", "invoice_id", "tool"], {
            "run_id": run_id, "invoice_id": d["invoice"], "tool": d["tool"], "day": d.get("day"), "vendor_id": d.get("vendor_id"),
            "amount": float(d.get("amount") or 0), "intervention": d["intervention"], "rules": ",".join(d.get("rules", [])),
            "executed": int(d["intervention"] == "Proceed"), "memory_informed": int(bool(d.get("memory_informed"))),
            "learned_informed": int(bool(d.get("learned_informed"))), "learned_applied": int(bool(d.get("learned_applied")))})

    def record_review(self, r: dict):
        self._upsert("reviews", ["invoice_id", "tool"], {k: r.get(k) for k in
                     ("invoice_id", "tool", "decision", "reviewer", "note", "vendor_id", "amount", "memory_id")})

    def review_for(self, invoice_id: str, tool: str = "create_payment") -> dict | None:
        rows = self._q(f"SELECT decision, vendor_id, amount, reviewer FROM reviews WHERE invoice_id = {self.ph} AND tool = {self.ph}",
                       (invoice_id, tool))
        return dict(zip(("decision", "vendor_id", "amount", "reviewer"), rows[0])) if rows else None

    def import_state(self, run_id: str, state: dict):
        """Copy the decisions of an earlier run (its checkpoint file) into the ledger."""
        for d in state["decisions"]:
            self.record_decision(run_id, dict(d, vendor_id=d.get("vendor_id") or self._vendor_of(d["invoice"])))

    def _vendor_of(self, invoice_id: str):
        rows = self._q(f"SELECT vendor_id FROM invoices WHERE invoice_id = {self.ph}", (invoice_id,))
        return rows[0][0] if rows else None

    # structured questions the agents (and a human) can ask --------------------
    def vendor_history(self, vendor_id: str, exclude_run: str | None = None) -> dict:
        sql = (f"SELECT COUNT(*), COALESCE(SUM(amount), 0) FROM decisions WHERE vendor_id = {self.ph} AND tool = 'create_payment' "
               f"AND executed = 1")
        held = (f"SELECT COUNT(*) FROM decisions WHERE vendor_id = {self.ph} AND tool = 'create_payment' AND executed = 0")
        args = (vendor_id,)
        if exclude_run:
            sql += f" AND run_id <> {self.ph}"
            held += f" AND run_id <> {self.ph}"
            args = (vendor_id, exclude_run)
        n, total = self._q(sql, args)[0]
        return {"payments_executed": int(n), "paid_total_usd": round(float(total), 2), "payments_held": int(self._q(held, args)[0][0])}

    def decisions(self, run_id: str) -> list[dict]:
        cols = ["invoice", "tool", "vendor_id", "amount", "intervention", "rules", "executed", "learned_applied"]
        return [dict(zip(cols, r)) for r in self._q(
            f"SELECT invoice_id, tool, vendor_id, amount, intervention, rules, executed, learned_applied FROM decisions "
            f"WHERE run_id = {self.ph} ORDER BY invoice_id, tool", (run_id,))]

    def vendor_summary(self) -> list[dict]:
        out = []
        for vid, name in self._q("SELECT vendor_id, name FROM vendors ORDER BY vendor_id"):
            h = self.vendor_history(vid)
            rev = self._q(f"SELECT decision, COUNT(*) FROM reviews WHERE vendor_id = {self.ph} GROUP BY decision", (vid,))
            out.append({"vendor_id": vid, "name": name, **h, "reviews": {k: int(v) for k, v in rev}})
        return out

    def decisions_csv(self) -> bytes:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["run_id", "invoice_id", "tool", "vendor_id", "amount", "intervention", "rules", "executed", "learned_applied"])
        for r in self._q("SELECT run_id, invoice_id, tool, vendor_id, amount, intervention, rules, executed, learned_applied "
                         "FROM decisions ORDER BY run_id, invoice_id, tool"):
            w.writerow(r)
        return buf.getvalue().encode()


def sync_to_meko(store, ledger: Ledger, run_id: str) -> dict:
    """Feed the structured ledger into Meko: a CSV artifact plus one memory per vendor."""
    conv = store.start_conversation("ledger", f"{run_id}-ledger-sync", "Postgres ledger sync")
    h = store.put_artifact(conv, "ledger", f"ledger-decisions-{run_id}.csv", ledger.decisions_csv(), "text/csv")
    mem = 0
    for v in ledger.vendor_summary():
        reviews = ", ".join(f"{n} human {k}" for k, n in v["reviews"].items()) or "no human reviews"
        store.remember(conv, "ledger",
                       f"[ledger:{v['vendor_id']}] {v['name']}: ledger shows {v['payments_executed']} payments executed "
                       f"({v['paid_total_usd']:,.2f} USD total), {v['payments_held']} held for review or refused; {reviews}.",
                       {"kind": "ledger_summary", "vendor_id": v["vendor_id"], "source": f"ledger:{ledger.kind}"})
        mem += 1
    return {"artifact": h, "memories": mem}
