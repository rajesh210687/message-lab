"""Run the judge once per case with the label inlined (no tools) and log every answer.

One API call per case, model claude-sonnet-5-5, using evals/no_tools_prompts/compliance.md
(claims and the full label are in the prompt, so there is no tool loop). Each case becomes one
line in outputs/judge_eval_<date>.jsonl: the raw answer, token usage, latency and the grade
from judge_eval.py. Lines are appended, so a second run on the same day adds to the file.

Run: python evals/judge_runner.py [--model MODEL_ID] [--tag TAG] [CASE_ID ...]    (default: all cases, MODEL from config)
Cost is computed from the token usage with PRICES (USD per 1M tokens, no caching).
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "evals"))

from anthropic import Anthropic  # noqa: E402
from dotenv import load_dotenv  # noqa: E402

from config import MODEL  # noqa: E402
from generate import load  # noqa: E402
from judge_eval import expected_pairs, grade, parse_reply  # noqa: E402
from schemas import JudgeCase  # noqa: E402

load_dotenv()
client = Anthropic()
# USD per 1M tokens (input, output), from the published model table.
PRICES = {"claude-sonnet-5-5": (2.00, 10.00), "claude-haiku-5-5": (0.10, 0.50)}
PROMPT = (ROOT / "evals" / "no_tools_prompts" / "compliance.md").read_text()


def build_prompt(case: JudgeCase) -> str:
    sentences = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
                 for i, s in enumerate(case.message.sentences)]
    return (PROMPT.replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                  .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                  .replace("{{message_json}}", json.dumps(sentences, indent=2))
                  .replace("{{message_index}}", "0"))


def run_case(case: JudgeCase, model: str = MODEL) -> dict:
    prompt = build_prompt(case)
    start = time.time()
    resp = client.messages.create(model=model, max_tokens=4000,
                                  messages=[{"role": "user", "content": prompt}])
    answer = "".join(b.text for b in resp.content if b.type == "text").strip()
    exp = expected_pairs(case)
    try:
        g = grade(exp, parse_reply(answer))
        error = None
    except Exception as e:  # unusable reply: keep the raw answer and mark the case failed
        g = {**grade(exp, frozenset()), "passed": False}
        error = f"{type(e).__name__}: {e}"[:200]
    return {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "case_id": case.id, "category": case.category,
            "model": model, "answer": answer, "stop_reason": resp.stop_reason,
            "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
            "latency_s": round(time.time() - start, 2),
            "cost_usd": (resp.usage.input_tokens * PRICES[model][0]
                         + resp.usage.output_tokens * PRICES[model][1]) / 1e6,
            "expected": sorted(exp), "passed": g["passed"], "missing": g["missing"], "extra": g["extra"],
            "parse_error": error}


def main(ids: list[str], model: str = MODEL, tag: str = ""):
    cases = [JudgeCase(**c) for c in load("judge_cases.json")]
    cases = [c for c in cases if not ids or c.id in ids]
    if not cases:
        sys.exit("no matching cases")
    path = ROOT / "outputs" / f"judge_eval_{time.strftime('%Y-%m-%d')}{'_' + tag if tag else ''}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for case in cases:
            row = run_case(case, model)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{row['case_id']:4} {row['category']:20} {'pass' if row['passed'] else 'FAIL'}  "
                  f"{row['input_tokens']}+{row['output_tokens']} tokens  {row['latency_s']}s", flush=True)
    print(f"logged {len(cases)} case(s) to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    args = sys.argv[1:]
    model = MODEL
    if "--model" in args:
        i = args.index("--model")
        model = args[i + 1]
        del args[i:i + 2]
    tag = ""
    if "--tag" in args:
        i = args.index("--tag")
        tag = args[i + 1]
        del args[i:i + 2]
    if model not in PRICES:
        sys.exit(f"no price for {model}; add it to PRICES")
    main(args, model, tag)
