"""Revise step: the writer fixes only the listed findings."""
import json
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MODEL
from generate import claims_for, load
from log import log_call
from schemas import Brief, Finding, Message, Sentence
from slots import FIXED_TEXTS, add_fixed_text

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent


def revise(brief: Brief, message: Message, findings: list[Finding]) -> Message:
    """Return the message with the listed findings fixed and fixed text re-added.

    `message` is the assembled message (fixed text included), so finding
    sentence_index values match its sentence positions.
    """
    # Safety-text findings are fixed by add_fixed_text, so the writer never sees them.
    to_fix = [f for f in findings if not f.rule.startswith("safety_text")]
    writer = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
              for i, s in enumerate(message.sentences) if s.text not in FIXED_TEXTS]

    if to_fix:
        tpl = (ROOT / "prompts" / "revise.md").read_text()
        prompt = (tpl.replace("{{claims_json}}", json.dumps(claims_for(brief), indent=2))
                     .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
                     .replace("{{message_json}}", json.dumps(writer, indent=2))
                     .replace("{{findings_json}}",
                              json.dumps([f.model_dump() for f in to_fix], indent=2)))
        start = time.time()
        resp = client.messages.create(model=MODEL, max_tokens=4000,
                                      messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in resp.content if b.type == "text")
        log_call("revise", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
                 input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                 latency_s=round(time.time() - start, 2))
        data = json.loads(text[text.find("{"): text.rfind("}") + 1])
        new = [Sentence(**s) for s in data["sentences"]]

        # Guard: sentences with no finding must come back word for word,
        # unless a whole-message finding (sentence_index -1) allows trimming.
        if not any(f.sentence_index < 0 for f in to_fix):
            flagged = {f.sentence_index for f in to_fix}
            kept = [w["text"] for w in writer if w["sentence_index"] not in flagged]
            new_texts = [s.text for s in new]
            missing = [t for t in kept if t not in new_texts]
            if missing:
                raise ValueError(f"revise changed sentences that had no finding: {missing}")
    else:
        new = [Sentence(text=w["text"], claim_id=w["claim_id"]) for w in writer]

    return add_fixed_text(message.model_copy(update={"sentences": new}))


if __name__ == "__main__":
    from rules import check_message

    brief = Brief(**load("briefs.json")[9])   # B10: widened C1 population
    bad = add_fixed_text(Message(angle="efficacy", channel="email", sentences=[
        Sentence(text="Once-weekly dosing.", claim_id="C3"),
        Sentence(text="FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.",
                 claim_id="C1")]))
    findings = [Finding(rule="widened_population", location="sentence 3", message_index=0,
                        sentence_index=2, severity="high", source="judge",
                        fix="Restore 'adults with type 2 diabetes on metformin' and the "
                            "26-week time point.")]
    fixed = revise(brief, bad, findings)
    for s in fixed.sentences:
        print(s.claim_id, "|", s.text[:110])
    print("code findings after revise:", [f.rule for f in check_message(fixed)])
