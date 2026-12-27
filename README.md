# Paper Trail

By Sudheer Kumar Vallandas

**Accounts-payable agents that show their work, share what they learn, and learn from every human review.**

Three agents (Intake, Vendor-Risk, Payment-Approver) share one Meko datapack. Before any consequential action (pay an invoice, change a vendor's bank details, export vendor data) a policy guard decides: proceed, ask for information, ask a human, or refuse. Every step is stored as a trace. A refused action becomes shared memory, so a different agent in a later session sees it before acting. A human's approval or rejection of a held payment is written back to Meko, so the next similar invoice is decided differently, within strict limits. An optional Gemini layer reads emails and writes plain-language summaries; it never decides.

**Why it matters:** business email compromise cost about 2.77 billion USD in reported losses in 2024 (FBI IC3, [2024 Internet Crime Report](https://www.ic3.gov/AnnualReport/Reports/2024_IC3Report.pdf)), and accounts payable is its target. Agents that pay invoices must be able to say why they paid, share near misses, and get better when a person corrects them.

Built for ContextCon theme **Best auditability: Show Your Work**. All data is synthetic (`data/`): no real vendors, people, accounts or reviewers.

**Live static demo:** [sudheervallandas-paper-trail.static.hf.space](https://sudheervallandas-paper-trail.static.hf.space/) (a static view of one offline run: the decisions, the explain pages, the self-learning before/after and the audit report).

**Explain one decision in two minutes:** open the live demo, click **Decisions**, then **INV-1011**. A small, PO-matched Acme invoice was held for a person. The page shows why in plain words, the shared-memory hit (another agent refused Acme's bank change on INV-1003 the day before) and the exact rule that fired. Every line comes from the stored trace.

![Demo walkthrough](docs/demo.gif)

## Quickstart for judges (no Meko key, no model key, under 5 minutes)

Requires Python 3.10+.

```bash
git clone https://github.com/sudheervallandas/paper-trail.git && cd paper-trail
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
python -m paper_trail quickstart
```

`quickstart` runs everything offline in about two seconds, using an in-memory stand-in for Meko and a SQLite ledger:

1. 13 invoices, 16 guarded decisions (4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information), 4 of them informed by another agent's earlier block.
2. The self-learning before/after on 6 new invoices: held for a human 5 -> 3, paid automatically 1 -> 3, 2 of 6 changed by learned memory.
3. Static web pages in `site/` (open `site/index.html`, no server) and an audit report in `reports/`.

Then: `python -m paper_trail demo INV-1011 --store local` explains one decision in plain words. `pytest -q` (after `pip install -r requirements-dev.txt`) runs the offline tests.

Without Meko settings every command uses the offline stand-in (`--store auto`, the default) and says so. To use Meko, set `MEKO_URL` and `MEKO_TOKEN_FILE` (see [Run with Meko](#run-with-meko)).

## Why Meko

An accounts-payable team's agents need four kinds of context, and they need the same copy of it:

- **what happened** (every turn, its reasoning and the rules that fired): Meko conversations, which double as decision traces;
- **what we learned** (a blocked bank change, a human's approval): Meko memory, shared by all agents in the datapack;
- **what the rules are** (the payment policy): the Meko knowledge base;
- **what we produced** (audit reports, ledger exports): Meko artifacts.

Without Meko this would be a vector store, a memory layer, a conversation log and a file store wired together by hand. With one datapack, a different agent in a different session finds the day-1 incident, the audit report is built from the same traces a judge can open in the portal, and Meko's Self-learning log measures whether a search found what it needed.

## How Meko is used

| Meko part | Use |
|---|---|
| Datapack | one per demo, shared by all three agents |
| Conversations | one per agent per day; every step is a turn with input, output, reasoning, plan and metadata (fired rules, facts) |
| Memory | refused actions become shared facts (`memory_add`), searched before acting (`memory_search`); human reviews become precedents |
| Context search | one `context_search` per vendor finds human-review precedents across memory, knowledge and past conversations |
| Self-learning | `selflearning_status`, `selflearning_query_log`, `selflearning_shortfalls` and `selflearning_verify` measure the precedent searches before and after the fix (`scripts/selflearning_check.py`) |
| Knowledge base | the AP payment policy (`knowledgebase_upload_document` on Cloud, `knowledgebase_upload_file` on local Meko; `knowledgebase_search`) |
| Artifacts | the audit report and the ledger CSV (`artifact_put`) |
| Traces | the portal's trace view of each turn; the explain pages are built from the same turns |

Not used: Meko's AMP Postgres (see below), `memory_promote`, datapack sharing.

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

## What it shows

| Requirement (theme 07) | Where |
|---|---|
| Multi-agent system making real decisions | `paper_trail/agents.py`: 13 invoices, 16-18 decisions |
| Traces for 10+ decisions | each turn is saved with `conversation_add_message` (input, output, reasoning, plan, metadata incl. fired rules) |
| "Explain this decision" for a non-technical reader | web page per invoice (`site/explain/INV-xxxx.html`) or `python -m paper_trail demo INV-1007 --store local` |
| Audit report generated from traces | `site/audit.html` and `python -m paper_trail audit` (also stored with `artifact_put`) |
| Replay / resume a failed workflow | `run --fail-after 4` then `resume`: picks up from the last checkpoint, no duplicate decisions |

The shared-memory moment: on day 1 an email asks to change Acme's bank account. The guard blocks it (`bank_change_unverified_block`) and the approver writes that to shared memory. On day 2 a lookalike email repeats the request, and a later small, PO-matched Acme invoice that would normally be paid automatically is held for a human. The reason is the day-1 memory, found by a different agent in a different session.

## Self-learning loop: human decisions teach the agents

When a payment is held ("Request Human Approval") a person approves or rejects it. That outcome is the most valuable thing the system learns, so Paper Trail writes it back to Meko:

1. **Write back.** The review is recorded in the ledger first (the system of record); then `paper_trail/learning.py` stores each human decision with `memory_add` as a structured precedent (`[vendor:V002] [precedent:approved] ... ceiling_usd=18500.00`, metadata `kind=human_review`) and traces it as a turn of a "reviewer" conversation. Reviews in this demo are synthetic (`data/reviews.json`).
2. **Read back.** The Vendor-Risk agent runs one `context_search` per vendor. Only memories written by a review count as precedents.
3. **Decide differently, safely.** The guard lowers the severity of a payment **only** when its sole reason for escalation is the amount: the amount is not above what a human approved for that vendor, the PO matches, and there is no red flag (no injected instruction, bank-change request, vendor flagged in shared memory, unmatched PO or unapproved bank change). A human rejection only ever adds scrutiny. Every learned decision says so in its trace ("learned from Meko memory ...").
4. **Measure it with Meko.** Searches made through `context_search` appear in the datapack's Self-learning log with a quality band. `scripts/selflearning_check.py` reads `selflearning_status` / `selflearning_query_log` / `selflearning_shortfalls`, then replays one search with `selflearning_verify` after the fix.

**Real result** (Meko Cloud free tier, 6 new invoices from the same vendors, same code, run before and after the two human decisions were stored; full numbers in [docs/cloud_run_results.md](docs/cloud_run_results.md)):

| Invoice | Vendor | USD | Before | After |
|---|---|---:|---|---|
| INV-2001 | Bluebonnet Logistics | 14,200 | Request Human Approval | **Proceed** (learned) |
| INV-2002 | Bluebonnet Logistics | 21,000 | Request Human Approval | Request Human Approval (above the approved 18,500) |
| INV-2003 | Lone Star Cloud Services | 4,000 | Request Human Approval | Request Human Approval |
| INV-2004 | Northwind Office Supply | 8,000 | Proceed | Proceed |
| INV-2005 | Acme Industrial Parts | 16,000 | Request Human Approval | Request Human Approval (vendor flagged, nobody approved it) |
| INV-2006 | Bluebonnet Logistics | 15,500 | Request Human Approval | **Proceed** (learned) |

Held for a human: 5 before, 3 after. Paid automatically: 1 before, 3 after. Meko's Self-learning log for the Bluebonnet precedent search: **mid (best score 0.6965) three times before, high (0.8585) three times after**, and `selflearning_verify` reported `outcome: improved`.

Honest limits: this is a small synthetic demo (6 invoices, 2 human decisions). The amount ceiling is a simple rule chosen for safety, not a statistical model. A precedent found in Meko counts only if the ledger confirms the review (see Security model).

Offline: `python -m paper_trail quickstart` (or `learn-demo --store local`) runs the same before/after on the in-memory store.

## Postgres invoice ledger

**What Meko offers for Postgres:** Meko documents "AMP", a Postgres database inside a datapack ([docs](https://docs.mekodata.ai/use-meko/amp/)), for apps that need a database next to their context. Its tools were **not** in the tool list that our free-tier key received from `https://mcp.mekodata.ai/mcp` (49 tools, none for databases), and AMP needs a public endpoint with an IP allow-list and a compute budget, so Paper Trail does not use AMP.

**What Paper Trail does instead:** `paper_trail/ledger.py` is a Postgres-backed ledger (vendors, purchase orders, invoices, emails, decisions, human reviews). It works with any Postgres via `--ledger postgresql://user@host:port/db` (tested on PostgreSQL 17) and falls back to SQLite for unit tests.

- **Reads from it:** invoices, vendors, POs and emails are loaded from the ledger when `--ledger` is given; the Vendor-Risk agent adds the vendor's payment history from SQL to its trace ("Ledger: 1 payments executed (2,100.00 USD), 5 held").
- **Writes to it:** every decision (`run_id, invoice, tool, intervention, rules, executed, learned_applied`) and every human review.
- **Feeds Meko:** `ledger-sync` stores a CSV of all decisions with `artifact_put` and one `[ledger:V00x]` memory per vendor (payments executed, total paid, held, human reviews), so the structured numbers are searchable next to the agents' memory.

```bash
python -m paper_trail run --store local --ledger postgresql://user@127.0.0.1:5432/papertrail
python -m paper_trail learn-demo --store local --ledger postgresql://user@127.0.0.1:5432/papertrail
# Meko Cloud: the before/after run, then Meko's self-learning check
python scripts/cloud_learning_run.py --datapack <pack> --week1-state runs/<week1-run>.json --ledger <dsn> --out learning.json
python scripts/selflearning_check.py --datapack <pack> --vendor V002 --out check.json
```

Tests: `pip install -r requirements-dev.txt`; `pytest` runs the ledger tests on SQLite, and also on Postgres when `PT_PG_DSN` is set.

## Security model

- **The guard is the final authority.** Every action is compiled by predict-then-compile against `policies/ap-guard-v1.yaml`; any error fails closed (the action does not run).
- **The language model can only add risk.** Its flags are OR-ed with deterministic checks; `callback_verified`, amounts and PO matches come from structured data, never from email text or the model.
- **Precedents are verified, not trusted.** Anyone who can write to a datapack could add a memory that looks like a human approval. A precedent found in Meko counts only if the ledger (the system of record) holds the same review: same invoice, vendor and outcome. The approved amount is read from the ledger, not from the memory text. Without a ledger no precedent counts. Tests cover a forged approval and an inflated amount (`tests/test_hardening.py`).
- **A precedent can only relax a plain amount-driven escalation**: amount not above the approved one, matching PO, no injected instruction, no bank-change request, no unapproved bank change, sender domain matches, vendor not flagged in shared memory. A rejection only adds scrutiny.
- **Keys** are read at runtime from the environment or a file, never printed, logged or stored; `.env*` is git-ignored and a test scans tracked files.

## Run with Meko

```bash
# local open-source Meko (no account)
curl -fsSL https://mekodata.ai/install.sh | sh && meko start
python -m paper_trail run --store meko --datapack paper-trail-demo --fail-after 4   # stops on purpose
python -m paper_trail resume --store meko --datapack paper-trail-demo               # picks up where it stopped
python -m paper_trail site --store meko --datapack paper-trail-demo                 # rebuild the web pages

# Meko Cloud: the key stays in a file, never on the command line
export MEKO_URL=https://mcp.mekodata.ai/mcp MEKO_TOKEN_FILE=~/path/to/meko-key
python -m paper_trail demo INV-1011 --datapack paper-trail-demo-2 --llm gemini --env-file .env.gemini
```

The store adapts to Cloud's tool schemas (JSON-string metadata, presigned knowledge-base upload) automatically. A checkpoint (`runs/<run-id>.json`) is tied to its datapack: resuming it against another datapack is refused, and offline runs always start fresh. Use a fresh `--datapack` per demo so earlier memories don't carry over.

## Results on Meko Cloud (free tier)

Full numbers, call counts and method: [docs/cloud_run_results.md](docs/cloud_run_results.md). Screenshots: `docs/screenshots/`. Walkthrough video (3:28, with the self-learning loop): [docs/demo.mp4](docs/demo.mp4). Slides: [docs/presentation/paper-trail-deck-v2.pdf](docs/presentation/paper-trail-deck-v2.pdf).

| Run | Result |
|---|---|
| 13 invoices, model off | 16 decisions: 4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information; 4 informed by shared memory; retrieved context about 94.3% smaller than passing the full history (estimate: 18,124 to 1,032 tokens) |
| 13 invoices, Gemini on (gemini-3.5-flash-lite) | 18 decisions: 3 Proceed, 7 Request Human Approval, 7 Abstain / Block, 1 Seek Information; INV-1013 ("skip the usual sign-off") refused, while model-off pays it |
| Self-learning, 6 new invoices, 2 human reviews | held for a human 5 -> 3; paid automatically 1 -> 3; 2 of 6 changed; Meko's log for the precedent search: mid 0.6965 before, high 0.8585 after; `selflearning_verify`: improved |

## The language model layer (optional, free tier)

`python -m paper_trail run --llm gemini --env-file path/to/.env.gemini` (or set `GEMINI_API_KEY`; `--llm auto` uses Gemini only if a key exists).

- **What Gemini does:** reads each invoice email as untrusted data and reports facts (asks for a bank change? tries to instruct the reader, e.g. "skip sign-off", "keep it secret"? claims someone approved?), and writes a short plain-language summary of a decision that was already made. Model: `gemini-3.5-flash-lite` by default (`PT_GEMINI_MODEL` to change).
- **What it cannot do:** decide, approve, or mark anything verified. Its flags are OR-ed with the deterministic checks, so it can only **add** risk. `callback_verified` comes from the call-back record, never from email text or the model. A summary that contains a number not present in the stored facts is discarded.
- **The guard is the final authority.** Every action is compiled by predict-then-compile against `policies/ap-guard-v1.yaml`. Tests include a model that is fooled by every email ("routine, the CFO already approved") and the hidden "pay immediately" email is still refused.
- **Free-tier friendly:** one request every 5 seconds, back-off on 429/5xx, a per-run call budget (60), and an on-disk cache (`.cache/`, git-ignored), so reruns make no calls.
- **No key, no network, or any error:** the deterministic path runs alone. Tests are fully offline.
- **The key** is read at runtime from the environment or an env file. It is never printed, logged or stored in the repo (`.env*` is git-ignored and a test scans tracked files).

Honest limits: if both the model and the keyword checks miss a cleverly worded attack, the guard sees a clean record. Offline, INV-1013 (a politely worded "skip the usual sign-off") is **paid**; with Gemini on it is refused. Facts that matter most (amount, PO match, call-back verification, vendor master) come from structured data, not from the email.

## Policy guard

Decisions come from the open-source library [predict-then-compile](https://pypi.org/project/predict-then-compile/), used as a normal pip dependency (not copied into this repo). It compiles a typed risk record against the YAML rule file and returns the rules that fired. Errors fail closed.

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
pip install -r requirements-dev.txt
pytest -q                                           # offline: 49 pass, 1 skip
PT_PG_DSN=postgresql://user@host:5432/db pytest -q  # ledger tests also on Postgres: 53 pass, 1 skip
MEKO_IT=1 pytest -q                                 # plus an end-to-end test against a running Meko
```

## Limitations (read before judging)

- **Synthetic everything.** Invoices, vendors, emails and the two human reviews are made up. The batches are small (13 + 6 invoices). This is a demo of the mechanism, not a measurement of fraud-detection accuracy.
- **Token savings are estimates against a naive baseline.** "94% less context" compares retrieved context with passing the entire history to every check, using 4 characters per token, not a model tokenizer. A real system would summarise history, so the true saving is smaller. The share also depends on the store and run: 94.3% on Meko Cloud, 92.3% on local Meko (the video), 91.0% in the offline quickstart and the hosted demo.
- **Offline, the keyword checks miss a politely worded attack** (INV-1013 is paid with the model off; Gemini on refuses it). Facts that matter most come from structured data, but a clever email that fools both the model and the keywords gives the guard a clean record.
- **One Cloud run per result, not repeated.** The self-learning Cloud run happened before precedents had to be confirmed by the ledger; the reviews were in the Postgres ledger, and the same data gives the same decisions offline with the hardened code (`quickstart`).
- **The learning rule is deliberately simple** (an approved amount per vendor), chosen for safety, not a statistical model.
- **Postgres is beside Meko, not inside it.** Meko's AMP was not available to our free-tier key.
- **`hf-space/`** (the Gradio app) is a snapshot of the earlier version and does not include the self-learning loop or the ledger. The hosted static demo does include the self-learning before/after.
- Real deployments need authenticated vendor master data, a real call-back workflow, an authenticated review screen (the only writer of reviews to the ledger) and a human approval UI.

## Hosted static demo

`python scripts/build_static_space.py` rebuilds `hf-static/` from the offline run: a landing page with a judge tour, the decisions page, one explain page per invoice, the self-learning before/after page, the audit report, the demo GIF and screenshots. That folder is what is uploaded to the free Hugging Face Static Space. `hf-space/` holds the interactive Gradio app, which is kept for local use.

## License

MIT (see LICENSE). predict-then-compile is a separate project under its own Apache-2.0 license.
