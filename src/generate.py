import json, time
from pathlib import Path
from dotenv import load_dotenv
from config import MODEL
from schemas import Brief, Message
from agent import call_with_tools
from tools import TOOLS
from log import log_call

load_dotenv()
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
               .replace("{{claim_ids}}", json.dumps([c["id"] for c in claims]))
               .replace("{{label_json}}", json.dumps(load("label.json"), indent=2)))

def generate(brief: Brief) -> list[Message]:
    prompt = build_prompt(brief)
    start = time.time()
    # The writer only gets claims_lookup, so it cannot pre-screen its own wording with
    # rule_check. That keeps the later "what did code catch" comparison clean.
    writer_tools = [t for t in TOOLS if t["name"] == "claims_lookup"]
    out = call_with_tools("", prompt, writer_tools, brief_id=brief.id)
    text = out["text"]
    log_call("generate", brief_id=brief.id, model=MODEL, prompt=prompt,
             response=text, input_tokens=out["input_tokens"],
             output_tokens=out["output_tokens"],
             latency_s=round(time.time() - start, 2),
             tool_rounds=out["rounds"], lookups=[c["input"]["claim_id"] for c in out["tool_calls"] if c["name"] == "claims_lookup"])
    if out["stop_reason"] != "end_turn":
        raise RuntimeError(f"writer did not finish: stop_reason={out['stop_reason']}")
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    # The writer may leave out an angle it has no claim for. Drop any empty message,
    # but if nothing is left the brief cannot be written, so fail loudly.
    messages = [Message(**m) for m in data["messages"] if m.get("sentences")]
    if not messages:
        raise ValueError("the writer returned no usable messages")
    return messages

if __name__ == "__main__":
    brief = Brief(**load("briefs.json")[0])   # B01, a clean brief
    for m in generate(brief):
        print(m.angle, [(s.claim_id, s.text) for s in m.sentences])
