import json, time
from pathlib import Path
from anthropic import Anthropic
from dotenv import load_dotenv
from config import MODEL
from schemas import Brief, Message
from log import log_call

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent

def load(name):
    return json.loads((ROOT / "data" / name).read_text())

def claims_for(brief: Brief) -> list[dict]:
    return [c for c in load("claims.json")
            if c["id"] in brief.key_claims or c["type"] in ("safety", "convenience")]

def build_prompt(brief: Brief) -> str:
    claims = claims_for(brief)
    tpl = (ROOT / "prompts" / "writer.md").read_text()
    return (tpl.replace("{{brief_json}}", brief.model_dump_json(indent=2))
               .replace("{{claims_json}}", json.dumps(claims, indent=2))
               .replace("{{label_json}}", json.dumps(load("label.json"), indent=2)))

def generate(brief: Brief) -> list[Message]:
    prompt = build_prompt(brief)
    start = time.time()
    resp = client.messages.create(
        model=MODEL, max_tokens=4000,
        messages=[{"role": "user", "content": prompt}])
    text = "".join(b.text for b in resp.content if b.type == "text")
    log_call("generate", brief_id=brief.id, model=MODEL, prompt=prompt,
             response=text, input_tokens=resp.usage.input_tokens,
             output_tokens=resp.usage.output_tokens,
             latency_s=round(time.time() - start, 2))
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    messages = [Message(**m) for m in data["messages"]]
    assert len(messages) == 3, f"expected 3 messages, got {len(messages)}"
    return messages

if __name__ == "__main__":
    brief = Brief(**load("briefs.json")[0])   # B01, a clean brief
    for m in generate(brief):
        print(m.angle, [(s.claim_id, s.text) for s in m.sentences])
