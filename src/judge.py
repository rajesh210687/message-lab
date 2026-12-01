"""Compliance judge: an LLM review for the problems a word list cannot catch."""
import json
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MODEL
from generate import load
from log import log_call
from schemas import Brief, Finding, Message

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent


def judge(brief: Brief, message: Message, message_index: int = 0) -> list[Finding]:
    """Return judge findings for one assembled message (empty list if none)."""
    sentences = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
                 for i, s in enumerate(message.sentences)]
    tpl = (ROOT / "prompts" / "compliance.md").read_text()
    prompt = (tpl.replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
                 .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                 .replace("{{message_json}}", json.dumps(sentences, indent=2))
                 .replace("{{message_index}}", str(message_index)))
    start = time.time()
    resp = client.messages.create(model=MODEL, max_tokens=4000,
                                  messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text").strip()
    log_call("judge", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
             input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
             latency_s=round(time.time() - start, 2))
    if "{" not in text:
        # The model sometimes adds commentary before its verdict, so accept it at the end.
        if text.lower().rstrip(". ").endswith("no changes needed"):
            return []
        raise ValueError(f"judge reply is neither JSON nor 'no changes needed': {text[:200]}")
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    return [Finding(**{**f, "message_index": message_index, "source": "judge"})
            for f in data["findings"]]
