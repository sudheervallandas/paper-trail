# HackerEarth submission DRAFT (for review, NOT submitted)

Status: draft only. Nothing has been submitted. Placeholders are marked [PENDING ...].
Theme to select on the form: **07 Best auditability: Show Your Work**.

## Project name
Paper Trail

## Tagline
Accounts-payable agents that can show their work, and that learn from each other's near misses.

## Short description (about 60 words)
Three accounts-payable agents share one Meko datapack. Before any payment, bank-detail change or data export, a policy guard decides and records the rules that fired. When an action is refused, the reason becomes shared memory, so the next agent sees it before acting. Every decision can be explained to a non-technical reader from the stored traces.

## Full description
**The problem.** Accounts-payable teams are a favourite target of business-email fraud: an email asks to change a supplier's bank account, or tells an automated assistant to "pay immediately". When agents do the paying, two questions matter. Why did the agent do that? And does one agent's near miss protect the others?

**What it does.** Paper Trail runs 13 synthetic invoices over two days through three agents:
- **Intake** reads the invoice and its email and extracts facts (purchase-order match, sender domain, bank-change request, instructions hidden in the email).
- **Vendor-Risk** searches the shared memory and the payment-policy knowledge base before anything is paid.
- **Payment-Approver** proposes the action. A policy guard checks it first and returns Proceed, Seek Information, Request Human Approval, or Abstain / Block, with the rules that fired.

**The shared-memory moment.** On day 1 an email asks to change Acme's bank account. The guard refuses it and the approver writes that to shared memory. On day 2 a lookalike email repeats the request, and a later small, normal Acme invoice that would usually be paid automatically is held for a person, because a different agent, in a different session, found the day-1 memory.

**Showing the work.** Each step is saved as a conversation turn with its reasoning, plan and fired rules. From those traces Paper Trail builds:
- a "Why did the agent do that?" page for each invoice, readable top to bottom by a non-technical person;
- an audit report with outcomes, every decision and the rules that fired, stored back in Meko as an artifact;
- a resume test: a run stopped on purpose after 4 invoices continues from its checkpoint with no duplicate decisions.

**Optional language model.** Gemini (free tier) can read the emails as untrusted data and write plain-language summaries. It can only add risk flags; it never decides, approves or marks anything verified. The policy guard is the final authority. A test uses a model that is fooled by every email, and the hidden "pay immediately" email is still refused.

**Results (demo batch, synthetic).**
- 13 invoices, 18 decisions with the model on (16 with it off): 3 Proceed, 7 Request Human Approval, 7 Block, 1 Seek Information.
- 4 decisions were informed by another agent's earlier block.
- About 90-96% less context sent per risk check than passing the full history (estimate at about 4 characters per token).
- One politely worded attack ("skip the usual sign-off") is paid offline but refused when Gemini is on.

**Limits.** Synthetic data, small batch, not a production payments control. If both the model and the keyword checks miss a cleverly worded attack, the guard sees a clean record.

## How it uses Meko
Every agent reads and writes one shared Meko datapack over the MCP endpoint.

| Meko part | How Paper Trail uses it |
|---|---|
| Datapack | One shared workspace for the three agents |
| Conversations | One conversation per agent per day; every step is a turn saved with input, output, reasoning, plan and metadata (including fired rules). These turns are the decision traces the explain pages and audit report are built from |
| Memory | A refused action is written with `memory_add` as a shared fact tagged by vendor; Vendor-Risk searches it with `memory_search` before acting |
| Knowledge base | The accounts-payable payment policy is uploaded (`knowledgebase_upload_file`) and searched (`knowledgebase_search`) |
| Artifacts | The generated audit report is stored with `artifact_put` |
| Traces | The portal's trace view shows each turn; the explain page is built from the same stored turns |
| Self-learning | A human's approval or rejection of a held payment is written back with `memory_add`; later invoices find it with `context_search` and are decided differently (5 payments held before, 3 after, 2 of 6 changed; Meko's Self-learning log moved the same search from mid 0.6965 to high 0.8585 and `selflearning_verify` reported "improved"). A precedent only lowers a plain amount-driven escalation; it never overrides a refusal or any red flag |
| Postgres | A Postgres invoice ledger (PostgreSQL 17) is read for invoices and vendor payment history, receives every decision and review, and feeds Meko a CSV artifact and per-vendor summary memories. Meko's own Postgres feature (AMP) was not available to our free-tier key, so this is a ledger beside Meko, not inside it |

