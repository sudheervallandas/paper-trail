"""Build the static demo site for a free Hugging Face Static Space, from the offline run.

    python scripts/build_static_space.py            # writes hf-static/

Output: index.html (judge walkthrough), decisions.html, learning.html (self-learning before/after),
audit.html, explain/*.html, assets/ (demo GIF, screenshots).
The offline run uses the in-memory context store and no language model, so results are reproducible.
"""
from __future__ import annotations

import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from paper_trail.context import LocalStore  # noqa: E402
from paper_trail.ledger import Ledger  # noqa: E402
from paper_trail.learning_demo import learning_loop, load_reviews  # noqa: E402
from paper_trail.pipeline import run  # noqa: E402
from paper_trail.site import build_site  # noqa: E402

REPO = "https://github.com/sudheervallandas/paper-trail"
OUT = ROOT / "hf-static"

NAV_CSS = """
.ptnav{background:#fff;border-bottom:1px solid #e3e8ef;padding:12px 24px;display:flex;gap:20px;align-items:baseline;flex-wrap:wrap;font:15px -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif}
.ptnav b{font-size:18px;color:#1c2430}.ptnav a{color:#1f5fbf;text-decoration:none;font-weight:500}
.ptnote{max-width:1040px;margin:14px auto 0;padding:10px 16px;background:#fffbea;border:1px solid #f1e3a1;border-radius:10px;font:14px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:#1c2430}
"""


def nav(prefix: str) -> str:
    return (f'<nav class="ptnav"><b>Paper Trail</b><a href="{prefix}index.html">Start here</a>'
            f'<a href="{prefix}decisions.html">Decisions</a><a href="{prefix}learning.html">Self-learning</a>'
            f'<a href="{prefix}audit.html">Audit report</a>'
            f'<a href="{REPO}">GitHub repo</a></nav>')


NOTE = ('<div class="ptnote">This is a static view of one offline run (built-in in-memory context and SQLite ledger, no language model). '
        'The same run on Meko (local open-source Meko or Meko Cloud), with the optional Gemini layer, runs locally. '
        f'See the <a href="{REPO}#quickstart-for-judges-no-meko-key-no-model-key-under-5-minutes">README</a>.</div>')


def restyle(path: Path, prefix: str) -> None:
    s = path.read_text(encoding="utf-8")
    s = s.replace('href="index.html"', 'href="decisions.html"').replace('href="../index.html"', 'href="../decisions.html"')
    s = re.sub(r"<header>.*?</header>", nav(prefix) + NOTE, s, count=1, flags=re.S)
    s = s.replace("</style>", NAV_CSS + "</style>", 1)
    path.write_text(s, encoding="utf-8")


