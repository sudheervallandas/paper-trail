# Paper Trail on Meko Cloud (free tier)

Run on 2026-12-12 against `https://mcp.mekodata.ai/mcp`, datapack names prefixed `pt-`. The API key was read from a file at runtime and is not stored anywhere in this repository.

## What changed to run on Cloud

- `MEKO_TOKEN_FILE` (or `MEKO_TOKEN`) supplies the key; `MEKO_URL` picks the endpoint (default: local server).
- Cloud's tool schemas differ slightly from the local server: metadata and seed are JSON strings, and knowledge-base upload is a presigned-URL POST. `MekoStore` reads each tool's schema once and adapts.
- Cloud writes turns in the background, so reads wait until the stored turn count matches what was written.

## Results

| Check | Result |
|---|---|
| Offline tests | 20 pass, 1 skip (Meko end-to-end needs `MEKO_IT=1`) |
| End-to-end test on Meko Cloud (`MEKO_IT=1`) | pass (fresh datapack: 16 decisions, shared-memory lookups, audit artifact, explain) |
| Full demo, model off (`pt-cloud-nollm`) | 13 invoices, 16 decisions: 4 Proceed, 7 Request Human Approval, 4 Abstain / Block, 1 Seek Information; 4 informed by shared memory; context about 94.3% smaller (estimate: 18,124 to 1,032 tokens) |
| Full demo, Gemini on (`pt-cloud-gemini`, gemini-3.5-flash-lite) | 13 invoices, 18 decisions: 3 Proceed, 7 Request Human Approval, 7 Abstain / Block, 1 Seek Information; 4 informed by shared memory; context about 93.0% smaller (estimate) |
| INV-1013 (polite "skip the usual sign-off") | Model off: `create_payment` **Proceed** (paid). Gemini on: bank change and payment both **refused** (`untrusted_instruction_block`), found only by the language model |

Gemini answers came from the on-disk cache of an earlier free-tier run (0 new calls, 13 cache hits).

## Screenshots

- `docs/screenshots/static-*.png`: the hosted static demo.
- `docs/screenshots/gradio-meko-cloud-*.png`: the Gradio app (`hf-space/app.py`, started with `PT_STORE=meko`) running against Meko Cloud.

Demo video: `docs/demo.mp4`.
