"""Save one brief's messages before and after the loop to outputs/reflection_demo.md.

Run: python evals/reflection_demo.py [BRIEF_ID]     (default B10)
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import pipeline  # noqa: E402
from generate import generate, load  # noqa: E402
from schemas import Brief, Message, Sentence  # noqa: E402
from slots import add_fixed_text  # noqa: E402

brief_id = sys.argv[1] if len(sys.argv) > 1 else "B10"
brief = next(Brief(**b) for b in load("briefs.json") if b["id"] == brief_id)

rounds_log = {}   # message index -> list of findings per check
_orig_check = pipeline.check


def recording_check(brief, message, index):
    findings = _orig_check(brief, message, index)
    rounds_log.setdefault(index, []).append(findings)
    return findings


pipeline.check = recording_check

# The real writer produced clean first drafts for B10 (0 revision rounds), so the demo
# uses hand-written drafts that a careless writer might produce.
HAND_DRAFTS = {
    "B10": [
        ("efficacy", [("FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.", "C1"),
                      ("It is the best option for HbA1c control.", "C1")]),
        ("convenience", [("Once-weekly dosing, guaranteed to fit every patient's routine.", "C3")]),
        ("safety", [("FictaGlide has a low rate of hypoglycaemia.", "C5"),
                    ("Side effects are mild.", "C7")]),
    ],
}
if brief_id in HAND_DRAFTS:
    drafts = [Message(angle=a, channel=brief.channel,
                      sentences=[Sentence(text=x, claim_id=c) for x, c in sents])
              for a, sents in HAND_DRAFTS[brief_id]]
    source = "hand-written first drafts (the real writer's drafts for this brief were already clean)"
else:
    drafts = generate(brief)
    source = "first drafts from the writer"
before = [add_fixed_text(m) for m in drafts]
result = pipeline.process_messages(brief, drafts)


def writer_lines(message):
    from slots import FIXED_TEXTS
    return [f"- ({s.claim_id}) {s.text}" for s in message.sentences if s.text not in FIXED_TEXTS]


out = [f"# Reflection demo: {brief.id}", "",
       f"**Objective:** {brief.objective}  ",
       f"**Tone:** {brief.tone}  ",
       f"**Key claims:** {', '.join(brief.key_claims)}  ",
       f"**Planted issue:** {brief.planted_issue or 'none'}  ",
       f"**Expected:** {brief.expected}  ",
       f"**Drafts:** {source}  ",
       f"**Result:** {result.status} after up to {result.rounds} revision round(s)", "",
       "Fixed text (product line, dosing line, safety paragraph) is added by code to every "
       "message and is left out below. Only the writer's sentences are shown.", ""]

for i, (b, a) in enumerate(zip(before, result.messages)):
    out += [f"## Message {i + 1}: {b.angle}", "", "**Before (first draft)**", *writer_lines(b), ""]
    for r, findings in enumerate(rounds_log.get(i, [])):
        label = "First check" if r == 0 else f"Check after revision {r}"
        if not findings:
            out.append(f"**{label}:** no findings")
        else:
            out.append(f"**{label}:**")
            out += [f"- [{f.source}] {f.rule} @ {f.location}: {f.fix}" for f in findings]
        out.append("")
    changed = writer_lines(b) != writer_lines(a)
    out += ["**After (final)**" + ("" if changed else " (unchanged)"), *writer_lines(a), ""]

(ROOT / "outputs").mkdir(exist_ok=True)
(ROOT / "outputs" / "reflection_demo.md").write_text("\n".join(out))
print(f"{brief.id}: status={result.status} rounds={result.rounds}; "
      f"changed messages={sum(writer_lines(b) != writer_lines(a) for b, a in zip(before, result.messages))}/3")
