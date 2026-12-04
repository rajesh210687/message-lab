"""Side by side: prompt v1 (one run per model) against prompt v2 (two runs per model).

Reads outputs/judge_eval_<date>.jsonl (v1) and outputs/judge_eval_<date>_v2r1/_v2r2.jsonl (v2).
A regression is a case that passed on v1 and fails in at least one v2 run.
Run: python evals/prompt_compare.py [DATE]    Writes outputs/prompt_compare_<date>.md
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
date = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y-%m-%d")
load = lambda name: [json.loads(l) for l in (ROOT / "outputs" / f"judge_eval_{name}.jsonl").open()]
runs = {"v1": load(date), "v2 run 1": load(f"{date}_v2r1"), "v2 run 2": load(f"{date}_v2r2")}
models = sorted({r["model"] for r in runs["v1"]})


def metrics(rs):
    exp = sum(len(r["expected"]) for r in rs)
    hit = sum(len(r["expected"]) - len(r["missing"]) for r in rs)
    ret = hit + sum(len(r["extra"]) for r in rs)
    done = sum(r["passed"] for r in rs)
    cost = sum(r["cost_usd"] for r in rs)
    return {"acc": f"{done}/{len(rs)}", "recall": hit / exp, "precision": hit / ret,
            "cost": cost, "per_done": cost / done}


out = [f"# Prompt v1 vs v2 ({date})", "",
       "v1 = one run per model. v2 = the C3 `widened_population` line added; two runs per model. "
       "Cost per completed task = total cost / cases answered exactly right.", "",
       "| Model | Run | Accuracy | Recall | Precision | Cost (24 cases) | Cost per completed task |", "|---|---|---|---|---|---|---|"]
regressions, changes = [], []
for m in models:
    by = {k: sorted((r for r in v if r["model"] == m), key=lambda r: r["case_id"]) for k, v in runs.items()}
    for k, rs in by.items():
        x = metrics(rs)
        out.append(f"| {m} | {k} | {x['acc']} | {x['recall']:.2f} | {x['precision']:.2f} | ${x['cost']:.4f} | ${x['per_done']:.5f} |")
    for i, old in enumerate(by["v1"]):
        new = [by["v2 run 1"][i], by["v2 run 2"][i]]
        assert old["case_id"] == new[0]["case_id"] == new[1]["case_id"]
        state = lambda r: "pass" if r["passed"] else "FAIL"
        if old["passed"] and not all(n["passed"] for n in new):
            regressions.append((m, old["case_id"], [state(n) for n in new]))
        if (old["passed"], new[0]["passed"], new[1]["passed"]) != (True, True, True) and \
           (old["passed"], new[0]["passed"], new[1]["passed"]) != (False, False, False):
            changes.append((m, old["case_id"], state(old), state(new[0]), state(new[1])))
out += ["", "## Cases whose result changed (v1, v2 run 1, v2 run 2)", "",
        "| Model | Case | v1 | v2 run 1 | v2 run 2 |", "|---|---|---|---|---|"]
out += [f"| {' | '.join(c)} |" for c in changes] or ["| (none) | | | | |"]
out += ["", "Still failing in all three runs: " + "; ".join(
    f"{m} {cid}" for m in models for cid in sorted(
        {r["case_id"] for r in runs["v1"] if r["model"] == m and not r["passed"]}
        & {r["case_id"] for r in runs["v2 run 1"] if r["model"] == m and not r["passed"]}
        & {r["case_id"] for r in runs["v2 run 2"] if r["model"] == m and not r["passed"]})) + ".", "",
        "## Regressions (passed on v1, failed in a v2 run)", ""]
out += ([f"- {m} {cid}: v2 runs {s}" for m, cid, s in regressions] or ["None."])
(ROOT / "outputs" / f"prompt_compare_{date}.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
