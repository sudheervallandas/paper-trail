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
from .pipeline import SimulatedCrash, run, token_summary


def main(argv=None):
    ap = argparse.ArgumentParser(prog="paper_trail")
    ap.add_argument("command", choices=["run", "resume", "explain", "audit", "demo", "site"])
    ap.add_argument("invoice", nargs="?")
    ap.add_argument("--store", choices=["meko", "local"], default="meko")
    ap.add_argument("--run-id", default="demo")
    ap.add_argument("--datapack", default="paper-trail")
    ap.add_argument("--fail-after", type=int)
    ap.add_argument("--llm", choices=["none", "gemini", "auto"], default="none", help="optional Gemini layer (free tier)")
    ap.add_argument("--env-file", help="file containing GEMINI_API_KEY (read at runtime, never printed)")
    ap.add_argument("--site-dir", default=None)
    a = ap.parse_args(argv)
    if a.store == "local" and a.command in ("explain", "audit", "resume", "site"):
        ap.error("the local store lives in memory; use 'demo --store local' for an offline end-to-end run")
    llm = make_llm(a.llm, a.env_file)
    cm = MekoStore(a.datapack) if a.store == "meko" else contextlib.nullcontext(LocalStore())
    with cm as store:
        if a.command in ("run", "resume", "demo"):
            try:
                st = run(store, a.run_id, fail_after=a.fail_after, llm=llm)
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
