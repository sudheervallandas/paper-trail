"""Command line: python -m paper_trail [run|resume|explain|audit] ..."""
from __future__ import annotations

import argparse
import contextlib
import json

from .audit import audit_report
from .context import LocalStore, MekoStore
from .explain import explain
from .llm import make_llm
from .site import build_site
from .ledger import Ledger, sync_to_meko
from .learning import apply_reviews
from .learning_demo import learning_loop, load_reviews, render_markdown
from .pipeline import SimulatedCrash, load_data, run, token_summary
from pathlib import Path


def main(argv=None):
    ap = argparse.ArgumentParser(prog="paper_trail")
    ap.add_argument("command", choices=["run", "resume", "explain", "audit", "demo", "site", "review", "learn-demo", "ledger-sync"])
    ap.add_argument("invoice", nargs="?")
    ap.add_argument("--store", choices=["meko", "local"], default="meko")
    ap.add_argument("--run-id", default="demo")
    ap.add_argument("--datapack", default="paper-trail")
    ap.add_argument("--fail-after", type=int)
    ap.add_argument("--llm", choices=["none", "gemini", "auto"], default="none", help="optional Gemini layer (free tier)")
    ap.add_argument("--env-file", help="file containing GEMINI_API_KEY (read at runtime, never printed)")
    ap.add_argument("--site-dir", default=None)
    ap.add_argument("--batch", help="JSON file with a second batch of invoices (e.g. data/week2.json)")
    ap.add_argument("--ledger", help="Postgres DSN (postgresql://user@host:port/db) or a SQLite path for the invoice ledger")
    ap.add_argument("--reviews", default="data/reviews.json", help="human decisions on held payments (synthetic)")
    ap.add_argument("--from-run", help="run id (checkpoint in runs/) whose held payments are being reviewed")
    a = ap.parse_args(argv)
    if a.store == "local" and a.command in ("explain", "audit", "resume", "site"):
        ap.error("the local store lives in memory; use 'demo --store local' for an offline end-to-end run")
    llm = make_llm(a.llm, a.env_file)
    cm = MekoStore(a.datapack) if a.store == "meko" else contextlib.nullcontext(LocalStore())
    ledger = Ledger(a.ledger) if a.ledger else None
    with cm as store:
        if a.command == "learn-demo":
            res = learning_loop(store, load_reviews(a.reviews), a.batch or "data/week2.json", tag=a.run_id if a.run_id != "demo" else "learn", ledger=ledger)
            print(render_markdown(res))
            print(json.dumps(res["summary"], indent=2))
            return 0
        if a.command == "review":
            st = json.loads(Path(f"runs/{a.from_run}.json").read_text())
            done = apply_reviews(store, load_reviews(a.reviews), st["decisions"], load_data(), review_id=a.run_id, ledger=ledger)
            print(json.dumps([{k: v for k, v in r.items() if k != "note"} for r in done], indent=2))
            return 0
        if a.command == "ledger-sync":
            if ledger is None:
                ap.error("ledger-sync needs --ledger")
            print(json.dumps(sync_to_meko(store, ledger, a.run_id)))
            return 0
        if a.command in ("run", "resume", "demo"):
            try:
                st = run(store, a.run_id, fail_after=a.fail_after, llm=llm, batch_file=a.batch, ledger=ledger)
            except SimulatedCrash as e:
                print(f"Run stopped: {e}. Resume with: python -m paper_trail resume --run-id {a.run_id}")
                return 1
            print(json.dumps({"decisions": len(st["decisions"]), "resumed": st["resumed"], "tokens": token_summary(st), "llm": st.get("llm")}, indent=2))
            if a.command == "demo":
                print(explain(store, a.invoice or "INV-1007", a.run_id, llm=llm))
                print(audit_report(store, a.run_id)[1])
                print(build_site(store, a.run_id, llm=llm, **({"out_dir": a.site_dir} if a.site_dir else {})) / "index.html")
        elif a.command == "explain":
            print(explain(store, a.invoice, a.run_id, llm=llm))
        elif a.command == "site":
            print(build_site(store, a.run_id, llm=llm, **({"out_dir": a.site_dir} if a.site_dir else {})) / "index.html")
        elif a.command == "audit":
            md, path, h = audit_report(store, a.run_id)
            print(f"Wrote {path}; stored as artifact {h[:12]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
