"""Run the judge suite across models with the Message Batches API and score the results.

One request per (case, model), with custom_id = "{case}_{model}" (for example
"J09_claude-haiku-5-5"). Results can come back in any order, so they are matched by custom_id.
Batch requests bill at 50% of the normal token price. The prompt, parsing and grading are the
same as judge_runner.py, so scores are comparable with its output.

Run: python evals/run_batch.py [--models M1,M2] [--wait SECONDS] [CASE_ID ...]   (default: all cases, both models)
Writes outputs/batch_<date>.jsonl (one line per request) and prints per-model scores.
If the batch is not done after --wait seconds (default 1800), it prints the batch ID and exits;
finish later with: python evals/run_batch.py --collect BATCH_ID
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))

from generate import load  # noqa: E402
from judge_eval import expected_pairs, grade, parse_reply, summarise  # noqa: E402
from judge_runner import PRICES, build_prompt, client  # noqa: E402
from schemas import JudgeCase  # noqa: E402

BATCH_DISCOUNT = 0.5
DEFAULT_MODELS = ["claude-sonnet-5-5", "claude-haiku-5-5"]


def custom_id(case_id: str, model: str) -> str:
    return f"{case_id}_{model}"          # allowed characters: letters, digits, _ and -; max 64


def split_id(cid: str) -> tuple[str, str]:
    case_id, model = cid.split("_", 1)   # case IDs contain no underscore
    return case_id, model


def submit(cases: list[JudgeCase], models: list[str]) -> str:
    requests = [{"custom_id": custom_id(c.id, m),
                 "params": {"model": m, "max_tokens": 4000,
                            "messages": [{"role": "user", "content": build_prompt(c)}]}}
                for c in cases for m in models]
    batch = client.messages.batches.create(requests=requests)
    print(f"submitted {len(requests)} requests, batch {batch.id}", flush=True)
    return batch.id


def wait(batch_id: str, seconds: int) -> bool:
    deadline = time.time() + seconds
    while True:
        b = client.messages.batches.retrieve(batch_id)
        c = b.request_counts
        print(f"  {b.processing_status}: {c.succeeded} ok, {c.errored} errored, {c.processing} processing", flush=True)
        if b.processing_status == "ended":
            return True
        if time.time() >= deadline:
            return False
        time.sleep(15)


def collect(batch_id: str, cases: dict[str, JudgeCase]) -> list[dict]:
    rows = []
    for entry in client.messages.batches.results(batch_id):
        case_id, model = split_id(entry.custom_id)
        case = cases[case_id]
        exp = expected_pairs(case)
        row = {"custom_id": entry.custom_id, "case_id": case_id, "model": model, "category": case.category,
               "result_type": entry.result.type, "expected": sorted(exp), "answer": None, "parse_error": None,
               "input_tokens": 0, "output_tokens": 0, "cost_usd": 0.0}
        if entry.result.type == "succeeded":
            msg = entry.result.message
            row["answer"] = "".join(b.text for b in msg.content if b.type == "text").strip()
            row["input_tokens"], row["output_tokens"] = msg.usage.input_tokens, msg.usage.output_tokens
            row["cost_usd"] = BATCH_DISCOUNT * (row["input_tokens"] * PRICES[model][0]
                                                + row["output_tokens"] * PRICES[model][1]) / 1e6
            try:
                g = grade(exp, parse_reply(row["answer"]))
            except Exception as e:
                g = {**grade(exp, frozenset()), "passed": False}
                row["parse_error"] = f"{type(e).__name__}: {e}"[:200]
        else:   # errored, canceled or expired: counts as a failed case
            g = {**grade(exp, frozenset()), "passed": False}
            row["parse_error"] = f"batch result: {entry.result.type}"
        row.update(passed=g["passed"], hit=g["hit"], returned=g["returned"], missing=g["missing"], extra=g["extra"])
        rows.append(row)
    return sorted(rows, key=lambda r: (r["model"], r["case_id"]))


def report(rows: list[dict], batch_id: str):
    path = ROOT / "outputs" / f"batch_{time.strftime('%Y-%m-%d')}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps({**r, "batch_id": batch_id}, ensure_ascii=False) + "\n")
    print(f"\n| Model | Accuracy | Recall | Precision | Batch cost | Cost per completed task |\n|---|---|---|---|---|---|")
    for m in sorted({r["model"] for r in rows}):
        rs = [r for r in rows if r["model"] == m]
        s = summarise([{**r, "expected": len(r["expected"])} for r in rs])
        cost = sum(r["cost_usd"] for r in rs)
        per = f"${cost / s['passed']:.5f}" if s["passed"] else "n/a"
        print(f"| {m} | {s['passed']}/{s['cases']} | {s['recall']:.2f} | {s['precision']:.2f} | ${cost:.4f} | {per} |")
    for r in rows:
        if not r["passed"]:
            print(f"FAIL {r['custom_id']}: missing={r['missing']} extra={r['extra']} {r['parse_error'] or ''}")
    print(f"\nlogged {len(rows)} results to {path.relative_to(ROOT)}")


def main(args: list[str]):
    models, wait_s, collect_id = DEFAULT_MODELS, 1800, None
    for flag in ("--models", "--wait", "--collect"):
        if flag in args:
            i = args.index(flag)
            val = args[i + 1]
            del args[i:i + 2]
            if flag == "--models":
                models = val.split(",")
            elif flag == "--wait":
                wait_s = int(val)
            else:
                collect_id = val
    bad = [m for m in models if m not in PRICES]
    if bad:
        sys.exit(f"no price for {bad}; add it to PRICES in judge_runner.py")
    all_cases = {c["id"]: JudgeCase(**c) for c in load("judge_cases.json")}
    cases = {i: c for i, c in all_cases.items() if not args or i in args}
    if not cases:
        sys.exit("no matching cases")
    batch_id = collect_id or submit(list(cases.values()), models)
    if not wait(batch_id, wait_s):
        sys.exit(f"batch {batch_id} is still running; collect later with --collect {batch_id}")
    report(collect(batch_id, all_cases), batch_id)


if __name__ == "__main__":
    main(sys.argv[1:])
