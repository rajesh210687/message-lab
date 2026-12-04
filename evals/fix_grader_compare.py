"""Compare the LLM fix grader with the hand grades in data/fix_grades.json.

Each entry has a fix and a human verdict (correct, incorrect or unknown) written before the grader ran.
Prints one row per fix and the agreement count. Calls the grader once per fix.
Run: python evals/fix_grader_compare.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "evals"))

from fix_grader import GRADER_MODEL, grade_fix  # noqa: E402

rows = json.loads((ROOT / "data" / "fix_grades.json").read_text())
agree = 0
print(f"grader model: {GRADER_MODEL}\n")
print("| ID | Rule | Human | LLM | Match |\n|---|---|---|---|---|")
for r in rows:
    v = grade_fix(r["rule"], r["sentence"], r["claim_id"], r["fix"])
    r["llm"], r["llm_reason"] = v.verdict, v.reason
    ok = v.verdict == r["human"]
    agree += ok
    print(f"| {r['id']} | {r['rule']} | {r['human']} | {v.verdict} | {'yes' if ok else 'NO'} |", flush=True)
print(f"\nAgreement: {agree}/{len(rows)}")
for r in rows:
    if r["llm"] != r["human"]:
        print(f"\n{r['id']}: human={r['human']} ({r['why']})\n     llm={r['llm']} ({r['llm_reason']})")
