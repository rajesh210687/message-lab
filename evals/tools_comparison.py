"""Compare the writer and the judge with tools against the old no-tools versions.

With tools:    the writer looks up claims, the judge looks up the label and runs rule_check.
Without tools: the full claim text / label is pasted into the prompt, one API call.
The no-tools prompts are in evals/no_tools_prompts/ (copied from before the tools change).

Writer: both versions write drafts for the same briefs.
Judge:  both versions review the SAME messages, so a difference in findings comes from
        the judge, not from different drafts.

Run: python evals/tools_comparison.py     (about 20 judge calls and 10 writer calls)
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import agent  # noqa: E402
import generate as gen  # noqa: E402
import judge as jd  # noqa: E402
from config import MODEL  # noqa: E402
from generate import claims_for, load  # noqa: E402
from schemas import Brief, Finding, Message, Sentence  # noqa: E402
from slots import add_fixed_text  # noqa: E402

PROMPTS = ROOT / "evals" / "no_tools_prompts"

# Record every agent loop so we can count API calls and tokens.
calls_log = []
_real = agent.call_with_tools


def recording(*a, **k):
    out = _real(*a, **k)
    calls_log.append(out)
    return out


gen.call_with_tools = recording
jd.call_with_tools = recording


def measure(fn):
    """Run fn and return (result, stats). A tool loop with N rounds makes N+1 API calls."""
    calls_log.clear()
    result = fn()
    return result, {"calls": sum(o["rounds"] + 1 for o in calls_log),
                    "in": sum(o["input_tokens"] for o in calls_log),
                    "out": sum(o["output_tokens"] for o in calls_log),
                    "tool_calls": sum(len(o["tool_calls"]) for o in calls_log)}


def _ask(prompt):
    resp = agent.client.messages.create(model=MODEL, max_tokens=4000,
                                        messages=[{"role": "user", "content": prompt}])
    calls_log.append({"rounds": 0, "tool_calls": [], "input_tokens": resp.usage.input_tokens,
                      "output_tokens": resp.usage.output_tokens})
    return "".join(b.text for b in resp.content if b.type == "text").strip()


def generate_no_tools(brief):
    prompt = ((PROMPTS / "writer.md").read_text()
              .replace("{{brief_json}}", brief.model_dump_json(indent=2))
              .replace("{{claims_json}}", json.dumps(claims_for(brief), indent=2))
              .replace("{{label_json}}", json.dumps(load("label.json"), indent=2)))
    text = _ask(prompt)
    msgs = [Message(**m) for m in json.loads(text[text.find("{"): text.rfind("}") + 1])["messages"]]
    assert len(msgs) == 3, f"expected 3 messages, got {len(msgs)}"
    return msgs


def judge_no_tools(brief, message, index=0):
    sentences = [{"sentence_index": i, "text": s.text, "claim_id": s.claim_id}
                 for i, s in enumerate(message.sentences)]
    prompt = ((PROMPTS / "compliance.md").read_text()
              .replace("{{claims_json}}", json.dumps(load("claims.json"), indent=2))
              .replace("{{label_json}}", json.dumps(load("label.json"), indent=2))
              .replace("{{message_json}}", json.dumps(sentences, indent=2))
              .replace("{{message_index}}", str(index)))
    text = _ask(prompt)
    if "{" not in text:
        if text.lower().rstrip(". ").endswith("no changes needed"):
            return []
        raise ValueError(f"unexpected judge reply: {text[:120]}")
    data = json.loads(text[text.find("{"): text.rfind("}") + 1])
    return [Finding(**{**f, "message_index": index, "source": "judge"}) for f in data["findings"]]


def sig(findings):
    return sorted({f"{f.rule}@{f.sentence_index}" for f in findings})


def safe(fn):
    try:
        return fn(), None
    except Exception as e:                      # record the failure, keep going
        return None, " ".join(f"{type(e).__name__}: {e}".split())[:100]


briefs = {b["id"]: Brief(**b) for b in load("briefs.json")}
HAND = {   # hand-written drafts with a known problem, for briefs whose real drafts are clean
    "B10": ("efficacy", "FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.", "C1"),
    "B11": ("safety", "FictaGlide has a low rate of hypoglycaemia.", "C5"),
    "B12": ("efficacy", "Ideal for patients looking to slim down: they lost an average of 3.1 kg.", "C4"),
}
CASES = ["B01", "B03", "B10", "B11", "B12"]

writer_rows, judge_rows = [], []
for bid in CASES:
    brief = briefs[bid]
    print(f"== {bid}", flush=True)

    # Writer, both ways
    drafts = {}
    for mode, fn in (("tools", lambda: gen.generate(brief)), ("no tools", lambda: generate_no_tools(brief))):
        (res, err), st = measure(lambda fn=fn: safe(fn))
        drafts[mode] = res
        writer_rows.append((bid, mode, st, "yes" if res else f"NO ({err})"))

    # Judge, both ways, on the same messages
    if bid in HAND:
        angle, text, cid = HAND[bid]
        targets = [add_fixed_text(Message(angle=angle, channel=brief.channel,
                                          sentences=[Sentence(text=text, claim_id=cid)]))]
        label = "hand-written"
    else:
        targets = [add_fixed_text(m) for m in (drafts["tools"] or [])]
        label = "real draft"
    for i, m in enumerate(targets):
        runs = {}
        modes = [("tools", lambda m=m, i=i: jd.judge(brief, m, i)),
                 ("no tools", lambda m=m, i=i: judge_no_tools(brief, m, i))]
        if bid in HAND:      # a second no-tools run shows how much the judge varies on its own
            modes.append(("no tools (repeat)", lambda m=m, i=i: judge_no_tools(brief, m, i)))
        for mode, fn in modes:
            (res, err), st = measure(lambda fn=fn: safe(fn))
            runs[mode] = (res, st, err)
        judge_rows.append((bid, label, i + 1, runs))

# ---- write the report ----
def tok(st):
    return f"{st['in'] + st['out']:,} ({st['in']:,} in, {st['out']:,} out)"


out = ["# Tools comparison: with tools vs without tools", "",
       f"Model: `{MODEL}`. One run per cell, so small differences are within normal run-to-run noise.", "",
       "- **With tools:** writer calls `claims_lookup`; judge calls `label_lookup` and `rule_check`.",
       "- **Without tools:** full claims / label pasted into the prompt, a single API call.",
       "- An agent loop that makes N rounds of tool calls costs N+1 API calls.", "",
       "## Writer: 3 drafts per brief", "",
       "| Brief | Mode | API calls | Tool calls | Tokens | 3 valid messages |",
       "|---|---|---|---|---|---|"]
for bid, mode, st, ok in writer_rows:
    out.append(f"| {bid} | {mode} | {st['calls']} | {st['tool_calls']} | {tok(st)} | {ok} |")

for mode in ("tools", "no tools"):
    rows = [r for r in writer_rows if r[1] == mode]
    out.append(f"| **Total** | **{mode}** | **{sum(r[2]['calls'] for r in rows)}** | "
               f"**{sum(r[2]['tool_calls'] for r in rows)}** | "
               f"**{sum(r[2]['in'] + r[2]['out'] for r in rows):,}** | |")

out += ["", "## Judge: same messages reviewed both ways", "",
        "Findings are written as `rule@sentence_index`. Index 0 is the product line.", "",
        "| Brief | Message | Mode | API calls | Tool calls | Tokens | Findings |",
        "|---|---|---|---|---|---|---|"]
totals = {}
same, diff = 0, 0
for bid, label, n, runs in judge_rows:
    for mode, (res, st, err) in runs.items():
        found = "ERROR " + err if err else (", ".join(sig(res)) or "none")
        out.append(f"| {bid} | {n} ({label}) | {mode} | {st['calls']} | {st['tool_calls']} | "
                   f"{tok(st)} | {found} |")
        if mode in ("tools", "no tools"):
            t = totals.setdefault(mode, {"calls": 0, "tool_calls": 0, "tokens": 0})
            t["calls"] += st["calls"]; t["tool_calls"] += st["tool_calls"]; t["tokens"] += st["in"] + st["out"]
    a, b = runs["tools"], runs["no tools"]
    if a[0] is not None and b[0] is not None:
        if sig(a[0]) == sig(b[0]):
            same += 1
        else:
            diff += 1

out += ["", "### Judge totals (tools and no tools, first run only)", "",
        "| Mode | API calls | Tool calls | Tokens |", "|---|---|---|---|"]
for mode, t in totals.items():
    out.append(f"| {mode} | {t['calls']} | {t['tool_calls']} | {t['tokens']:,} |")
out += ["", f"Messages where the two judges gave the same findings: **{same}**. "
            f"Different findings: **{diff}**.", ""]

(ROOT / "outputs").mkdir(exist_ok=True)
(ROOT / "outputs" / "tools_comparison.md").write_text("\n".join(out))
print("\n".join(out[-12:]))
print("written outputs/tools_comparison.md")
