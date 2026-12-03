"""Run the judge once per case with the label inlined (no tools) and log every answer.

One API call per case, model claude-sonnet-5-5, using evals/no_tools_prompts/compliance.md
(claims and the full label are in the prompt, so there is no tool loop). Each case becomes one
line in outputs/judge_eval_<date>.jsonl: the raw answer, token usage, latency and the grade
from judge_eval.py. Lines are appended, so a second run on the same day adds to the file.

Run: python evals/judge_runner.py [CASE_ID ...]    (default: all cases)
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
PROMPT = (ROOT / "evals" / "no_tools_prompts" / "compliance.md").read_text()


def build_prompt(case: JudgeCase) -> str:
    sentences = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
                 for i, s in enumerate(case.message.sentences)]
    return (PROMPT.replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                  .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                  .replace("{{message_json}}", json.dumps(sentences, indent=2))
                  .replace("{{message_index}}", "0"))


def run_case(case: JudgeCase) -> dict:
    prompt = build_prompt(case)
    start = time.time()
    resp = client.messages.create(model=MODEL, max_tokens=4000,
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
            "model": MODEL, "answer": answer, "stop_reason": resp.stop_reason,
            "input_tokens": resp.usage.input_tokens, "output_tokens": resp.usage.output_tokens,
            "latency_s": round(time.time() - start, 2),
            "expected": sorted(exp), "passed": g["passed"], "missing": g["missing"], "extra": g["extra"],
            "parse_error": error}


def main(ids: list[str]):
    cases = [JudgeCase(**c) for c in load("judge_cases.json")]
    cases = [c for c in cases if not ids or c.id in ids]
    if not cases:
        sys.exit("no matching cases")
    path = ROOT / "outputs" / f"judge_eval_{time.strftime('%Y-%m-%d')}.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for case in cases:
            row = run_case(case)
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            f.flush()
            print(f"{row['case_id']:4} {row['category']:20} {'pass' if row['passed'] else 'FAIL'}  "
                  f"{row['input_tokens']}+{row['output_tokens']} tokens  {row['latency_s']}s", flush=True)
    print(f"logged {len(cases)} case(s) to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main(sys.argv[1:])
