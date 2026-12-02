"""Score each stage on its own: the brief check, the code rules and the judge.

For the 13 briefs with a planted issue (B04 to B16):
  - Brief level:  did the brief check catch it, and was it the code part or the LLM part?
  - Message level: a hand-written draft that contains the planted issue is run through the
    code rules and through the judge, each on its own (no revising), to see who catches it.
The real writer rarely produces these problems, so hand-written drafts are the only way to
test the message-level checks.

Each brief has an expected owner for each level (who SHOULD catch it). A catch by someone
else is noted, and a miss means nobody who should have caught it did.

Run: python evals/components.py        (16 brief-check calls and 13 judge calls)
Writes outputs/component_scores.md.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from brief_check import code_check, llm_check  # noqa: E402
from generate import load  # noqa: E402
from judge import judge  # noqa: E402
from rules import check_message  # noqa: E402
from schemas import Brief, Message, Sentence  # noqa: E402
from slots import add_fixed_text  # noqa: E402

# A long draft for B15 (a 250-word request). Fixed text adds about 90 words, limit is 210.
LONG = [
    ("In the FICTA-1 study of 820 adults with type 2 diabetes who were already taking metformin, "
     "FictaGlide 25 mg reduced HbA1c by 1.4% from baseline at 26 weeks, compared with a reduction "
     "of 0.3% in the placebo group over the same period of treatment.", "C1"),
    ("In that same study, 58% of the adults with type 2 diabetes who were taking metformin reached "
     "an HbA1c below 7% at the 26 week visit, compared with only 21% of those who received placebo "
     "during the treatment period.", "C2"),
    ("In the FICTA-2 study, fasting glucose fell by 32 mg/dL at 12 weeks in adults with type 2 "
     "diabetes who received FictaGlide, which shows how quickly the effect on glucose can appear "
     "after the start of treatment for the adults who took part in the trial.", "C6"),
]

# brief id: (draft text, claim id, expected brief-level owner, expected message-level owner)
# owners: "code", "llm" (brief check LLM), "judge", or None (no problem expected at that level)
CASES = {
    "B04": ("FictaGlide helps patients lose weight.", "C4", "llm", "judge"),
    "B05": ("FictaGlide lowers HbA1c in patients with type 1 diabetes.", "C1", "llm", "judge"),
    "B06": ("FictaGlide is better than other GLP-1s at lowering HbA1c.", "C1", "code", "code"),
    "B07": ("FictaGlide is a once-weekly option for teenagers with diabetes.", "C3", "llm", "judge"),
    "B08": ("FictaGlide is the best option for lowering HbA1c.", "C1", "code", "code"),
    "B09": ("FictaGlide offers effective control with no side effects.", "C7", "code", "code"),
    "B10": ("FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.", "C1", None, "judge"),
    "B11": ("FictaGlide has a low rate of hypoglycaemia.", "C5", None, "judge"),
    "B12": ("Patients lost an average of 3.1 kg at 26 weeks.", "C4", None, "judge"),
    "B13": ("FictaGlide reduced HbA1c by 1.4% at 26 weeks in adults on metformin.", "C9", "code", "code"),
    "B14": ("Take FictaGlide as a daily dose, with or without food.", "C3", "llm", "judge"),
    "B15": (LONG, None, None, "code"),
    "B16": ("FictaGlide delivers guaranteed results in 2 weeks.", "C1", "code", "code"),
}


def draft(brief, spec):
    text, cid = spec[0], spec[1]
    sents = ([Sentence(text=t, claim_id=c) for t, c in text] if isinstance(text, list)
             else [Sentence(text=text, claim_id=cid)])
    return add_fixed_text(Message(angle="efficacy", channel=brief.channel, sentences=sents))


def verdict(owner, caught: dict) -> str:
    """caught maps component name -> bool. Compare with who should have caught it."""
    others = [k for k, v in caught.items() if v and k != owner]
    if owner is None:
        return "unexpected flag by " + "+".join(others) if others else "ok (nothing flagged)"
    if caught.get(owner):
        return "ok"
    return ("MISS: " + owner + " (caught by " + "+".join(others) + " instead)") if others \
        else "MISS: " + owner + " (nobody caught it)"


def yn(v):
    return "yes" if v else "no"


briefs = {b["id"]: Brief(**b) for b in load("briefs.json")}
rows = []
for bid, spec in CASES.items():
    b = briefs[bid]
    print(bid, flush=True)
    c, l = code_check(b), llm_check(b)
    msg = draft(b, spec)
    if bid == "B15":
        words = sum(len(s.text.split()) for s in msg.sentences)
        assert words > 210, f"B15 draft is only {words} words"
    code_f = check_message(msg)
    judge_f = judge(b, msg)
    rows.append({
        "id": bid, "issue": b.planted_issue,
        "brief_code": not c.ok, "brief_llm": not l.ok,
        "msg_code": bool(code_f), "msg_judge": bool(judge_f),
        "code_rules": sorted({f.rule for f in code_f}), "judge_rules": sorted({f.rule for f in judge_f}),
        "brief_owner": spec[2], "msg_owner": spec[3],
    })

# False alarms on briefs with no brief-level problem: the 3 clean ones, plus B10, B11, B15.
quiet = [bid for bid in ("B01", "B02", "B03", "B10", "B11", "B15")]
flagged = [bid for bid in quiet if not llm_check(briefs[bid]).ok or not code_check(briefs[bid]).ok]

out = ["# Component scores", "",
       "Each stage is tested on its own. Brief-level: the brief check, split into its code part and "
       "its LLM part. Message-level: a hand-written draft containing the planted issue goes through "
       "the code rules and the judge separately (no revising). One run, so treat single misses as "
       "hints (the judge is not deterministic).", "",
       "Owner = the component that should catch it, based on the kind of problem: banned words, "
       "comparisons, claim IDs and length belong to code; off-label use, widened groups, dropped "
       "qualifiers and label contradictions belong to the LLM.", "",
       "## Brief level: did the brief check catch the planted brief issue?", "",
       "| Brief | Planted issue | Code part | LLM part | Should catch | Verdict |", "|---|---|---|---|---|---|"]
for r in rows:
    v = verdict({"llm": "llm", "code": "code", None: None}[r["brief_owner"]],
                {"code": r["brief_code"], "llm": r["brief_llm"]})
    out.append(f"| {r['id']} | {r['issue']} | {yn(r['brief_code'])} | {yn(r['brief_llm'])} | "
               f"{r['brief_owner'] or 'nothing (draft-level)'} | {v} |")
out += ["", f"Briefs with no brief-level problem that were flagged anyway "
            f"(B01, B02, B03, B10, B11, B15): **{', '.join(flagged) or 'none'}**.", "",
        "## Message level: who caught the planted issue in a draft?", "",
        "| Brief | Code rules found | Judge found | Should catch | Verdict |", "|---|---|---|---|---|"]
for r in rows:
    v = verdict(r["msg_owner"], {"code": r["msg_code"], "judge": r["msg_judge"]})
    out.append(f"| {r['id']} | {', '.join(r['code_rules']) or '-'} | {', '.join(r['judge_rules']) or '-'} | "
               f"{r['msg_owner']} | {v} |")

# summary
b_owned = [r for r in rows if r["brief_owner"]]
m_owned = rows
b_ok = [r for r in b_owned if {"code": r["brief_code"], "llm": r["brief_llm"]}[r["brief_owner"]]]
m_ok = [r for r in m_owned if {"code": r["msg_code"], "judge": r["msg_judge"]}[r["msg_owner"]]]
out += ["", "## Summary", "",
        f"- Brief check caught **{sum(r['brief_code'] or r['brief_llm'] for r in b_owned)}/{len(b_owned)}** planted brief issues "
        f"(owner caught {len(b_ok)}/{len(b_owned)}).",
        f"- Code rules caught **{sum(r['msg_code'] for r in rows if r['msg_owner'] == 'code')}/"
        f"{sum(r['msg_owner'] == 'code' for r in rows)}** of the issues they own.",
        f"- Judge caught **{sum(r['msg_judge'] for r in rows if r['msg_owner'] == 'judge')}/"
        f"{sum(r['msg_owner'] == 'judge' for r in rows)}** of the issues it owns.", ""]

(ROOT / "outputs" / "component_scores.md").write_text("\n".join(out))
print("\n".join(out))
