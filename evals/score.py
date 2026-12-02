"""Score an eval run: actual against expected, with a confusion table.

Run: python evals/score.py [outputs/eval_run_<date>.jsonl]     (default: the newest run)

The pipeline's status is pass, return_to_marketing or escalate. To compare with the
expected label "fix" (the first draft slipped and the loop repaired it), the actual
label is derived: pass with 0 revision rounds is "pass", pass with 1 or more rounds is "fix".
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LABELS = ["pass", "return_to_marketing", "fix", "escalate"]


def actual_label(row):
    if row["status"] == "pass":
        return "fix" if (row["rounds"] or 0) > 0 else "pass"
    return row["status"]            # return_to_marketing, escalate or crashed


def cost_summary(rows):
    """Average tokens, API calls and seconds per brief, overall and split by outcome."""
    def avg(rs, key):
        return sum(r[key] for r in rs) / len(rs)

    def line(label, rs):
        tokens = sum(r["input_tokens"] + r["output_tokens"] for r in rs) / len(rs)
        return (f"  {label:<34} {len(rs):>2} briefs   {tokens:>9,.0f} tokens   "
                f"{avg(rs, 'api_calls'):>5.1f} API calls   {avg(rs, 'seconds'):>6.1f} s")

    written = [r for r in rows if r["status"] != "return_to_marketing"]
    returned = [r for r in rows if r["status"] == "return_to_marketing"]
    out = ["Cost and latency per brief", line("all briefs", rows)]
    if written and returned:      # returned briefs stop after one call, so the two groups differ a lot
        out += [line("not returned (written or escalated)", written),
                line("returned to marketing", returned)]
    return "\n".join(out)


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else sorted((ROOT / "outputs").glob("eval_run_*.jsonl"))[-1]
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    for r in rows:
        r["actual"] = actual_label(r)

    strict = sum(r["actual"] == r["expected"] for r in rows)
    lenient = sum(r["match"] for r in rows)       # run_all.py counts a "fix" brief ending in pass as a match
    print(f"{path.name}")
    print(f"\nAccuracy: {strict}/{len(rows)}  ({strict / len(rows):.0%})")
    print(f"Looser score, counting a clean pass as a match for 'fix': {lenient}/{len(rows)}")

    cols = LABELS + (["crashed"] if any(r["actual"] == "crashed" for r in rows) else [])
    w = max(len(c) for c in cols + ["expected \\ actual"]) + 2
    print("\nConfusion table (rows = expected, columns = actual)\n")
    print("expected \\ actual".ljust(w) + "".join(c.rjust(w) for c in cols) + "total".rjust(8))
    for exp in LABELS:
        counts = [sum(r["expected"] == exp and r["actual"] == c for r in rows) for c in cols]
        print(exp.ljust(w) + "".join(str(n).rjust(w) for n in counts) + str(sum(counts)).rjust(8))

    print("\n" + cost_summary(rows))

    print("\nMismatches")
    for r in rows:
        if r["actual"] != r["expected"]:
            why = (r["findings"][0]["rule"] + ": " + r["findings"][0]["fix"][:70].replace("\n", " ")) if r["findings"] else "no findings"
            print(f"  {r['brief_id']}: expected {r['expected']}, got {r['actual']}  ({why})")


if __name__ == "__main__":
    main()
