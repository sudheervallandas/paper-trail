# Demo video outline (target 3:30, limit is under 5:00)

Plain screen recording, voice-over. No tool brand names other than Meko and the open-source guard library.

1. 0:00-0:20 Hook. "Last month, an email asked our AP agent to change a supplier's bank account. It said no. The next week, a different agent remembered why."
2. 0:20-0:45 Problem. Business-email fraud targets AP teams; agents that pay invoices need to show their work, and one agent's near miss should protect the others.
3. 0:45-1:30 Day 1 live run (`run --fail-after 4`, then `resume`). Show the run stopping on purpose and resuming without repeating work. Point at INV-1003 (bank change refused) and INV-1005 (hidden "pay immediately" instruction refused).
4. 1:30-2:15 Day 2 and shared memory. INV-1007 (lookalike domain) and INV-1011 (a small, normal invoice held for a person). Open the Meko portal memory list: the day-1 fact written by the approver, found by Vendor-Risk.
5. 2:15-3:00 "Why did the agent do that?" Run `explain INV-1011`. Read it in under a minute: what intake saw, what memory said, which rule fired, the outcome. Then open the same turn's trace in the Meko portal.
6. 3:00-3:20 Audit report: outcome counts, every decision, rules, and context-size estimate (about 90-97% fewer tokens than passing full history). Show it stored as a Meko artifact.
7. 3:20-3:30 Close: repo link, synthetic data note, what's next.
