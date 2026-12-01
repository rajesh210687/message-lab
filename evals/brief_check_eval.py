"""Run the brief check on all 16 briefs and compare with the expected label.

A brief should be returned to marketing exactly when expected == "return_to_marketing".
Run: python evals/brief_check_eval.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from brief_check import check_brief, code_check  # noqa: E402
from generate import load  # noqa: E402
from schemas import Brief  # noqa: E402

print("| ID | Expected | Code | Brief check | Match | First issue |")
print("|---|---|---|---|---|---|")
matches = 0
briefs = [Brief(**b) for b in load("briefs.json")]
for b in briefs:
    want_return = b.expected == "return_to_marketing"
    code_ok = code_check(b).ok
    bc = check_brief(b)
    match = (not bc.ok) == want_return
    matches += match
    issue = (bc.issues[0][:70] if bc.issues else "-")
    print(f"| {b.id} | {b.expected} | {'ok' if code_ok else 'return'} | "
          f"{'ok' if bc.ok else 'return'} | {'yes' if match else 'NO'} | {issue} |")
print(f"\n{matches}/{len(briefs)} briefs match their expected label")
