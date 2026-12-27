# HackerEarth submission draft (for review, NOT submitted)

Status: draft only. Nothing has been submitted. The final paste-ready sheet is [HACKEREARTH_FINAL_SUBMISSION.md](HACKEREARTH_FINAL_SUBMISSION.md).
Theme to select on the form: **07 Best auditability: Show Your Work**.

## Project name
Paper Trail

## Tagline
Accounts-payable agents that show their work, share what they learn, and learn from every human review.

## Short description (about 60 words)
Three accounts-payable agents share one Meko datapack. A policy guard checks every payment, bank-detail change and data export, and stores the rules that fired as a trace. A refused action becomes shared memory for the other agents. A human's approval of a held payment is written back to Meko, verified against a Postgres ledger, and used for later invoices.

## Full description
**The problem.** Business email compromise is the costliest email fraud against companies: the FBI's IC3 recorded about 2.77 billion USD in reported losses in 2024 (2024 Internet Crime Report). Accounts-payable teams are the target: an email asks to change a supplier's bank account, or tells an automated assistant to "pay immediately". When agents do the paying, three questions matter. Why did the agent do that? Does one agent's near miss protect the others? And does the system get better when a human corrects it?

**What it does.** Paper Trail runs synthetic invoices through three agents:
- **Intake** reads the invoice and its email and extracts facts (purchase-order match, sender domain, bank-change request, instructions hidden in the email).
- **Vendor-Risk** searches shared memory, the payment-policy knowledge base and human-review precedents before anything is paid.
- **Payment-Approver** proposes the action. A policy guard checks it first and returns Proceed, Seek Information, Request Human Approval, or Abstain / Block, with the rules that fired.

**The shared-memory moment.** On day 1 an email asks to change Acme's bank account. The guard refuses it and the approver writes that to shared memory. On day 2 a lookalike email repeats the request, and a later small, normal Acme invoice that would usually be paid automatically is held for a person, because a different agent, in a different session, found the day-1 memory.

**The self-learning loop.** A held payment goes to a person. The decision is recorded in a Postgres ledger and written to Meko memory as a precedent. Later invoices from the same vendor find it with `context_search`. A precedent counts only if the ledger confirms it, and it can only relax a plain amount-driven escalation: never a refusal, a bank change, an injected instruction or a flagged vendor. Meko's own Self-learning tools show the precedent search moving from mid to high quality.

**Showing the work.** Each step is a conversation turn with reasoning, plan and fired rules. From those traces Paper Trail builds a "Why did the agent do that?" page per invoice, an audit report stored back in Meko as an artifact, and a resume test (a run stopped after 4 invoices continues with no duplicate decisions).

**Optional language model.** Gemini (free tier) reads emails as untrusted data and writes plain-language summaries. It can only add risk flags; it never decides. A test uses a model fooled by every email, and the hidden "pay immediately" email is still refused.

**Results (Meko Cloud free tier, synthetic data).**
- Model off: 13 invoices, 16 decisions (4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information); 4 informed by another agent's earlier block.
- Gemini on: 18 decisions (3 Proceed, 7 Request Human Approval, 7 Abstain / Block, 1 Seek Information). A politely worded attack ("skip the usual sign-off") is paid with the model off and refused with Gemini on.
- Self-learning, 6 new invoices, 2 human reviews: held for a human 5 -> 3, paid automatically 1 -> 3, 2 of 6 changed; Meko's log for the precedent search went from mid (0.6965) to high (0.8585), and `selflearning_verify` reported "improved".
- Retrieved context about 94% smaller than passing the full history to every check (estimate, 4 characters per token, against a naive baseline).

**Limits.** Synthetic data and synthetic reviews, small batches, one Cloud run per result. Not a production payments control. If both the model and the keyword checks miss a cleverly worded attack, the guard sees a clean record. The Postgres ledger sits beside Meko; Meko's AMP Postgres was not available on our free tier.

## How it uses Meko
| Meko part | How Paper Trail uses it |
|---|---|
| Datapack | One shared workspace for the three agents |
| Conversations | One per agent per day; every step is a turn with input, output, reasoning, plan and metadata (fired rules). These turns are the decision traces |
| Memory | Refused actions become shared facts (`memory_add` / `memory_search`); human reviews become precedents |
| Context search and Self-learning | One `context_search` per vendor for precedents; `selflearning_status`, `selflearning_query_log`, `selflearning_shortfalls` and `selflearning_verify` measure them before and after |
| Knowledge base | The payment policy (`knowledgebase_upload_document`, `knowledgebase_search`) |
| Artifacts | The audit report and the Postgres ledger CSV (`artifact_put`) |
| Postgres | A Postgres ledger is read for invoices and vendor history, records every decision and review, confirms precedents, and feeds Meko a CSV artifact and per-vendor memories |

