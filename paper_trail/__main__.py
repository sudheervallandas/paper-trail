"""Command line. Start with:  python -m paper_trail quickstart   (offline, no keys, about 2 seconds)."""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import sys
from pathlib import Path

from .audit import audit_report
from .context import LocalStore, MekoError, MekoStore
from .explain import explain
from .llm import make_llm
from .site import build_site
from .ledger import Ledger, sync_to_meko
from .learning import apply_reviews
from .learning_demo import learning_loop, load_reviews, render_markdown
from .pipeline import CheckpointMismatch, SimulatedCrash, load_data, run, token_summary

COMMANDS = ["quickstart", "run", "resume", "explain", "audit", "demo", "site", "review", "learn-demo", "ledger-sync"]


def _pick_store(choice: str) -> str:
    if choice != "auto":
        return choice
    return "meko" if any(os.environ.get(k) for k in ("MEKO_URL", "MEKO_TOKEN", "MEKO_TOKEN_FILE")) else "local"


def quickstart(site_dir=None) -> int:
    """Everything offline in one go: 13 invoices, explain, audit, web pages, then the self-learning before/after."""
    store, ledger = LocalStore(), Ledger(":memory:")
    st = run(store, "quickstart", ledger=ledger)
    by = {}
    for d in st["decisions"]:
        by[d["intervention"]] = by.get(d["intervention"], 0) + 1
    tok = token_summary(st)
    _, audit_path, _ = audit_report(store, "quickstart")
    index = build_site(store, "quickstart", **({"out_dir": site_dir} if site_dir else {})) / "index.html"
    res = learning_loop(store, load_reviews(Path(__file__).resolve().parent.parent / "data" / "reviews.json"),
                        Path(__file__).resolve().parent.parent / "data" / "week2.json", week1_state=st, tag="quickstart", ledger=ledger)
    s = res["summary"]
    print("Paper Trail quickstart (offline: in-memory context store, SQLite ledger, no model, synthetic data)\n")
    print(f"1. Batch 1: {len({d['invoice'] for d in st['decisions']})} invoices, {len(st['decisions'])} guarded decisions: "
          + ", ".join(f"{n} {k}" for k, n in sorted(by.items())))
    print(f"   Shared memory informed {sum(d['memory_informed'] for d in st['decisions'])} decisions "
          "(e.g. INV-1011: small, PO-matched, held because another agent blocked this vendor's bank change on day 1).")
    print(f"   Retrieved context over all {tok['checks']} risk checks (estimate, 4 chars/token): {tok['shared_context_tokens_est']:,} vs {tok['baseline_tokens_est']:,} "
          "tokens if every check got the full history.")
    print("2. Self-learning: two human reviews stored as memory, then 6 new invoices run before and after.")
    print(f"   Held for a human: {s['held_for_human_before']} -> {s['held_for_human_after']}; "
          f"paid automatically: {s['paid_automatically_before']} -> {s['paid_automatically_after']}; "
          f"changed by learned memory: {s['decisions_changed_by_learned_memory']} of {s['payments']}.")
    print(render_markdown(res))
    print(f"3. Open {index} in a browser (static HTML). Audit report: {audit_path}")
    print("   One invoice in plain words:  python -m paper_trail demo INV-1011 --store local")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="paper_trail")
    ap.add_argument("command", choices=COMMANDS, help="quickstart = offline end-to-end demo, no keys needed")
    ap.add_argument("invoice", nargs="?")
    ap.add_argument("--store", choices=["auto", "meko", "local"], default="auto",
                    help="auto: Meko if MEKO_URL / MEKO_TOKEN / MEKO_TOKEN_FILE is set, else the in-memory stand-in")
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
    if a.command == "quickstart":
        return quickstart(a.site_dir)
    a.store = _pick_store(a.store)
    print(f"[context store: {'Meko at ' + os.environ.get('MEKO_URL', 'http://127.0.0.1:7777/mcp') if a.store == 'meko' else 'local in-memory stand-in (no Meko)'}]",
          file=sys.stderr)
    try:
        return _main(ap, a)
    except (MekoError, CheckpointMismatch) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except OSError as e:
        if a.store == "meko":
            print(f"error: could not reach Meko ({e.__class__.__name__}). Check MEKO_URL, or run offline: python -m paper_trail quickstart",
                  file=sys.stderr)
            return 2
        raise


def _main(ap, a):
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
            if ledger is None:
                ap.error("review needs --ledger: a precedent counts only if the ledger records the human review")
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
