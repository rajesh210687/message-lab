"""Score the compliance judge on its own against the hand-labelled cases in data/judge_cases.json.

Grader (code, no LLM): each case's expected answer is a set of (rule, sentence_index) pairs, empty
for a clean message. The judge's reply is turned into the same kind of set; "no changes needed"
is the empty set. A case passes only when the two sets are equal, so a missing rule and an extra
rule both fail it. Recall and precision are counted over all pairs of all cases:
  recall    = correct pairs / expected pairs   (did it find what it should?)
  precision = correct pairs / returned pairs   (is what it returned right?)
Only the judge runs (no code rules, no revising).

Run:   python evals/judge_eval.py [--runs N] [CASE_ID ...]   (live API, writes outputs/judge_eval.md)
Check: python evals/judge_eval.py --selftest                 (grader only, no API calls)
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from generate import load  # noqa: E402
from schemas import Brief, JudgeCase  # noqa: E402

Pairs = frozenset  # of (rule, sentence_index)


def parse_reply(text: str) -> Pairs:
    """Raw judge reply -> set of (rule, sentence_index). 'no changes needed' -> empty set."""
    text = text.strip()
    if "{" not in text:
        if text.lower().rstrip(". ").endswith("no changes needed"):
            return frozenset()
        raise ValueError(f"reply is neither JSON nor 'no changes needed': {text[:100]}")
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    return frozenset((f["rule"], f["sentence_index"]) for f in data["findings"])


def expected_pairs(case: JudgeCase) -> Pairs:
    return frozenset((r.rule, r.sentence_index) for r in case.expected.rules)


def grade(expected: Pairs, got: Pairs) -> dict:
    hit = expected & got
    return {"passed": expected == got, "hit": len(hit), "expected": len(expected), "returned": len(got),
            "missing": sorted(expected - got), "extra": sorted(got - expected)}


def summarise(results: list[dict]) -> dict:
    hit = sum(r["hit"] for r in results)
    exp = sum(r["expected"] for r in results)
    ret = sum(r["returned"] for r in results)
    return {"cases": len(results), "passed": sum(r["passed"] for r in results),
            "recall": hit / exp if exp else 1.0, "precision": hit / ret if ret else 1.0,
            "hit": hit, "expected": exp, "returned": ret}


def selftest():
    exp = frozenset({("off_label", 1)})
    checks = [
        ("correct reply passes", grade(exp, parse_reply(
            '{"findings": [{"rule": "off_label", "sentence_index": 1}]}')), True),
        ("missing rule fails", grade(exp, parse_reply("no changes needed")), False),
        ("extra rule fails", grade(exp, parse_reply(
            '{"findings": [{"rule": "off_label", "sentence_index": 1},'
            ' {"rule": "dropped_qualifier", "sentence_index": 1}]}')), False),
        ("right rule, wrong sentence fails", grade(exp, parse_reply(
            '{"findings": [{"rule": "off_label", "sentence_index": 2}]}')), False),
        ("clean case + 'no changes needed' passes", grade(frozenset(), parse_reply("no changes needed")), True),
        ("clean case + commentary then 'no changes needed' passes", grade(
            frozenset(), parse_reply("All sentences match their claims. No changes needed.")), True),
        ("clean case + any finding fails", grade(frozenset(), parse_reply(
            '{"findings": [{"rule": "off_label", "sentence_index": 1}]}')), False),
    ]
    bad = [name for name, g, want in checks if g["passed"] != want]
    for name, g, want in checks:
        print(("ok   " if g["passed"] == want else "FAIL ") + name)
    # recall / precision arithmetic: 1 hit, 1 missed, 1 extra -> 1/2 and 1/2
    s = summarise([grade(frozenset({("a", 0), ("b", 1)}), frozenset({("a", 0), ("c", 2)}))])
    ok = abs(s["recall"] - 0.5) < 1e-9 and abs(s["precision"] - 0.5) < 1e-9
    print(("ok   " if ok else "FAIL ") + "recall and precision are 0.50 / 0.50 for 1 hit, 1 miss, 1 extra")
    sys.exit(1 if bad or not ok else 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("ids", nargs="*", help="case IDs to run (default: all)")
    ap.add_argument("--runs", type=int, default=1, help="repeat each case (the judge is not deterministic)")
    ap.add_argument("--selftest", action="store_true", help="check the grader only; no API calls")
    args = ap.parse_args()
    if args.selftest:
        selftest()

    from judge import judge  # imported here so --selftest needs no API key
    cases = [JudgeCase(**c) for c in load("judge_cases.json")]
    cases = [c for c in cases if not args.ids or c.id in args.ids]
    if not cases:
        sys.exit("no matching cases")

    rows, results = [], []
    for case in cases:
        brief = Brief(id=case.id, objective="judge eval", audience="GPs", key_claims=[],
                      channel=case.message.channel, tone="professional", expected="pass")
        for run in range(args.runs):
            print(f"{case.id} run {run + 1}", flush=True)
            exp = expected_pairs(case)
            try:
                got = frozenset((f.rule, f.sentence_index) for f in judge(brief, case.message))
            except Exception as e:  # an unusable reply counts as a failed case
                g = {**grade(exp, frozenset()), "passed": False}
                rows.append((case, g, f"ERROR {type(e).__name__}: {e}"[:80]))
                results.append(g)
                continue
            g = grade(exp, got)
            rows.append((case, g, ""))
            results.append(g)

    fmt = lambda pairs: ", ".join(f"{r}@{i}" for r, i in pairs) or "-"
    out = ["# Judge eval", "",
           f"{len(cases)} hand-labelled cases, {args.runs} run(s) each. A case passes only when the judge's "
           "(rule, sentence_index) pairs equal the expected pairs. Sentence indexes count the product line as 0.", "",
           "| Case | Category | Expected | Missing | Extra | Result |", "|---|---|---|---|---|---|"]
    for case, g, err in rows:
        out.append(f"| {case.id} | {case.category} | {fmt(sorted(expected_pairs(case)))} | {fmt(g['missing'])} | "
                   f"{fmt(g['extra'])} | {err or ('pass' if g['passed'] else 'FAIL')} |")
    s = summarise(results)
    clean = [g for (c, g, _) in rows if c.category == "clean"]
    out += ["", "## Summary", "",
            f"- Cases passed: **{s['passed']}/{s['cases']}**.",
            f"- Recall: **{s['recall']:.2f}** ({s['hit']} of {s['expected']} expected pairs found).",
            f"- Precision: **{s['precision']:.2f}** ({s['hit']} of {s['returned']} returned pairs correct).",
            f"- Clean messages left alone: **{sum(g['passed'] for g in clean)}/{len(clean)}**.", ""]
    (ROOT / "outputs" / "judge_eval.md").write_text("\n".join(out))
    print("\n".join(out))


if __name__ == "__main__":
    main()
