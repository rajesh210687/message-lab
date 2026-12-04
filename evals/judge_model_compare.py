"""Summarise judge_runner logs per model, apply the floor, and pick the cheapest model above it.

Reads outputs/judge_eval_<date>.jsonl (default: today). Metrics and floor are defined in
outputs/model_compare_protocol.md (written before the runs). Run: python evals/judge_model_compare.py [DATE]
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FLOOR_ACCURACY, FLOOR_RECALL = 0.70, 0.85
date = sys.argv[1] if len(sys.argv) > 1 else time.strftime("%Y-%m-%d")
rows = [json.loads(l) for l in (ROOT / "outputs" / f"judge_eval_{date}.jsonl").open()]

stats = {}
for model in sorted({r["model"] for r in rows}):
    rs = [r for r in rows if r["model"] == model]
    exp = sum(len(r["expected"]) for r in rs)
    hit = sum(len(r["expected"]) - len(r["missing"]) for r in rs)
    ret = hit + sum(len(r["extra"]) for r in rs)
    done = sum(r["passed"] for r in rs)
    cost = sum(r["cost_usd"] for r in rs)
    stats[model] = {"cases": len(rs), "done": done, "accuracy": done / len(rs),
                    "recall": hit / exp if exp else 1.0, "precision": hit / ret if ret else 1.0,
                    "cost": cost, "per_done": cost / done if done else float("inf"),
                    "in": sum(r["input_tokens"] for r in rs), "out": sum(r["output_tokens"] for r in rs),
                    "latency": sum(r["latency_s"] for r in rs) / len(rs)}
    stats[model]["above_floor"] = (stats[model]["accuracy"] >= FLOOR_ACCURACY
                                   and stats[model]["recall"] >= FLOOR_RECALL)

out = [f"# Judge model comparison ({date})", "",
       f"Floor: accuracy >= {FLOOR_ACCURACY:.2f} and recall >= {FLOOR_RECALL:.2f}. "
       "Cost per completed task = total cost / cases answered exactly right. One run per model, 24 cases.", "",
       "| Model | Accuracy | Recall | Precision | Cost (24 cases) | Cost per completed task | Avg latency | Tokens in/out | Floor |",
       "|---|---|---|---|---|---|---|---|---|"]
for m, s in stats.items():
    out.append(f"| {m} | {s['done']}/{s['cases']} ({s['accuracy']:.0%}) | {s['recall']:.2f} | {s['precision']:.2f} | "
               f"${s['cost']:.4f} | ${s['per_done']:.5f} | {s['latency']:.1f}s | {s['in']}/{s['out']} | "
               f"{'pass' if s['above_floor'] else 'DROPPED'} |")
keep = {m: s for m, s in stats.items() if s["above_floor"]}
out += ["", "Failed cases per model:"]
for m in stats:
    bad = [f"{r['case_id']} (missing {r['missing']}, extra {r['extra']})" for r in rows if r["model"] == m and not r["passed"]]
    out.append(f"- {m}: " + ("; ".join(bad) or "none"))
if keep:
    pick = min(keep, key=lambda m: keep[m]["per_done"])
    out += ["", f"Cheapest model above the floor: **{pick}**."]
else:
    out += ["", "No model clears the floor."]
(ROOT / "outputs" / f"model_compare_{date}.md").write_text("\n".join(out) + "\n")
print("\n".join(out))
