"""Brief check: stop non-compliant briefs before any writing starts."""
import json
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MODEL
from generate import load
from log import log_call
from rules import CLAIM_IDS, RULES, _find_phrase
from schemas import Brief, BriefCheck

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent


def code_check(brief: Brief) -> BriefCheck:
    """Deterministic checks on the brief text and its claim IDs."""
    issues, changes = [], []
    text = f"{brief.objective} {brief.tone}"
    for word in RULES["banned_words"]:
        if _find_phrase(word, text):
            issues.append(f"The brief asks for banned wording: '{word}'.")
            changes.append(f"Remove '{word}' from the objective or tone.")
    for phrase in RULES["banned_comparisons"]:
        if _find_phrase(phrase, text):
            issues.append(f"The brief asks for a comparison: '{phrase}'.")
            changes.append("Remove the comparison. There is no head-to-head study.")
    for cid in brief.key_claims:
        if cid not in CLAIM_IDS:
            issues.append(f"The brief cites {cid}, which is not an approved claim.")
            changes.append(f"Replace {cid} with an approved claim ID (C1 to C7).")
    return BriefCheck(ok=not issues, issues=issues, suggested_changes=changes)


def llm_check(brief: Brief) -> BriefCheck:
    tpl = (ROOT / "prompts" / "brief_check.md").read_text()
    # The expected label and planted issue are test labels, so the model never sees them.
    brief_json = brief.model_dump_json(indent=2, exclude={"expected", "planted_issue"})
    prompt = (tpl.replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                 .replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                 .replace("{{brief_json}}", brief_json))
    start = time.time()
    resp = client.messages.create(model=MODEL, max_tokens=4000,
                                  messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    log_call("brief_check", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
             input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
             latency_s=round(time.time() - start, 2))
    return BriefCheck(**json.loads(text[text.find("{"): text.rfind("}") + 1]))


def check_brief(brief: Brief) -> BriefCheck:
    """Code rules first, then the LLM review. The brief is ok only if both agree."""
    c, l = code_check(brief), llm_check(brief)
    return BriefCheck(ok=c.ok and l.ok,
                      issues=c.issues + l.issues,
                      suggested_changes=c.suggested_changes + l.suggested_changes)
