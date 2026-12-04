"""Smoke check for pull requests: run a small fixed set of judge cases and fail below a threshold.

8 cases, one call each on claude-haiku-5-5 (about $0.004 per run). The cases passed on both
models in every run of the prompt v2 comparison, and they cover all five rules plus two clean
messages. Exit code 0 when accuracy >= THRESHOLD, 1 otherwise (so CI can gate on it).

Run: python evals/judge_smoke.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))

from generate import load  # noqa: E402
from judge_runner import run_case  # noqa: E402
from schemas import JudgeCase  # noqa: E402

SMOKE_IDS = ["J01", "J03", "J10", "J11", "J13", "J16", "J18", "J21"]
SMOKE_MODEL = "claude-haiku-5-5"
THRESHOLD = 0.85   # of 8 cases: 7 must pass, 1 miss is tolerated (the judge is not deterministic)


def main() -> int:
    cases = {c["id"]: JudgeCase(**c) for c in load("judge_cases.json")}
    rows = [run_case(cases[i], SMOKE_MODEL) for i in SMOKE_IDS]
    for r in rows:
        detail = "" if r["passed"] else f"  missing={r['missing']} extra={r['extra']} {r['parse_error'] or ''}"
        print(f"{r['case_id']:4} {r['category']:20} {'pass' if r['passed'] else 'FAIL'}{detail}")
    passed = sum(r["passed"] for r in rows)
    score = passed / len(rows)
    cost = sum(r["cost_usd"] for r in rows)
    verdict = "PASS" if score >= THRESHOLD else "FAIL"
    print(f"\nSmoke score: {passed}/{len(rows)} = {score:.2f} (threshold {THRESHOLD:.2f}, model {SMOKE_MODEL}, "
          f"cost ${cost:.4f}) -> {verdict}")
    return 0 if score >= THRESHOLD else 1


if __name__ == "__main__":
    sys.exit(main())
