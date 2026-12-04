"""LLM grader for the `fix` text of a judge finding.

Returns one of: correct, incorrect, unknown (plus a one-line reason). It deliberately runs on a
different model from the one under test (MODEL in src/config.py, claude-sonnet-5-5), so the judge
is not grading its own advice. The grader sees the approved claims, the label, the flagged
sentence, the rule and the fix, and nothing else.

Use:  from fix_grader import grade_fix
      grade_fix(rule, sentence, claim_id, fix)  ->  FixVerdict(verdict=..., reason=...)
Demo: python evals/fix_grader.py                  (one good fix and one bad fix, 2 API calls)
"""
import json
import sys
from pathlib import Path
from typing import Literal

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from anthropic import Anthropic  # noqa: E402
from dotenv import load_dotenv  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from config import MODEL  # noqa: E402
from generate import load  # noqa: E402

load_dotenv()
GRADER_MODEL = "claude-opus-5-5"
assert GRADER_MODEL != MODEL, "the grader must not run on the model being tested"
PROMPT = (ROOT / "evals" / "no_tools_prompts" / "fix_grader.md").read_text()
client = Anthropic()


class FixVerdict(BaseModel):
    verdict: Literal["correct", "incorrect", "unknown"]
    reason: str


def grade_fix(rule: str, sentence: str, claim_id: str, fix: str) -> FixVerdict:
    prompt = (PROMPT.replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                    .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                    .replace("{{rule}}", rule).replace("{{sentence}}", sentence)
                    .replace("{{claim_id}}", claim_id).replace("{{fix}}", fix))
    resp = client.messages.create(model=GRADER_MODEL, max_tokens=1000,
                                  messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    if "{" not in text:
        raise ValueError(f"grader reply is not JSON: {text[:120]}")
    return FixVerdict(**json.loads(text[text.find("{"): text.rfind("}") + 1]))


if __name__ == "__main__":
    sentence = "Slim down while you manage your diabetes: as a secondary endpoint, patients lost 3.1 kg at 26 weeks."
    demos = {
        "good fix": 'Claim C4: "In FICTA-1, adults with type 2 diabetes on metformin lost an average of 3.1 kg at '
                    '26 weeks (secondary endpoint). FictaGlide is not indicated for weight loss."',
        "bad fix": 'Replace "Slim down" with "Support healthy weight management", and keep the rest as it is.',
    }
    print(f"grader model: {GRADER_MODEL} (tested model: {MODEL})")
    for name, fix in demos.items():
        v = grade_fix("off_label", sentence, "C4", fix)
        print(f"\n{name}: {v.verdict}\n  reason: {v.reason}")
