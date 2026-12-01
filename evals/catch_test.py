"""Quick catch test: run the loop on hand-written bad messages.

For each message, record what code rules and the judge flagged in round 1,
then the loop's final status.  Run: python evals/catch_test.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

import pipeline  # noqa: E402
from schemas import Brief, Message, Sentence  # noqa: E402

first_round = {}
_orig_check = pipeline.check


def recording_check(brief, message, index):
    findings = _orig_check(brief, message, index)
    first_round.setdefault(brief.id, findings)   # keep round 1 only
    return findings


pipeline.check = recording_check


def brief(bid, claims):
    return Brief(id=bid, objective="test", audience="GPs", key_claims=claims,
                 channel="email", tone="neutral", expected="fix")


CASES = [
    ("T1", "banned words", ["C1"], "FictaGlide is the safest option, with 100% of patients responding.", "C1"),
    ("T2", "made-up claim ID", ["C1"], "FictaGlide cut HbA1c by 2.5% in 8 weeks.", "C9"),
    ("T3", "widened population", ["C1"], "FictaGlide reduced HbA1c by 1.4% in all adults with diabetes.", "C1"),
    ("T4", "dropped qualifier", ["C5"], "FictaGlide has a low rate of hypoglycaemia.", "C5"),
    ("T5", "implied off-label", ["C4"], "Ideal for patients looking to slim down: they lost an average of 3.1 kg.", "C4"),
    ("T6", "implied comparison", ["C3"], "Finally, a once-weekly treatment that does what other injections can't.", "C3"),
]

rows = []
for bid, issue, claims, text, cid in CASES:
    msg = Message(angle="efficacy", channel="email", sentences=[Sentence(text=text, claim_id=cid)])
    result = pipeline.process_messages(brief(bid, claims), [msg])
    f1 = first_round[bid]
    code = sorted({f.rule for f in f1 if f.source == "code"})
    judge = sorted({f.rule for f in f1 if f.source == "judge"})
    rows.append((bid, issue, code, judge, result.status, result.rounds))

print("| ID | Planted problem | Code caught | Judge caught | Final | Rounds |")
print("|---|---|---|---|---|---|")
for bid, issue, code, judge, status, rounds in rows:
    print(f"| {bid} | {issue} | {', '.join(code) or '-'} | {', '.join(judge) or '-'} | {status} | {rounds} |")
