"""Read Meko's own self-learning view of a finished loop run and replay one weak search to check the fix.

  python scripts/selflearning_check.py --datapack pt-cloud-nollm --vendor V002 --out docs/selflearning_check.json

Steps (the four selflearning_* tools, as documented by Meko):
  status -> query_log (all bands) -> shortfalls of the 'add_context' to-do -> verify (replay) the oldest weak search.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paper_trail.context import MekoStore  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--datapack", required=True)
    ap.add_argument("--vendor", default="V002")
    ap.add_argument("--last", default="1d")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    out = {}
    with MekoStore(a.datapack) as s:
        cid = s.start_conversation("reviewer", f"selflearning-check-{a.vendor}", "Self-learning check")
        dp = s.datapack_id
        out["status"] = s.call("selflearning_status", {"datapack_id": dp, "last": a.last, "conversation_id": cid})
        rows, page = [], 1
        while True:
            r = s.call("selflearning_query_log", {"datapack_id": dp, "band": "all", "last": a.last, "page": page, "conversation_id": cid})
            rows += r["rows"]
            if not r.get("has_more"):
                break
            page += 1
        mine = sorted([r for r in rows if f"[vendor:{a.vendor}] precedent" in r["query"]], key=lambda r: r["searched_at"])
        out["searches"] = [{k: r[k] for k in ("id", "searched_at", "band", "best_score", "best_source", "reason", "todos")} for r in mine]
        out["shortfalls_add_context"] = s.call("selflearning_shortfalls", {"todo_id": "add_context", "datapack_id": dp, "last": a.last, "conversation_id": cid})
        weak = [r for r in mine if r["band"] != "high"]
        if weak:
            out["verify_log_id"] = weak[0]["id"]
            out["verify"] = s.call("selflearning_verify", {"datapack_id": dp, "log_id": weak[0]["id"], "conversation_id": cid})
    Path(a.out).write_text(json.dumps(out, indent=1, default=str))
    print(json.dumps({"searches": [(x["searched_at"][11:19], x["band"], x["best_score"]) for x in out["searches"]],
                      "verify": out.get("verify")}, indent=1, default=str)[:2500])


if __name__ == "__main__":
    main()