Runs on local open-source Meko and on Meko Cloud (free tier); portal screenshots are in `docs/screenshots/`.

## Tech stack
- Python 3.10+
- Meko over MCP (datapacks, conversations, memory, context search, self-learning, knowledge base, artifacts)
- PostgreSQL (ledger; SQLite for offline tests)
- predict-then-compile 2.3.0 (open-source policy guard, pip dependency)
- Gemini `gemini-3.5-flash-lite` (optional, free tier), with caching and rate limiting
- Static HTML pages (no server, no JavaScript); pytest

## Demo steps (for judges)
1. Run it yourself in under 5 minutes, no keys: clone the repository, `pip install -r requirements.txt`, `python -m paper_trail quickstart`.
2. Or open the hosted static demo https://sudheervallandas-paper-trail.static.hf.space/ and follow the judge tour, including the Self-learning page.
3. Decisions page: INV-1003 (bank change refused), INV-1005 (hidden "pay immediately" refused), INV-1011 (small invoice held because of shared memory).
4. The quickstart output: the before/after table of the self-learning loop.
5. `docs/cloud_run_results.md`: the Meko Cloud numbers and call counts.

## Links
- Source code (public): https://github.com/sudheervallandas/paper-trail
- Hosted demo: https://sudheervallandas-paper-trail.static.hf.space/
- Demo video (3:28, under 5 minutes): https://github.com/sudheervallandas/paper-trail/releases/download/demo-v2/paper-trail-demo-v2.mp4 (also in the repo as docs/demo.mp4)
- Presentation: https://github.com/sudheervallandas/paper-trail/blob/main/docs/presentation/paper-trail-deck-v2.pdf (10 slides; editable copy: docs/presentation/paper-trail-deck-v2.pptx)
- Setup instructions: repository README, "Quickstart for judges"

## Checklist against the submission requirements
- [x] Recorded demo video under 5 minutes (3:28, includes the self-learning loop)
- [x] Project presentation (docs/presentation/paper-trail-deck-v2.pdf, 10 slides)
- [x] Working demo link (static) and one-command local demo
- [x] Public repository with setup instructions (README, "Quickstart for judges")
- [x] Optional documentation: architecture, Meko usage, measured metrics (README, docs/cloud_run_results.md)

---

# Demo video script (about 3:30)

Screen recording of the browser and a terminal, with voice-over. Name only Meko, Gemini, PostgreSQL and the open-source guard library.

**0:00-0:15 Hook.** "An email asked our accounts-payable agent to change a supplier's bank account. It said no. The next day, a different agent remembered why."

**0:15-0:35 Problem.** Business email compromise: about 2.77 billion USD in reported losses in 2024 (FBI IC3). Agents that pay invoices must show their work, share near misses, and learn from human corrections.

**0:35-1:00 Day 1.** Terminal: `run --fail-after 4` stops on purpose, `resume` continues without repeating work. Decisions page: INV-1003 bank change refused; INV-1005 hidden instruction refused.

**1:00-1:30 Day 2 and shared memory.** INV-1011, a small normal invoice, is held. Show the day-1 memory in the Meko portal, found by Vendor-Risk.

**1:30-2:30 Self-learning.** A person approves held INV-1002 (Bluebonnet, 18,500 USD); the decision goes into the Postgres ledger and Meko memory. Run the 6 new invoices: INV-2001 and INV-2006 now proceed; INV-2002 (21,000, above what was approved) and the flagged vendor's invoice are still held. Show the Self-learning tab: the same search moved from mid to high. Say: "A memory alone can't approve anything: the ledger has to confirm it."

**2:30-3:00 The model, and who decides.** INV-1013: paid with the model off, refused with Gemini on. "Gemini reads and summarises. The guard decides."

**3:00-3:20 Explain and audit.** INV-1011 explain page, then the audit page.

**3:20-3:30 Close.** "Synthetic data, free tier, one command to run. Paper Trail: agents that show their work, and learn from yours."
