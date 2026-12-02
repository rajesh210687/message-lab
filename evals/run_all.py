"""Run the full pipeline on all 16 briefs and save one JSON line per brief.

Output: outputs/eval_run_<date>.jsonl  (a time is added if that file already exists)
Each line: brief_id, expected, status, match, rounds, findings, messages, api_calls,
           input_tokens, output_tokens, seconds, error

Run: python evals/run_all.py [--briefs fresh_briefs.json] [--orchestrator]
     (sequential; calls the API a lot. A different briefs file writes eval_<name>_<date>.jsonl)

API calls and tokens are counted from logs/runs.jsonl lines written during each brief.
Only the lines that are one API call each are counted (brief_check, revise, agent, panel, summary), so
the summary lines that generate and judge write (which repeat their totals) are skipped.
"""
import argparse
import json
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from generate import load  # noqa: E402
from log import LOG_PATH  # noqa: E402
from pipeline import run  # noqa: E402
from orchestrator import orchestrate  # noqa: E402
from schemas import Brief  # noqa: E402
from score import cost_summary  # noqa: E402

API_STEPS = {"brief_check", "revise", "agent", "panel", "summary"}
# What the pipeline's final status should be for each expected label.
EXPECTED_STATUS = {"pass": "pass", "fix": "pass",
                   "return_to_marketing": "return_to_marketing", "escalate": "escalate"}


def log_size() -> int:
    return LOG_PATH.stat().st_size if LOG_PATH.exists() else 0


def usage_since(offset: int):
    """Count API calls and tokens for log lines written after the given byte offset."""
    calls = tin = tout = 0
    with LOG_PATH.open("rb") as f:
        f.seek(offset)
        for line in f:
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:      # a damaged log line must not kill an eval
                continue
            if rec.get("step") in API_STEPS:
                calls += 1
                tin += rec.get("input_tokens") or 0
                tout += rec.get("output_tokens") or 0
    return calls, tin, tout


def main(briefs_file="briefs.json", use_orchestrator=False):
    out_dir = ROOT / "outputs"
    out_dir.mkdir(exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d")
    prefix = "eval_run" if briefs_file == "briefs.json" else f"eval_{Path(briefs_file).stem}"
    if use_orchestrator:
        prefix = prefix.replace("eval_run", "eval_orch", 1) if prefix == "eval_run" else prefix + "_orch"
    path = out_dir / f"{prefix}_{stamp}.jsonl"
    if path.exists():
        path = out_dir / f"{prefix}_{datetime.now().strftime('%Y-%m-%d_%H%M')}.jsonl"

    briefs = [Brief(**b) for b in load(briefs_file)]
    rows = []
    for brief in briefs:
        offset, start, error = log_size(), time.time(), None
        try:
            outcome = orchestrate(brief) if use_orchestrator else None
            result = outcome.result if outcome else run(brief)
        except Exception as e:          # run() already catches most errors; this is a last resort
            outcome, result, error = None, None, f"{type(e).__name__}: {e}"
        seconds = round(time.time() - start, 1)
        calls, tin, tout = usage_since(offset)

        status = (outcome.status if outcome else result.status) if result else "crashed"
        row = {
            "brief_id": brief.id,
            "expected": brief.expected,
            "status": status,
            "match": status == EXPECTED_STATUS[brief.expected],
            "rounds": result.rounds if result else None,
            "findings": [f.model_dump() for f in result.findings] if result else [],
            "messages": [{"angle": m.angle,
                          "sentences": [{"text": s.text, "claim_id": s.claim_id} for s in m.sentences]}
                         for m in result.messages] if result else [],
            "api_calls": calls,
            "input_tokens": tin,
            "output_tokens": tout,
            "seconds": seconds,
            "error": error,
        }
        if outcome:                       # orchestrator extras
            row.update({"winner": outcome.winner, "compliant": outcome.compliant,
                        "escalated": outcome.escalated, "ranking": outcome.ranking,
                        "summary_path": outcome.summary_path})
        rows.append(row)
        with path.open("a", encoding="utf-8") as f:       # saved as it goes, so a crash keeps progress
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(f"{brief.id}: expected={brief.expected:<20} status={status:<20} "
              f"match={'yes' if row['match'] else 'NO '} findings={len(row['findings']):<2} "
              f"calls={calls:<3} tokens={tin + tout:<7,} {seconds}s", flush=True)

    ok = sum(r["match"] for r in rows)
    print(f"\n{ok}/{len(rows)} briefs ended in the expected status")
    print(f"total: {sum(r['api_calls'] for r in rows)} API calls, "
          f"{sum(r['input_tokens'] + r['output_tokens'] for r in rows):,} tokens, "
          f"{sum(r['seconds'] for r in rows) / 60:.1f} min")
    print("\n" + cost_summary(rows))
    print(f"\nsaved to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--briefs", default="briefs.json", help="a file in data/ (default briefs.json)")
    ap.add_argument("--orchestrator", action="store_true", help="run the full orchestrator (panel and summary) instead of pipeline.run")
    args = ap.parse_args()
    main(args.briefs, args.orchestrator)
