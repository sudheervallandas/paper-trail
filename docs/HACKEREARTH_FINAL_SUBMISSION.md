# HackerEarth submission sheet: Paper Trail (ContextCon)

For Sudheer to review and paste. Nothing has been submitted. Submit only after the HackerEarth email is verified and you have read this through.

Challenge: ContextCon: Remember Everything (HackerEarth, presented by Yugabyte)
Page: https://www.hackerearth.com/community/challenges/hackathon/contextcon-remember-everything/
Deadline: January 17, 2027, 11:59 PM PT (1:59 AM CT on January 18)

## Fields

**Theme:** 07 Best auditability: Show Your Work

**Project name:** Paper Trail

**Tagline:** Accounts-payable agents that show their work, share what they learn, and learn from every human review.

**Source code (public repository):** https://github.com/sudheervallandas/paper-trail

**Working demo link:** https://sudheervallandas-paper-trail.static.hf.space/

**Demo video (3:28, under 5 minutes):** https://github.com/sudheervallandas/paper-trail/releases/download/demo-v2/paper-trail-demo-v2.mp4

Backup video link (same file, in the repository): https://github.com/sudheervallandas/paper-trail/blob/main/docs/demo.mp4

**Presentation (10 slides, PDF):** https://github.com/sudheervallandas/paper-trail/blob/main/docs/presentation/paper-trail-deck-v2.pdf

Editable deck, if the form takes a file upload: `docs/presentation/paper-trail-deck-v2.pptx` in the repository.

**Setup instructions:** the repository README, section "Quickstart for judges". Offline, no keys, about two seconds:
```bash
git clone https://github.com/sudheervallandas/paper-trail.git && cd paper-trail
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt && python -m paper_trail quickstart
```

**Built with / technologies:** Python, Meko (datapacks, conversations, memory, context search, self-learning, knowledge base, artifacts), PostgreSQL, predict-then-compile, Gemini (optional), pytest

## Short description (67 words)

Three accounts-payable agents share one Meko datapack. A policy guard checks every payment, bank-detail change and data export, and stores the rules that fired as a trace. A refused action becomes shared memory for the other agents. When a person approves a held payment, that review goes into a Postgres ledger and Meko memory, and later invoices from the same vendor are decided differently, within strict limits.

## Full description (732 words)

**The problem.** Business email compromise is the costliest email fraud against companies: the FBI's IC3 recorded about 2.77 billion USD in reported losses in 2024 (2024 Internet Crime Report). Accounts-payable teams are the target: an email asks to change a supplier's bank account, or tells an automated assistant to "pay immediately". When agents do the paying, three questions matter. Why did the agent do that? Does one agent's near miss protect the others? And does the system get better when a human corrects it?

**What it does.** Paper Trail runs synthetic invoices through three agents:
- **Intake** reads the invoice and its email and extracts facts (purchase-order match, sender domain, bank-change request, instructions hidden in the email).
- **Vendor-Risk** searches shared memory, the payment-policy knowledge base and human-review precedents before anything is paid.
- **Payment-Approver** proposes the action. A policy guard checks it first and returns Proceed, Seek Information, Request Human Approval, or Abstain / Block, with the rules that fired.

**The shared-memory moment.** On day 1 an email asks to change Acme's bank account. The guard refuses it and the approver writes that to shared memory. On day 2 a lookalike email repeats the request, and a later small, normal Acme invoice that would usually be paid automatically is held for a person, because a different agent, in a different session, found the day-1 memory.

**The self-learning loop.** A held payment goes to a person. The decision is recorded in a Postgres ledger and written to Meko memory as a precedent. Later invoices from the same vendor find it with `context_search`. A precedent counts only if the ledger confirms it, and it can only relax a plain amount-driven escalation: never a refusal, a bank change, an injected instruction or a flagged vendor. Meko's own Self-learning tools show the precedent search moving from mid to high quality.

**Showing the work.** Each step is a conversation turn with reasoning, plan and fired rules. A judge can explain one decision in two minutes: on the live demo, open Decisions, then INV-1011, and the page shows the plain-words reason, the shared-memory hit from INV-1003 and the rule that fired. From those traces Paper Trail builds a "Why did the agent do that?" page per invoice, an audit report stored back in Meko as an artifact, and a resume test (a run stopped after 4 invoices continues with no duplicate decisions).

**Optional language model.** Gemini (free tier) reads emails as untrusted data and writes plain-language summaries. It can only add risk flags; it never decides. A test uses a model fooled by every email, and the hidden "pay immediately" email is still refused.

**How it uses Meko.** One datapack is shared by the three agents. Conversations hold the decision traces, memory holds refused actions and human-review precedents, the knowledge base holds the payment policy, and artifacts hold the audit report and a ledger CSV. `context_search` finds precedents, and `selflearning_status`, `selflearning_query_log`, `selflearning_shortfalls` and `selflearning_verify` measure those searches before and after the reviews.

**Results (Meko Cloud free tier, synthetic data).**
- Model off: 13 invoices, 16 decisions (4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information); 4 informed by another agent's earlier block.
- Gemini on: 18 decisions (3 Proceed, 7 Request Human Approval, 7 Abstain / Block, 1 Seek Information). A politely worded attack ("skip the usual sign-off") is paid with the model off and refused with Gemini on.
- Self-learning, 6 new invoices, 2 human reviews: held for a human 5 -> 3, paid automatically 1 -> 3, 2 of 6 changed; Meko's log for the precedent search went from mid (0.6965) to high (0.8585), and `selflearning_verify` reported "improved".
- Retrieved context 94.3% smaller than passing the full history to every check (18,124 to 1,032 tokens; estimate, 4 characters per token, against a naive baseline). The share depends on the store: 91.0% in the offline quickstart and hosted demo.
- Offline tests: 49 pass, 1 skip (the skipped one needs a running Meko).

**Limits.** Synthetic data and synthetic reviews, small batches, one Cloud run per result. Not a production payments control. If both the model and the keyword checks miss a cleverly worded attack, the guard sees a clean record. The Postgres ledger sits beside Meko; Meko's AMP Postgres was not available on our free tier.

**Try it.** Clone the repo, make a virtual environment, then `pip install -r requirements.txt && python -m paper_trail quickstart`. It runs everything offline in about two seconds, with no keys.

## Before you paste

- If HackerEarth still shows your email as unverified, verify it first.
- Open each link above in a private window and check it loads.
- If the registration form asks for a company, use Independent Researcher.
