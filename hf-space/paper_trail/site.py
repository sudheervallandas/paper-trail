"""Static HTML views (no server, no JavaScript): an index, an audit page and one explain page per invoice."""
from __future__ import annotations

import collections
import html
import json
import re
from pathlib import Path

from .explain import explain_data
from .pipeline import ROOT, state_path, token_summary

CSS = """
:root{--ink:#1c2430;--mut:#5b6678;--line:#e3e8ef;--bg:#f6f8fb;--ok:#1a7f4b;--ask:#a15c00;--info:#1f5fbf;--bad:#b42318}
*{box-sizing:border-box}body{font:15px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);margin:0}
header{background:#fff;border-bottom:1px solid var(--line);padding:14px 28px;display:flex;gap:24px;align-items:baseline}
header b{font-size:18px}header a{color:var(--info);text-decoration:none;font-weight:500}
main{max-width:1040px;margin:24px auto;padding:0 20px}
h1{font-size:24px;margin:8px 0 4px}h2{font-size:17px;margin:28px 0 10px}.sub{color:var(--mut);margin:0 0 18px}
.cards{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px}
.card .n{font-size:28px;font-weight:700}.card .l{color:var(--mut);font-size:13px}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid var(--line);border-radius:10px;overflow:hidden;font-size:14px}
th,td{padding:8px 10px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}th{background:#fafbfd;color:var(--mut);font-weight:600;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
tr:last-child td{border-bottom:0}code{background:#eef2f7;padding:1px 5px;border-radius:4px;font-size:13px}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap}
.p-Proceed{background:#e6f4ec;color:var(--ok)}.p-Request{background:#fdf1dc;color:var(--ask)}.p-Seek{background:#e5eefb;color:var(--info)}.p-Abstain{background:#fde8e6;color:var(--bad)}
.step{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px 16px;margin:10px 0;display:grid;grid-template-columns:150px 1fr;gap:14px}
.who{font-weight:700}.rule{margin:6px 0 0;padding:8px 10px;background:#f2f5fa;border-left:3px solid var(--info);border-radius:4px;font-size:14px}
.bottom{background:#10233f;color:#fff;border-radius:10px;padding:16px 18px;margin:16px 0}.bottom code{background:#23406b;color:#fff}
.summary{background:#fffbea;border:1px solid #f1e3a1;border-radius:10px;padding:12px 16px;margin:12px 0}.tag{color:var(--mut);font-size:12px}
.note{color:var(--mut);font-size:13px;margin-top:22px}.mem{color:var(--ok);font-weight:600}
"""


def _pill(intervention: str | None) -> str:
    key = (intervention or "Abstain").split()[0]
    return f'<span class="pill p-{key}">{html.escape(intervention or "check failed")}</span>'


def _code(s: str) -> str:
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", html.escape(s))


def _page(title: str, body: str, prefix: str = "") -> str:
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body>"
            f'<header><b>Paper Trail</b><a href="{prefix}index.html">Decisions</a><a href="{prefix}audit.html">Audit report</a></header>'
            f"<main>{body}</main></body></html>")


def _llm_line(state: dict) -> str:
    l = state.get("llm") or {}
    if l.get("backend") == "gemini":
        return (f"Language model: {html.escape(str(l.get('model')))} (free tier), {l.get('calls', 0)} calls, "
                f"{l.get('cache_hits', 0)} cache hits, {l.get('errors', 0)} errors. It reads emails and writes summaries; "
                "the policy guard decides every action.")
    return "Language model: off (deterministic checks only)."


