"""One small Meko Cloud run of the self-learning loop (before / after), with Meko's own self-learning tools.

Usage (token is read from a file, never printed):
  MEKO_URL=https://mcp.mekodata.ai/mcp MEKO_TOKEN_FILE=~/private/meko-token \
  python scripts/cloud_learning_run.py --datapack pt-cloud-nollm --week1-state runs/cloud-nollm.json \
      --ledger postgresql://user@127.0.0.1:54329/papertrail --tag cl1 --out docs/learning_loop_cloud.json

It counts every Meko call by tool name, so the number of conversation turns and searches used is on record.
"""
import argparse
import collections
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paper_trail.context import MekoStore  # noqa: E402
from paper_trail.ledger import Ledger, sync_to_meko  # noqa: E402
from paper_trail.learning import precedent_query  # noqa: E402
from paper_trail.learning_demo import learning_loop, load_reviews, render_markdown  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datapack", required=True)
    ap.add_argument("--week1-state", required=True)
    ap.add_argument("--ledger")
    ap.add_argument("--tag", default="cl1")
    ap.add_argument("--batch", default="data/week2.json")
    ap.add_argument("--reviews", default="data/reviews.json")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    ledger = Ledger(a.ledger) if a.ledger else None
    week1 = json.loads(Path(a.week1_state).read_text())
    calls = collections.Counter()
    with MekoStore(a.datapack) as store:
        orig = store.call

        def counted(tool, args):
            calls[tool] += 1
            return orig(tool, args)
        store.call = counted
        t0 = time.time()
        res = learning_loop(store, load_reviews(a.reviews), a.batch, week1_state=week1, tag=a.tag, ledger=ledger)
        res["seconds"] = round(time.time() - t0)
        sync = sync_to_meko(store, ledger, f"{a.tag}-after") if ledger else None
        # Meko's own self-learning view of the same searches (only searches made through context_search are counted)
        cid = store.start_conversation("reviewer", f"{a.tag}-selflearning", "Self-learning check")
        dp = store.datapack_id
        sl = {"status_after": store.call("selflearning_status", {"datapack_id": dp, "last": "1d", "conversation_id": cid})}
        q = precedent_query("V002", "Bluebonnet Logistics")
        log = store.call("selflearning_query_log", {"datapack_id": dp, "band": "all", "last": "1d", "conversation_id": cid})
        sl["query_log_all"] = log
        rows = [r for r in (log.get("rows") or log.get("items") or log.get("results") or []) if isinstance(r, dict)]
        sl["v002_rows"] = [r for r in rows if "[vendor:V002] precedent" in json.dumps(r)]
        res["selflearning"] = sl
        res["meko_calls"] = dict(calls)
        res["ledger_sync"] = sync
        res["datapack"] = a.datapack
        res["precedent_query_v002"] = q
    Path(a.out).write_text(json.dumps(res, indent=1, default=str))
    print(render_markdown(res))
    print("calls:", dict(calls))


if __name__ == "__main__":
    main()
