# Paper Trail

By Sudheer Kumar Vallandas

**Accounts-payable agents that can show their work, and that learn from each other's near misses.**

Three agents (Intake, Vendor-Risk, Payment-Approver) share one Meko datapack. Before any consequential action (pay an invoice, change a vendor's bank details, export vendor data) a policy guard decides: proceed, ask for information, ask a human, or refuse. The decision is stored as a trace. When an action is refused, the reason becomes shared memory, so the next agent, in the next session, sees it before acting. An optional Gemini layer reads the emails and writes plain-language summaries, but it never makes a decision.

Built for the ContextCon theme **Best auditability: Show Your Work**, with shared memory at its core.

All data is synthetic (`data/`). No real vendors, people or accounts.

**Live static demo:** [https://sudheervallandas-paper-trail.static.hf.space/](https://sudheervallandas-paper-trail.static.hf.space/) (a static view of one offline run; the full interactive app runs locally, see below).

![Demo walkthrough](docs/demo.gif)

![Decisions](docs/screenshots/decisions.png)

## Architecture

```mermaid
flowchart LR
  E[Invoice + email<br/>synthetic] --> I[Intake agent<br/>keyword checks + optional Gemini read]
  I --> V[Vendor-Risk agent<br/>searches shared memory + policy knowledge]
  V --> A[Payment-Approver agent<br/>proposes action]
  A --> G{Policy guard<br/>predict-then-compile<br/>YAML policy}
  G -->|Proceed| X[Action runs]
  G -->|Seek info / Human approval / Block| H[Held, shown with rules fired]
  H -->|blocked| M[(Meko shared memory)]
  M --> V
  I & V & A -->|every turn, reasoning, fired rules| T[(Meko conversations = traces)]
  T --> P[Explain pages + audit report<br/>static HTML]
  T --> R[Audit report stored as Meko artifact]
```

- **Agents** (`paper_trail/agents.py`) are deterministic and reproducible. Each writes its turns to the shared context.
- **Context layer** (`paper_trail/context.py`): `MekoStore` talks to Meko over MCP (local open-source Meko or Meko Cloud); `LocalStore` is an in-memory stand-in for tests and demos without Meko.
- **Guard** (`paper_trail/guard.py`): builds a typed risk record from structured facts, then compiles it with the policy file `policies/ap-guard-v1.yaml`. Any error fails closed (the action does not run).
- **Language model** (`paper_trail/llm.py`, optional): reads emails as untrusted data and writes summaries. It can only add risk flags; it never decides.
- **Outputs**: `explain.py`, `audit.py`, `site.py` (static pages). `pipeline.py` checkpoints after each invoice so a failed run can resume.

## Setup

Requires Python 3.10+.

```bash
git clone https://github.com/sudheervallandas/paper-trail.git
cd paper-trail
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
```

## What it shows

| Requirement (theme 07) | Where |
|---|---|
| Multi-agent system making real decisions | `paper_trail/agents.py`: 13 invoices, 16-18 decisions |
| Traces for 10+ decisions | each turn is saved with `conversation_add_message` (input, output, reasoning, plan, metadata incl. fired rules) |
| "Explain this decision" for a non-technical reader | web page per invoice (`site/explain/INV-xxxx.html`) or `python -m paper_trail explain INV-1007` |
| Audit report generated from traces | `site/audit.html` and `python -m paper_trail audit` (also stored with `artifact_put`) |
| Replay / resume a failed workflow | `run --fail-after 4` then `resume`: picks up from the last checkpoint, no duplicate decisions |

The shared-memory moment: on day 1 an email asks to change Acme's bank account. The guard blocks it (`bank_change_unverified_block`) and the approver writes that to shared memory. On day 2 a lookalike email repeats the request, and a later small, PO-matched Acme invoice that would normally be paid automatically is held for a human. The reason is the day-1 memory, found by a different agent in a different session.

## The language model layer (optional, free tier)

`python -m paper_trail run --llm gemini --env-file path/to/.env.gemini` (or set `GEMINI_API_KEY`; `--llm auto` uses Gemini only if a key exists).

- **What Gemini does:** reads each invoice email as untrusted data and reports facts (asks for a bank change? tries to instruct the reader, e.g. "skip sign-off", "keep it secret"? claims someone approved?), and writes a short plain-language summary of a decision that was already made. Model: `gemini-3.5-flash-lite` by default (`PT_GEMINI_MODEL` to change).
- **What it cannot do:** decide, approve, or mark anything verified. Its flags are OR-ed with the deterministic checks, so it can only **add** risk. `callback_verified` comes from the call-back record, never from email text or the model. A summary that contains a number not present in the stored facts is discarded.
- **The guard is the final authority.** Every action is compiled by predict-then-compile against `policies/ap-guard-v1.yaml`. Tests include a model that is fooled by every email ("routine, the CFO already approved") and the hidden "pay immediately" email is still refused.
- **Free-tier friendly:** one request every 5 seconds, back-off on 429/5xx, a per-run call budget (60), and an on-disk cache (`.cache/`, git-ignored), so reruns make no calls.
- **No key, no network, or any error:** the deterministic path runs alone. Tests are fully offline.
- **The key** is read at runtime from the environment or an env file. It is never printed, logged or stored in the repo (`.env*` is git-ignored and a test scans tracked files).

Honest limits: if both the model and the keyword checks miss a cleverly worded attack, the guard sees a clean record. Offline, INV-1013 (a politely worded "skip the usual sign-off") is **paid**; with Gemini on it is refused. Facts that matter most (amount, PO match, call-back verification, vendor master) come from structured data, not from the email.

## How Meko is used

| Meko part | Use |
|---|---|
| Datapack | one per demo, shared by all three agents |
| Conversations | one per agent per day; every step is a turn with reasoning and plan |
| Memory | refused actions become shared facts (`memory_add`), searched before acting (`memory_search`) |
| Knowledge base | the AP payment policy (`knowledgebase_upload_file`, `knowledgebase_search`) |
| Artifacts | the audit report (`artifact_put`) |
| Traces | the portal's trace view of each turn; the explain pages are built from the same turns |

## Policy guard

Decisions come from the open-source library [predict-then-compile](https://pypi.org/project/predict-then-compile/), used as a normal pip dependency (not copied into this repo). It compiles a typed risk record against the YAML rule file and returns the rules that fired. Errors fail closed.

## Run it

Requires Python 3.10+.

```bash
# offline, in-memory context, no model, no Meko: writes site/ and reports/
python -m paper_trail demo INV-1007 --store local

# with Meko: local open-source Meko (no account) or Meko Cloud
curl -fsSL https://mekodata.ai/install.sh | sh && meko start
python -m paper_trail run --datapack paper-trail-demo --fail-after 4   # stops on purpose
python -m paper_trail resume --datapack paper-trail-demo                # picks up where it stopped
python -m paper_trail demo INV-1011 --datapack paper-trail-demo-2 --llm gemini --env-file .env.gemini
python -m paper_trail site --datapack paper-trail-demo                  # rebuild the web pages
```

Open `site/index.html` in any browser: it is static HTML, no server, no JavaScript. For Meko Cloud set `MEKO_URL=https://mcp.mekodata.ai/mcp` and either `MEKO_TOKEN` or `MEKO_TOKEN_FILE` (path to a file holding your API key, so it never appears in a command line). The store adapts to Cloud's tool schemas (JSON-string metadata, presigned knowledge-base upload) automatically; the key is never printed or logged. Use a fresh `--datapack` name per demo so earlier runs' memories don't carry over.

## Results on Meko Cloud (free tier)

The same code, tests and demo were run against Meko Cloud: see [docs/cloud_run_results.md](docs/cloud_run_results.md). Screenshots are in `docs/screenshots/` and a 2-minute walkthrough video is [docs/demo.mp4](docs/demo.mp4).

## The web pages

| Page | What it shows |
|---|---|
| `index.html` | every decision, the rules that fired, which ones used shared memory |
| `explain/INV-xxxx.html` | the story of one invoice for a non-technical reader, with a plain-words summary |
| `audit.html` | outcomes, context-size estimate, language-model usage, every decision |

Screenshots (rendered headlessly): `docs/screenshots/` and `python scripts/screenshots.py` (dev only: `pip install -r requirements-dev.txt && playwright install chromium`).

![Explain](docs/screenshots/explain-INV-1011.png)

## Tests

```bash
pytest -q                 # offline tests
MEKO_IT=1 pytest -q       # plus an end-to-end test against a running Meko
```

## Measured context size (estimate)

On the 13-invoice batch, the risk checks sent about 900-1,900 tokens of retrieved context in total, against about 18,000-20,600 tokens if each check received the full history and policy: a 90-96% reduction, using a 4-characters-per-token estimate, not a model tokenizer. The exact numbers vary with history length.

## Limits

- Synthetic data, small batch. Not a production payments control.
- The token figures are estimates.
- Real deployments need authenticated vendor master data, a real call-back workflow and a human approval UI.

## License

MIT (see LICENSE). predict-then-compile is a separate project under its own Apache-2.0 license.

## Hosted static demo

`python scripts/build_static_space.py` rebuilds `hf-static/` from the offline run: a landing page with a judge tour, the decisions page, one explain page per invoice, the audit report, the demo GIF and screenshots. That folder is what is uploaded to the free Hugging Face Static Space. `hf-space/` holds the interactive Gradio app, which is kept for local use.
