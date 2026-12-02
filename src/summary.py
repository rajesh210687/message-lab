"""Summary for marketing, saved to outputs/summary_<brief>.md.

The winning message and the score tables are written by code, so the approved wording is
never touched by a model. One AI call writes the short "why it won / runner-up" prose.
Exits with no winner (returned to marketing, all escalated) use a code-only template.
"""
import json
import time
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MODEL
from log import log_call
from panel import CRITERIA, message_text
from schemas import Brief, Finding, Message, PanelScore

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "outputs"


def _header(brief: Brief, outcome: str) -> list[str]:
    return [f"# Summary: {brief.id}", "",
            f"**Objective:** {brief.objective}  ", f"**Audience:** {brief.audience} ({brief.channel})  ",
            f"**Outcome:** {outcome}", ""]


def _findings_block(findings: list[Finding]) -> list[str]:
    out = []
    for f in findings:
        where = f"message {f.message_index + 1}, " if f.message_index >= 0 else ""
        out.append(f"- [{f.source}] {f.rule} ({where}{f.location}): {f.fix}")
    return out


def _save(brief: Brief, lines: list[str]) -> Path:
    OUT.mkdir(exist_ok=True)
    path = OUT / f"summary_{brief.id}.md"
    path.write_text("\n".join(lines).rstrip("\n") + "\n")
    return path


def write_early_summary(brief: Brief, status: str, findings: list[Finding],
                        messages: list[Message] | None = None) -> Path:
    """Code-only summary for exits with no winner."""
    if status == "return_to_marketing":
        lines = _header(brief, "returned to marketing. Nothing was written.")
        lines += ["## Why it was returned", "",
                  "The brief itself asks for something that no compliant message can deliver. "
                  "Change the brief and send it again.", ""]
        lines += _findings_block(findings)
    else:
        lines = _header(brief, "escalated for human review. No message is ready to send.")
        lines += ["## Findings", ""] + _findings_block(findings)
        if messages:
            lines += ["", "## Drafts (none is ready to send)", ""]
            for i, m in enumerate(messages):
                lines += [f"**Message {i + 1} ({m.angle})**", "", f"> {message_text(m)}", ""]
    return _save(brief, lines)


def write_summary(brief: Brief, messages: list[Message], ranking: list[dict],
                  scores: list[PanelScore], findings: list[Finding]) -> Path:
    """Summary with a winner. `ranking` comes from panel.rank_messages (best first)."""
    winner = ranking[0]
    escalated = sorted({f.message_index for f in findings if f.message_index >= 0})
    outcome = f"pass. Recommended: message {winner['message_index'] + 1} ({winner['angle']})."
    if escalated:
        outcome += f" {len(escalated)} other draft(s) escalated."
    lines = _header(brief, outcome)
    lines += ["## Recommended message", "", f"> {message_text(messages[winner['message_index']])}", ""]

    # ranking and per-reviewer scores, from code
    lines += ["## Ranking", "", "| Rank | Message | Angle | Average score | Claims cited | Words | Note |",
              "|---|---|---|---|---|---|---|"]
    for r in ranking:
        avg = r["average"] if r["average"] is not None else "not scored"
        lines.append(f"| {r['rank']} | {r['message_index'] + 1} | {r['angle']} | {avg} | "
                     f"{r['claims']} | {r['words']} | {r['tie_note'] or '-'} |")
    if scores:
        lines += ["", "Scores are clarity / relevance / persuasiveness, each 1 to 5.", "",
                  "| Message | " + " | ".join(sorted({s.reviewer for s in scores})) + " |",
                  "|---|" + "---|" * len({s.reviewer for s in scores})]
        for r in ranking:
            cells = []
            for rev in sorted({s.reviewer for s in scores}):
                s = next(x for x in scores if x.message_index == r["message_index"] and x.reviewer == rev)
                cells.append(f"{s.clarity} / {s.relevance} / {s.persuasiveness}")
            lines.append(f"| {r['message_index'] + 1} | " + " | ".join(cells) + " |")

    # one AI call: why it won, runner-up
    lines += ["", _prose(brief, messages, ranking, scores), ""]

    if escalated:
        lines += ["## Escalated messages", ""]
        for i in escalated:
            lines += [f"**Message {i + 1} ({messages[i].angle})**", ""]
            lines += _findings_block([f for f in findings if f.message_index == i]) + [""]
    return _save(brief, lines)


def _prose(brief, messages, ranking, scores) -> str:
    ranking_json = [{**r, "message_text": message_text(messages[r["message_index"]])} for r in ranking]
    reviews = [{"message": s.message_index + 1, "reviewer": s.reviewer,
                **{c: getattr(s, c) for c in CRITERIA},
                "reasons": {c: getattr(s, f"{c}_reason") for c in CRITERIA}} for s in scores]
    prompt = ((ROOT / "prompts" / "summary.md").read_text()
              .replace("{{brief_json}}", brief.model_dump_json(indent=2, exclude={"expected", "planted_issue"}))
              .replace("{{ranking_json}}", json.dumps(ranking_json, indent=2))
              .replace("{{reviews_json}}", json.dumps(reviews, indent=2) if reviews else "none (only one message passed)"))
    start = time.time()
    try:
        resp = client.messages.create(model=MODEL, max_tokens=2000,
                                      messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in resp.content if b.type == "text").strip()
        log_call("summary", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
                 input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                 latency_s=round(time.time() - start, 2))
        return text
    except Exception as e:      # the file still has the winner and the tables
        return f"## Why it won\n\n(Summary text unavailable: {type(e).__name__}.)"