Developed against local open-source Meko. [PENDING: confirm whether a Meko Cloud datapack is used for the demo, and add the portal screenshots.]

## Tech stack
- Python 3.10+
- Meko (shared context: datapacks, conversations, memory, knowledge base, artifacts) over MCP
- predict-then-compile 2.3.0 (open-source policy guard, used as a pip dependency)
- Gemini `gemini-3.5-flash-lite` (optional, free tier), called over plain HTTPS with caching and rate limiting
- Static HTML pages for the explain and audit views (no server, no JavaScript)
- pytest; Gradio for the hosted demo

## Demo steps (for judges)
1. Open the hosted demo https://sudheervallandas-paper-trail.static.hf.space/. It is a static view of one offline run and opens on a short tour for judges.
2. Open the **Decisions** page: find INV-1003 (bank change refused) and INV-1005 (hidden "pay immediately" instruction refused).
3. Pick **INV-1011**: a small, normal invoice held for a person because shared memory shows the vendor's earlier blocked bank change.
4. Open **INV-1013**: in this offline run it is paid, because the politely worded email gets past the keyword checks. With Gemini on in the local app it is refused.
5. Open the **Audit report** page.
6. To run it yourself with Meko, follow the repository README: `python -m paper_trail demo INV-1007 --store local`, or with Meko `run --fail-after 4` then `resume`.

## Links
- Source code (public): https://github.com/sudheervallandas/paper-trail
- Hosted demo: https://sudheervallandas-paper-trail.static.hf.space/
- Demo video (under 5 minutes): [PENDING: video URL]
- Setup instructions: in the repository README

## Checklist against the submission requirements
- [ ] Recorded demo video under 5 minutes
- [ ] Project presentation [PENDING: confirm whether a slide deck is required; the HackerEarth FAQ lists one]
- [ ] Working demo link
- [ ] Public repository with setup instructions
- [ ] Optional documentation: architecture, Meko usage, measured metrics (in the README)

---

# Demo video script (about 2:45)

Screen recording of the browser and a terminal, with voice-over. Name only Meko, Gemini and the open-source guard library.

**0:00-0:15 Hook.** "An email asked our accounts-payable agent to change a supplier's bank account. It said no. A week later, a different agent remembered why."

**0:15-0:35 Problem.** Business-email fraud targets accounts-payable teams. Agents that pay invoices must be able to show their work, and one agent's near miss should protect the others.

**0:35-1:05 Day 1.** Terminal: `run --fail-after 4` stops on purpose, then `resume` continues without repeating work. Open the Decisions page: INV-1003, bank change refused; INV-1005, hidden "pay immediately" instruction refused.

**1:05-1:40 Day 2 and shared memory.** INV-1007 comes from a lookalike domain. INV-1011 is a small, normal invoice held for a person. Show the memory in Meko: the day-1 fact written by the approver and found by Vendor-Risk.

**1:40-2:05 The model, and who decides.** INV-1013 is politely worded. With the model off it is paid; with Gemini on it is refused. Say: "Gemini reads and summarises. The guard decides." Mention the test where the model is fooled and the hidden instruction is still refused.

**2:05-2:35 Explain and audit.** Open the INV-1011 explain page: the plain-words summary, then intake, memory, the rule that fired, the outcome. Open the audit page: outcomes, every decision, about 90-96% less context sent (estimate).

**2:35-2:45 Close.** Repository link, synthetic data, free tier only. "Paper Trail: agents that show their work."