def build_site(store, run_id: str = "demo", runs_dir=ROOT / "runs", out_dir=ROOT / "site", llm=None) -> Path:
    state = json.loads(state_path(run_id, runs_dir).read_text())
    out = Path(out_dir)
    (out / "explain").mkdir(parents=True, exist_ok=True)
    ds = state["decisions"]
    by = collections.Counter(d["intervention"] for d in ds)
    tok = token_summary(state)
    informed = sum(d["memory_informed"] for d in ds)

    def cards(items):
        return '<div class="cards">' + "".join(f'<div class="card"><div class="n">{n}</div><div class="l">{html.escape(l)}</div></div>' for n, l in items) + "</div>"

    # explain pages
    invoices = list(dict.fromkeys(d["invoice"] for d in ds))
    for inv in invoices:
        e = explain_data(store, inv, run_id, runs_dir, llm)
        steps = ""
        for s in e["steps"]:
            rules = "".join(f'<div class="rule"><b>Rule</b> <code>{html.escape(r["id"])}</code> {_pill(r["intervention"])}<br>{html.escape(r["text"])}</div>' for r in s["rules"])
            steps += f'<div class="step"><div class="who">{html.escape(s["who"])}</div><div>{_code(s["text"])}{rules}</div></div>'
        summ = ""
        if e["summary_source"] == "gemini":
            summ = f'<div class="summary"><b>In plain words</b><br>{html.escape(e["summary"])}<div class="tag">Written by Gemini from the stored steps. The rules above are the authority.</div></div>'
        body = (f'<p class="sub"><a href="../index.html">All decisions</a></p><h1>Why did the agents do that? Invoice {html.escape(inv)}</h1>'
                f'<p class="sub">Built from the traces stored in the shared context. Read it top to bottom.</p>{summ}{steps}'
                f'<div class="bottom"><b>Bottom line.</b> {_code(e["bottom_line"])}</div>')
        (out / "explain" / f"{inv}.html").write_text(_page(f"Invoice {inv}", body, "../"))

    rows = "".join(
        f'<tr><td><a href="explain/{html.escape(d["invoice"])}.html">{html.escape(d["invoice"])}</a></td><td>{d["day"]}</td><td>{html.escape(d["vendor"])}</td>'
        f'<td>{d["amount"]:,.2f}</td><td><code>{html.escape(d["tool"])}</code></td><td>{_pill(d["intervention"])}</td>'
        f'<td>{", ".join("<code>%s</code>" % html.escape(r) for r in d["rules"]) or "default"}</td>'
        f'<td class="mem">{"shared memory" if d["memory_informed"] else ""}</td></tr>' for d in ds)
    table = ('<table><tr><th>Invoice</th><th>Day</th><th>Vendor</th><th>USD</th><th>Action</th><th>Decision</th><th>Rules fired</th><th>Informed by</th></tr>'
             + rows + "</table>")
    body = (f'<h1>Every decision, traceable</h1><p class="sub">Run <code>{html.escape(run_id)}</code>. Click an invoice to see why.</p>'
            + cards([(len(ds), "decisions traced"), (len(invoices), "invoices"), (informed, "informed by shared memory"), (by.get("Abstain / Block", 0), "refused")])
            + "<h2>Decisions</h2>" + table + f'<p class="note">All data is synthetic. {html.escape(_llm_line(state))}</p>')
    (out / "index.html").write_text(_page("Paper Trail: decisions", body))

    outc = "".join(f"<tr><td>{_pill(k)}</td><td>{v}</td></tr>" for k, v in by.most_common())
    audit = (f'<h1>Audit report</h1><p class="sub">Run <code>{html.escape(run_id)}</code> on {html.escape(state["backend"])}. '
             f'{len(ds)} decisions across {len(invoices)} invoices. Skipped on resume (already decided before a failure): {state.get("resumed", 0)}.</p>'
             + cards([(f'{tok["reduction_pct"]}%', "fewer context tokens (est.)"), (f'{tok["shared_context_tokens_est"]:,}', "tokens with shared context"),
                      (f'{tok["baseline_tokens_est"]:,}', "tokens passing full history"), (informed, "decisions informed by memory")])
             + f"<h2>Outcomes</h2><table><tr><th>Decision</th><th>Count</th></tr>{outc}</table>"
             + "<h2>Every decision</h2>" + table.replace("explain/", "explain/")
             + f'<p class="note">Token figures are estimates (about 4 characters per token). {html.escape(_llm_line(state))}</p>')
    (out / "audit.html").write_text(_page("Paper Trail: audit report", audit))
    return out
