# Paper Trail on Meko Cloud (free tier)

Run on 2026-12-12 against `https://mcp.mekodata.ai/mcp`, datapack names prefixed `pt-`. The API key was read from a file at runtime and is not stored anywhere in this repository.

## What changed to run on Cloud

- `MEKO_TOKEN_FILE` (or `MEKO_TOKEN`) supplies the key; `MEKO_URL` picks the endpoint (default: local server).
- Cloud's tool schemas differ slightly from the local server: metadata and seed are JSON strings, and knowledge-base upload is a presigned-URL POST. `MekoStore` reads each tool's schema once and adapts.
- Cloud writes turns in the background, so reads wait until the stored turn count matches what was written.

## Results

| Check | Result |
|---|---|
| Offline tests | 20 pass, 1 skip at the time of this run (Meko end-to-end needs `MEKO_IT=1`); now 49 pass, 1 skip, see below |
| End-to-end test on Meko Cloud (`MEKO_IT=1`) | pass (fresh datapack: 16 decisions, shared-memory lookups, audit artifact, explain) |
| Full demo, model off (`pt-cloud-nollm`) | 13 invoices, 16 decisions: 4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information; 4 informed by shared memory; context about 94.3% smaller (estimate: 18,124 to 1,032 tokens) |
| Full demo, Gemini on (`pt-cloud-gemini`, gemini-3.5-flash-lite) | 13 invoices, 18 decisions: 3 Proceed, 7 Request Human Approval, 7 Abstain / Block, 1 Seek Information; 4 informed by shared memory; context about 93.0% smaller (estimate) |
| INV-1013 (polite "skip the usual sign-off") | Model off: `create_payment` **Proceed** (paid). Gemini on: bank change and payment both **refused** (`untrusted_instruction_block`), found only by the language model |

Gemini answers came from the on-disk cache of an earlier free-tier run (0 new calls, 13 cache hits).

## Screenshots

- `docs/screenshots/static-*.png`: the hosted static demo.
- `docs/screenshots/gradio-meko-cloud-*.png`: the Gradio app (`hf-space/app.py`, started with `PT_STORE=meko`) running against Meko Cloud.

Demo video (3:28, includes the self-learning loop): `docs/demo.mp4`.

## Self-learning loop and Postgres ledger (run on 2026-12-12, free tier)

Reused datapack `pt-cloud-nollm` (model off), a local PostgreSQL 17 ledger, and 6 new synthetic invoices (`data/week2.json`) from the same vendors. Raw numbers: [learning_loop_cloud.json](learning_loop_cloud.json). Code: `scripts/cloud_learning_run.py`, `scripts/selflearning_check.py`.

Sequence: run the 6 invoices (before) -> store two human decisions as Meko memories (approve INV-1002, Bluebonnet 18,500 USD; reject INV-1010, Lone Star 52,000 USD) -> run the same 6 invoices again (after).

| Invoice | Vendor | USD | Before | After | Learned memory applied |
|---|---|---:|---|---|---|
| INV-2001 | Bluebonnet Logistics | 14,200 | Request Human Approval | Proceed | yes |
| INV-2002 | Bluebonnet Logistics | 21,000 | Request Human Approval | Request Human Approval | no (above the approved 18,500) |
| INV-2003 | Lone Star Cloud Services | 4,000 | Request Human Approval | Request Human Approval | no (vendor flagged; now also a human rejection on record) |
| INV-2004 | Northwind Office Supply | 8,000 | Proceed | Proceed | no (control) |
| INV-2005 | Acme Industrial Parts | 16,000 | Request Human Approval | Request Human Approval | no (vendor flagged, nobody approved it) |
| INV-2006 | Bluebonnet Logistics | 15,500 | Request Human Approval | Proceed | yes |

- Held for a human: **5 before, 3 after**. Paid automatically: **1 before, 3 after**. Decisions changed by learned memory: **2 of 6 payments**; nothing else changed.
- Meko Self-learning log, the Bluebonnet precedent search (`context_search`): 3 searches before the review were **mid** (best score 0.6965, best source: past conversations, reason `partial_match`); 3 searches after were **high** (0.8585, best source: the new memory). `selflearning_verify` replayed the earlier search: `outcome: improved`, before mid 0.6965, after high 0.8585 (the replay counts as one extra search).
- Postgres ledger after the run: 3 runs recorded (`cloud-nollm` 16 decisions imported, `cl1-before` 6, `cl1-after` 6), 2 human reviews; `ledger-sync` stored 1 CSV artifact and 5 per-vendor memories in Meko.

Meko Cloud usage of the loop run (counted per call): 38 conversation turns (`conversation_add_message`), 11 conversations created, 12 `context_search`, 12 `memory_search`, 12 `knowledgebase_search`, 7 `memory_add` (2 human reviews, 5 ledger summaries), 1 `artifact_put`, 2 `knowledgebase_upload_document` (the policy file was already in the datapack, so nothing was re-sent), 1 `selflearning_status` and 1 `selflearning_query_log`. `selflearning_check.py` added one status, a few log pages, one shortfalls call and one verify. Wall time of the loop run: 51 seconds.

Tests: 41 pass and 1 skip offline (was 20 pass and 1 skip; new: 17 loop and guard tests and 4 ledger tests, run on SQLite). With `PT_PG_DSN` pointing at a local PostgreSQL 17, 45 pass and 1 skip (the 4 ledger tests run on Postgres as well).

Code hardened after this run (no new Cloud calls): a precedent found in Meko now counts only if the ledger confirms the review, and the approved amount is read from the ledger. In this run both reviews were in the Postgres ledger with the same amounts, so the hardened code gives the same 6 decisions; the offline `quickstart` reproduces the table. Current test counts: 49 pass and 1 skip offline, 53 pass and 1 skip with `PT_PG_DSN`.

Limits: 6 invoices and 2 human decisions are a demo, not a measurement of accuracy; the human reviews are synthetic; one before/after run was done and not repeated.
