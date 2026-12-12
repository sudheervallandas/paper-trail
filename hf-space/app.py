"""Paper Trail demo for a free Hugging Face Space (CPU, no paid key).

Default mode is deterministic and offline: the in-memory context store and no language model.
A visitor may paste their own free Gemini API key to turn the optional model layer on. The key is
used only for that request, is never logged or stored, and the policy guard decides every action either way.
The shared context here is the built-in in-memory store; the full project uses Meko (see the repository README).
"""
from __future__ import annotations

import html
import shutil
import tempfile
from pathlib import Path

import gradio as gr

from paper_trail.context import LocalStore
from paper_trail.llm import GeminiLLM, NullLLM
from paper_trail.pipeline import run, token_summary
from paper_trail.site import build_site

HERE = Path(__file__).resolve().parent
INTRO = """
# Paper Trail
**Accounts-payable agents that can show their work, and that learn from each other's near misses.**

Three agents share one context. A policy guard decides every payment, bank-detail change or data export and names the rules that fired.
When an action is refused, the reason becomes shared memory, so a later agent sees it before acting.

This demo runs offline with a built-in in-memory context store. The full project stores the same context in **Meko**.
Optionally paste **your own** free Gemini API key to let the model read the invoice emails and write plain-language summaries.
The key is used only for your request and is not stored. Gemini can only add risk flags; the guard decides.
"""


def _frame(path: Path, height: int = 900) -> str:
    doc = path.read_text(encoding="utf-8")
    return (f'<iframe style="width:100%;height:{height}px;border:1px solid #e3e8ef;border-radius:10px;background:#fff" '
            f'srcdoc="{html.escape(doc, quote=True)}"></iframe>')


def run_demo(user_key: str, invoice: str):
    tmp = Path(tempfile.mkdtemp(prefix="paper-trail-"))
    key = (user_key or "").strip()
    llm = GeminiLLM(key, cache_path=tmp / "cache.json") if key else NullLLM()
    store = LocalStore()
    state = run(store, "demo", runs_dir=tmp / "runs", llm=llm)
    site = build_site(store, "demo", runs_dir=tmp / "runs", out_dir=tmp / "site", llm=llm if key else None)
    invoices = list(dict.fromkeys(d["invoice"] for d in state["decisions"]))
    inv = invoice if invoice in invoices else "INV-1013"
    tok = token_summary(state)
    l = state.get("llm") or {}
    mode = (f"Gemini on ({l.get('model')}): {l.get('calls', 0)} calls, {l.get('cache_hits', 0)} cache hits, {l.get('errors', 0)} errors"
            if l.get("backend") == "gemini" else "Gemini off: deterministic checks only")
    summary = (f"**{len(state['decisions'])} decisions across {len(invoices)} invoices.** {mode}. "
               f"Context sent per risk check is about {tok['reduction_pct']}% smaller than passing the full history (estimate). "
               "All data is synthetic.")
    choices = gr.update(choices=invoices, value=inv)
    out = (summary, choices, _frame(site / "index.html"), _frame(site / "explain" / f"{inv}.html", 1000), _frame(site / "audit.html"))
    shutil.rmtree(tmp, ignore_errors=True)
    return out


def show_invoice(user_key: str, invoice: str):
    tmp = Path(tempfile.mkdtemp(prefix="paper-trail-"))
    key = (user_key or "").strip()
    llm = GeminiLLM(key, cache_path=tmp / "cache.json") if key else NullLLM()
    store = LocalStore()
    run(store, "demo", runs_dir=tmp / "runs", llm=llm)
    site = build_site(store, "demo", runs_dir=tmp / "runs", out_dir=tmp / "site", llm=llm if key else None)
    page = site / "explain" / f"{invoice}.html"
    out = _frame(page, 1000) if page.exists() else "<p>Unknown invoice.</p>"
    shutil.rmtree(tmp, ignore_errors=True)
    return out


with gr.Blocks(title="Paper Trail") as demo:
    gr.Markdown(INTRO)
    with gr.Row():
        key_box = gr.Textbox(label="Optional: your own Gemini API key (free tier)", type="password",
                             placeholder="leave empty for the offline demo", scale=3)
        go = gr.Button("Run the demo", variant="primary", scale=1)
    summary = gr.Markdown()
    pick = gr.Dropdown(label="Explain one invoice", choices=[], value=None)
    with gr.Tabs():
        with gr.Tab("Decisions"):
            decisions = gr.HTML()
        with gr.Tab("Why did the agent do that?"):
            explain = gr.HTML()
        with gr.Tab("Audit report"):
            audit = gr.HTML()
    go.click(run_demo, [key_box, pick], [summary, pick, decisions, explain, audit])
    pick.change(show_invoice, [key_box, pick], explain)
    demo.load(run_demo, [key_box, pick], [summary, pick, decisions, explain, audit])
    gr.Markdown("Code and README: [github.com/sudheervallandas/paper-trail](https://github.com/sudheervallandas/paper-trail). MIT license. By Sudheer Kumar Vallandas.")

if __name__ == "__main__":
    demo.launch()