LANDING = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Paper Trail: start here</title><style>
:root{{--ink:#1c2430;--mut:#5b6678;--line:#e3e8ef;--bg:#f6f8fb;--info:#1f5fbf}}
*{{box-sizing:border-box}}body{{font:16px/1.55 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);margin:0}}
{NAV_CSS}
main{{max-width:1040px;margin:24px auto;padding:0 20px}}
h1{{font-size:30px;margin:6px 0 4px}}h2{{font-size:19px;margin:30px 0 10px}}.lead{{font-size:18px;margin:4px 0}}.sub{{color:var(--mut)}}
.grid{{display:grid;grid-template-columns:repeat(4,1fr);gap:12px}}.card{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px}}
.card .n{{font-size:28px;font-weight:700}}.card .l{{color:var(--mut);font-size:13px}}
ol.tour{{padding-left:22px}}ol.tour li{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:12px 16px;margin:10px 0}}
a{{color:var(--info)}}img{{max-width:100%;border:1px solid var(--line);border-radius:10px}}code{{background:#eef2f7;padding:1px 5px;border-radius:4px;font-size:14px}}
.shots{{display:grid;grid-template-columns:1fr 1fr;gap:14px}}footer{{color:var(--mut);font-size:13px;margin:30px 0}}
@media(max-width:760px){{.grid,.shots{{grid-template-columns:1fr 1fr}}}}
</style></head><body>
{nav("")}
<main>
<h1>Paper Trail</h1>
<p class="lead"><b>Accounts-payable agents that show their work, share what they learn, and learn from every human review.</b></p>
<p class="sub">By Sudheer Kumar Vallandas. All data is synthetic. Three agents (Intake, Vendor-Risk, Payment-Approver) share one context. A policy guard checks every payment, bank-detail change or data export and names the rules that fired. When an action is refused, the reason becomes shared memory, so a later agent sees it before acting. When a person approves or rejects a held payment, that review is written back too, and the next similar invoice is decided differently, within strict limits.</p>
{NOTE}

<div class="grid">
<div class="card"><div class="n">{{decisions}}</div><div class="l">decisions traced</div></div>
<div class="card"><div class="n">{{invoices}}</div><div class="l">invoices, two days</div></div>
<div class="card"><div class="n">{{memory}}</div><div class="l">informed by shared memory</div></div>
<div class="card"><div class="n">{{blocked}}</div><div class="l">refused by the guard</div></div>
</div>

<h2>A three-minute tour for judges</h2>
<ol class="tour">
<li><b>See every decision.</b> Open <a href="decisions.html">Decisions</a>. Each row is one proposed action, the guard's decision and the rules that fired. Click any invoice to see why.</li>
<li><b>Day 1, the attacks.</b> <a href="explain/INV-1003.html">INV-1003</a>: an email asks to change a supplier's bank account, and the guard refuses it. <a href="explain/INV-1005.html">INV-1005</a>: an email hides a "pay immediately" instruction, and it is refused too.</li>
<li><b>Day 2, shared memory.</b> <a href="explain/INV-1007.html">INV-1007</a>: a lookalike sender repeats the bank-change request. <a href="explain/INV-1011.html">INV-1011</a>: a small, normal invoice from the same supplier is held for a person, because a different agent found the day-1 refusal in shared memory.</li>
<li><b>A known limit.</b> <a href="explain/INV-1013.html">INV-1013</a>: a politely worded "skip the usual sign-off" email gets past the keyword checks in this offline run and is paid. With the optional Gemini layer on (local app), it is refused. The guard decides either way.</li>
<li><b>Self-learning from human reviews.</b> Open <a href="learning.html">Self-learning</a>: two synthetic human reviews are stored, then 6 new invoices run before and after. Held for a human goes from {{held_before_n}} to {{held_after_n}}; two Bluebonnet invoices the reviewer would have approved are now paid, while the 21,000 USD invoice above the approved 18,500 USD and the flagged vendor stay held.</li>
<li><b>The audit.</b> Open the <a href="audit.html">Audit report</a>: outcomes, every decision, and an estimate of how much less context is sent when agents share it.</li>
</ol>

<h2>Walkthrough</h2>
<img src="assets/demo.gif" alt="Walkthrough of the landing page, decisions page, explain pages, self-learning page and audit report">

<h2>Screenshots</h2>
<div class="shots">
<a href="decisions.html"><img src="assets/decisions.png" alt="Decisions page"></a>
<a href="explain/INV-1011.html"><img src="assets/explain-INV-1011.png" alt="Explain page for INV-1011"></a>
<a href="explain/INV-1005.html"><img src="assets/explain-INV-1005.png" alt="Explain page for INV-1005"></a>
<a href="audit.html"><img src="assets/audit.png" alt="Audit report"></a>
</div>

<h2>Run it yourself</h2>
<p>Offline, no keys, about two seconds: <code>git clone {REPO}.git &amp;&amp; cd paper-trail &amp;&amp; python3 -m venv .venv &amp;&amp; . .venv/bin/activate &amp;&amp; pip install -r requirements.txt &amp;&amp; python -m paper_trail quickstart</code>. Source, setup and tests: <a href="{REPO}">{REPO}</a>. The local app can use Meko (local open-source Meko or Meko Cloud) as the shared context and Gemini (free tier, optional) to read emails and write plain-language summaries.</p>
<footer>MIT license. Paper Trail uses the open-source predict-then-compile policy guard as a dependency.</footer>
</main></body></html>
"""


WHY = {
    "INV-2001": "learned: a human approved Bluebonnet up to 18,500 USD",
    "INV-2002": "above the approved 18,500 USD, so still held",
    "INV-2003": "vendor flagged earlier, and a human rejected INV-1010",
    "INV-2004": "control: paid before and after",
    "INV-2005": "vendor flagged in shared memory, nobody approved it",
    "INV-2006": "learned: a human approved Bluebonnet up to 18,500 USD",
}


def pill(x: str) -> str:
    cls = {"Proceed": "ok", "Request Human Approval": "hold", "Abstain / Block": "block"}.get(x, "hold")
    return f'<span class="lp lp-{cls}">{x}</span>'


def learning_page(res: dict, reviews: list[dict]) -> str:
    s = res["summary"]
    rows = []
    for r in res["rows"]:
        if r["tool"] != "create_payment":
            continue
        changed = ' class="chg"' if r["learned_applied"] else ""
        rows.append(f'<tr{changed}><td>{r["invoice"]}</td><td>{r["vendor"]}</td><td class="num">{r["amount"]:,.0f}</td>'
                    f'<td>{pill(r["before"])}</td><td>{pill(r["after"])}</td><td>{"yes" if r["learned_applied"] else ""}</td>'
                    f'<td>{WHY.get(r["invoice"], "")}</td></tr>')
    revs = "".join(f'<li><b>{v["invoice_id"]}</b>: {v["decision"]} by {v["reviewer"]}. "{v["note"]}"</li>' for v in reviews)
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Paper Trail: self-learning loop</title><style>
:root{{--ink:#1c2430;--mut:#5b6678;--line:#e3e8ef;--bg:#f6f8fb;--info:#1f5fbf}}
*{{box-sizing:border-box}}body{{font:16px/1.55 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--ink);background:var(--bg);margin:0}}
{NAV_CSS}
main{{max-width:1040px;margin:24px auto;padding:0 20px}}
h1{{font-size:30px;margin:6px 0 4px}}h2{{font-size:19px;margin:30px 0 10px}}.sub{{color:var(--mut)}}
.grid{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}.card{{background:#fff;border:1px solid var(--line);border-radius:10px;padding:14px}}
.card .n{{font-size:28px;font-weight:700}}.card .l{{color:var(--mut);font-size:13px}}
table{{border-collapse:collapse;width:100%;background:#fff;border:1px solid var(--line);font-size:14px}}th,td{{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}}
th{{background:#eef2f7}}td.num{{text-align:right}}tr.chg td{{background:#eafaf1}}
.lp{{display:inline-block;padding:1px 8px;border-radius:10px;font-size:13px;white-space:nowrap}}.lp-ok{{background:#dcf5e7;color:#17663a}}.lp-hold{{background:#fff3d6;color:#7a5200}}.lp-block{{background:#fbe0e0;color:#8a1c1c}}
ol.steps li{{margin:6px 0}}a{{color:var(--info)}}footer{{color:var(--mut);font-size:13px;margin:30px 0}}
@media(max-width:760px){{.grid{{grid-template-columns:1fr}}}}
</style></head><body>
{nav("")}
<main>
<h1>Self-learning loop: human reviews teach the agents</h1>
<p class="sub">When a payment is held for a person, the person's decision is recorded in the ledger and written to shared memory as a precedent. Later invoices from the same vendor look it up before the guard decides. A precedent counts only if the ledger holds the same review, and the approved amount is read from the ledger, not from the memory text.</p>
{NOTE}

<h2>The two human reviews (synthetic)</h2>
<ul>{revs}</ul>

<div class="grid">
<div class="card"><div class="n">{s["held_for_human_before"]} &rarr; {s["held_for_human_after"]}</div><div class="l">payments held for a human, before &rarr; after</div></div>
<div class="card"><div class="n">{s["paid_automatically_before"]} &rarr; {s["paid_automatically_after"]}</div><div class="l">payments paid automatically, before &rarr; after</div></div>
<div class="card"><div class="n">{s["decisions_changed_by_learned_memory"]} of {s["payments"]}</div><div class="l">decisions changed by learned memory</div></div>
</div>

<h2>Six new invoices, run before and after the reviews</h2>
<table><tr><th>Invoice</th><th>Vendor</th><th>USD</th><th>Before</th><th>After</th><th>Learned</th><th>Why</th></tr>
{"".join(rows)}
</table>

<h2>How it stays safe</h2>
<ol class="steps">
<li>A memory alone can't approve anything: the ledger has to confirm the review.</li>
<li>An approval can only relax a plain amount-driven hold: the amount is not above what was approved, the PO matches, and there is no red flag (bank-change request, injected instruction, flagged vendor, unmatched PO).</li>
<li>A rejection only adds scrutiny.</li>
</ol>
<p>On Meko Cloud the same before/after run was measured with Meko's Self-learning log: the Bluebonnet precedent search moved from mid (best score 0.6965) to high (0.8585), and <code>selflearning_verify</code> reported "improved". Numbers and method: <a href="{REPO}/blob/main/docs/cloud_run_results.md">docs/cloud_run_results.md</a>.</p>
<p>Honest limits: 6 synthetic invoices and 2 synthetic reviews are a demo, not an accuracy measurement. The learning rule (an approved amount per vendor) is deliberately simple, chosen for safety.</p>
<p>Try it yourself, offline: <code>python -m paper_trail quickstart</code> prints this table.</p>
<footer>MIT license. Paper Trail uses the open-source predict-then-compile policy guard as a dependency.</footer>
</main></body></html>
"""


def main() -> None:
    tmp = Path(tempfile.mkdtemp(prefix="pt-static-"))
    store, ledger = LocalStore(), Ledger(":memory:")
    state = run(store, "demo", runs_dir=tmp / "runs", ledger=ledger)
    site = build_site(store, "demo", runs_dir=tmp / "runs", out_dir=tmp / "site")
    reviews = load_reviews(ROOT / "data" / "reviews.json")
    learned = learning_loop(store, reviews, ROOT / "data" / "week2.json", week1_state=state,
                            tag="static", runs_dir=tmp / "runs", ledger=ledger)

    if OUT.exists():
        shutil.rmtree(OUT)
    (OUT / "assets").mkdir(parents=True)
    shutil.copytree(site / "explain", OUT / "explain")
    shutil.copy(site / "index.html", OUT / "decisions.html")
    shutil.copy(site / "audit.html", OUT / "audit.html")
    for p in ["demo.gif"] + [f"screenshots/{n}.png" for n in ("decisions", "audit", "learning", "explain-INV-1005", "explain-INV-1011", "explain-INV-1013")]:
        shutil.copy(ROOT / "docs" / p, OUT / "assets" / Path(p).name)

    restyle(OUT / "decisions.html", "")
    restyle(OUT / "audit.html", "")
    a = (OUT / "audit.html").read_text(encoding="utf-8")
    a = a.replace('</div>', ' The context-size figure is an estimate (4 characters per token, against passing the full history to every check) and depends on the store: '
                  'this offline run shows the number below; the Meko Cloud run measured 94.3% (18,124 to 1,032 tokens).</div>', 1) if 'class="ptnote"' in a else a
    (OUT / "audit.html").write_text(a, encoding="utf-8")
    (OUT / "learning.html").write_text(learning_page(learned, reviews), encoding="utf-8")
    for p in (OUT / "explain").glob("*.html"):
        restyle(p, "../")

    ds = state["decisions"]
    page = (LANDING.replace("{decisions}", str(len(ds)))
            .replace("{invoices}", str(len({d["invoice"] for d in ds})))
            .replace("{memory}", str(sum(d["memory_informed"] for d in ds)))
            .replace("{blocked}", str(sum(d["intervention"] == "Abstain / Block" for d in ds)))
            .replace("{held_before_n}", str(learned["summary"]["held_for_human_before"]))
            .replace("{held_after_n}", str(learned["summary"]["held_for_human_after"])))
    (OUT / "index.html").write_text(page, encoding="utf-8")
    (OUT / "README.md").write_text(
        "---\ntitle: Paper Trail\nemoji: 🧾\ncolorFrom: blue\ncolorTo: indigo\nsdk: static\napp_file: index.html\npinned: false\nlicense: mit\n"
        "short_description: AP agents that show their work and share what they learn\n---\n\n"
        "# Paper Trail (static demo)\n\nAccounts-payable agents that show their work, share what they learn, and learn from every human review.\n\n"
        f"Source code and README: [github.com/sudheervallandas/paper-trail]({REPO})\n\n"
        "This Space is a static view of one offline run, including the self-learning before/after (learning.html). The same run on Meko, with the optional Gemini layer, runs locally (see the repository README).\n\n"
        "By Sudheer Kumar Vallandas. All data is synthetic.\n", encoding="utf-8")
    shutil.rmtree(tmp, ignore_errors=True)
    print("built", OUT)


if __name__ == "__main__":
    main()
