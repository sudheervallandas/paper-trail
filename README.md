# Paper Trail

**Accounts-payable agents that can show their work, and that learn from each other's near misses.**

Three agents (Intake, Vendor-Risk, Payment-Approver) share one Meko datapack. Before any consequential action (pay an invoice, change a vendor's bank details, export vendor data) a policy guard decides: proceed, ask for information, ask a human, or refuse. The decision is stored as a trace. When an action is refused, the reason becomes shared memory, so the next agent, in the next session, sees it before acting.

Built for the ContextCon theme **Best auditability: Show Your Work**, with shared memory at its core.

All data is synthetic (`data/`). No real vendors, people or accounts.

## What it shows

| Requirement (theme 07) | Where |
|---|---|
| Multi-agent system making real decisions | `paper_trail/agents.py`: 12 invoices, 15 decisions |
| Traces for 10+ decisions | each turn is saved with `conversation_add_message` (input, output, reasoning, plan, metadata incl. fired rules) |
| "Explain this decision" for a non-technical reader | `python -m paper_trail explain INV-1007` |
| Audit report generated from traces | `python -m paper_trail audit` (also stored with `artifact_put`) |
| Replay / resume a failed workflow | `run --fail-after 4` then `resume`: picks up from the last checkpoint, no duplicate decisions |

The shared-memory moment: on day 1, an email asks to change Acme's bank account. The guard blocks it (`bank_change_unverified_block`) and the approver writes that to shared memory. On day 2, a lookalike email repeats the request, and a later small, PO-matched Acme invoice that would normally be paid automatically is held for a human. The reason is the day-1 memory, found by a different agent in a different session.

## How Meko is used

| Meko part | Use |
|---|---|
| Datapack | one per demo, shared by all three agents |
| Conversations | one per agent per day; every step is a turn with reasoning and plan |
| Memory | refused actions become shared facts (`memory_add`), searched before acting (`memory_search`) |
| Knowledge base | the AP payment policy (`knowledgebase_upload_file`, `knowledgebase_search`) |
| Artifacts | the audit report (`artifact_put`) |
| Traces | the portal's trace view of each turn; our explain page is built from the same turns |

## Policy guard

Decisions come from the open-source library [predict-then-compile](https://pypi.org/project/predict-then-compile/), used as a normal pip dependency (not copied into this repo). It compiles a typed risk record against the YAML rule file `policies/ap-guard-v1.yaml` and returns the rules that fired. Errors fail closed.

The MVP risk records come from readable, deterministic checks (amount, PO match, call-back verification, instructions found inside emails, shared memory). That keeps every run reproducible.

## Run it

Requires Python 3.10+.

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

# offline, in-memory context (no Meko needed)
python -m paper_trail demo INV-1007 --store local

# with Meko: local open-source Meko (no account) or Meko Cloud
curl -fsSL https://mekodata.ai/install.sh | sh && meko start
python -m paper_trail run --datapack paper-trail-demo --fail-after 4   # stops on purpose
python -m paper_trail resume --datapack paper-trail-demo                # picks up where it stopped
python -m paper_trail explain INV-1011 --datapack paper-trail-demo
python -m paper_trail audit --datapack paper-trail-demo
```

For Meko Cloud set `MEKO_URL=https://mcp.mekodata.ai/mcp` and `MEKO_TOKEN` to your API key. Use a fresh `--datapack` name per demo so earlier runs' memories don't carry over.

## Tests

```bash
pytest -q                 # offline tests
MEKO_IT=1 pytest -q       # plus an end-to-end test against a running Meko
```

## Measured context size (estimate)

On the 12-invoice batch, the risk checks sent about 900-1,050 tokens of retrieved context in total, against about 11,000-15,700 tokens if each check received the full history and policy. That is a 90-97% reduction, measured with a 4-characters-per-token estimate, not a model tokenizer. The exact numbers vary with history length.

## Limits

- Synthetic data, small batch, deterministic agents. Not a production payments control.
- The token figures are estimates.
- Real deployments need authenticated vendor master data, a real call-back workflow and human approval UI.

## License

Apache-2.0 (see LICENSE). predict-then-compile is a separate project under its own Apache-2.0 license.
