"""Compliance judge: an LLM review for the problems a word list cannot catch."""
import json
import time
from pathlib import Path

from dotenv import load_dotenv

from agent import call_with_tools
from config import MODEL
from generate import load
from log import log_call
from schemas import Brief, Finding, Message
from tools import TOOLS

load_dotenv()
ROOT = Path(__file__).resolve().parent.parent


def judge(brief: Brief, message: Message, message_index: int = 0) -> list[Finding]:
    """Return judge findings for one assembled message (empty list if none)."""
    sentences = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
                 for i, s in enumerate(message.sentences)]
    tpl = (ROOT / "prompts" / "compliance.md").read_text()
    prompt = (tpl.replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                 .replace("{{message_json}}", json.dumps(sentences, indent=2))
                 .replace("{{message_index}}", str(message_index)))
    start = time.time()
    # The judge fetches the label itself and screens each sentence with the word rules.
    judge_tools = [t for t in TOOLS if t["name"] in ("label_lookup", "rule_check")]
    out = call_with_tools("", prompt, judge_tools, brief_id=brief.id)
    text = out["text"].strip()
    log_call("judge", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
             input_tokens=out["input_tokens"], output_tokens=out["output_tokens"],
             latency_s=round(time.time() - start, 2), tool_rounds=out["rounds"],
             tools_used=[c["name"] for c in out["tool_calls"]])
    if out["stop_reason"] != "end_turn":
        raise RuntimeError(f"judge did not finish: stop_reason={out['stop_reason']}")
    if "{" not in text:
        # The model sometimes adds commentary before its verdict, so accept it at the end.
        if text.lower().rstrip(". ").endswith("no changes needed"):
            return []
        raise ValueError(f"judge reply is neither JSON nor 'no changes needed': {text[:200]}")
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    return [Finding(**{**f, "message_index": message_index, "source": "judge"})
            for f in data["findings"]]
