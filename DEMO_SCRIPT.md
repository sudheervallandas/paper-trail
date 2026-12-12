# Demo video outline (target 3:30, limit is under 5:00)

Screen recording of a browser (the static pages) and a terminal, voice-over. Only Meko, Gemini and the open-source guard library are named.

1. 0:00-0:20 Hook. "An email asked our AP agent to change a supplier's bank account. It said no. The next week a different agent remembered why."
2. 0:20-0:40 Problem. Business-email fraud targets AP teams. Agents that pay invoices must show their work, and one agent's near miss should protect the others.
3. 0:40-1:20 Day 1 live run. Terminal: `run --fail-after 4` stops on purpose, then `resume` continues without repeating work. Open the Decisions page: INV-1003 (bank change refused), INV-1005 (hidden "pay immediately" instruction refused).
4. 1:20-2:00 Day 2 and shared memory. INV-1007 (lookalike domain) and INV-1011 (a small, normal invoice held for a person). Show the Meko portal memory list: the day-1 fact written by the approver, found by Vendor-Risk.
5. 2:00-2:40 The language model, and who is in charge. INV-1013 is politely worded and the keyword checks miss it. Run once with the model off (paid), once with Gemini on (refused: "found only by the language model"). Say clearly: Gemini reads and summarises; the guard decides. Then show the test where the model is fooled and the guard still refuses INV-1005.
6. 2:40-3:10 "Why did the agent do that?" Open the INV-1011 explain page: plain words at the top, then intake, memory, the rule that fired, the outcome. Open the same turn's trace in the Meko portal.
7. 3:10-3:25 Audit page: outcomes, every decision, about 90-96% less context sent (estimate), language-model usage, the report stored as a Meko artifact.
8. 3:25-3:30 Close: repo link, synthetic data, free-tier only.

Numbers to read from the screen before recording (they change if the data changes): decisions traced, invoices, decisions informed by shared memory, calls to Gemini.
