"""Panel: three reviewer personas score each compliant message, then the messages are ranked.

Each reviewer scores clarity, relevance and persuasiveness from 1 to 5, with a one-line reason.
Ranking averages every score for a message. A tie goes to the simpler message: fewer
distinct claims first, then fewer words.
"""
import json
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from anthropic import Anthropic
from dotenv import load_dotenv

from config import MODEL
from log import log_call
from schemas import Brief, Message, PanelScore

load_dotenv()
client = Anthropic()
ROOT = Path(__file__).resolve().parent.parent

REVIEWERS = ["gp", "endocrinologist", "patient_advocate"]
CRITERIA = ("clarity", "relevance", "persuasiveness")


def message_text(message: Message) -> str:
    return " ".join(s.text for s in message.sentences)


def review(brief: Brief, message: Message, message_index: int, reviewer: str) -> PanelScore:
    """One reviewer scores one message. Retries once if the reply is not valid."""
    tpl = (ROOT / "prompts" / "panel" / f"{reviewer}.md").read_text()
    prompt = (tpl.replace("{{audience}}", brief.audience)
                 .replace("{{objective}}", brief.objective)
                 .replace("{{channel}}", brief.channel)
                 .replace("{{message_text}}", message_text(message)))
    last_error = None
    for attempt in (1, 2):
        start = time.time()
        resp = client.messages.create(model=MODEL, max_tokens=2000,
                                      messages=[{"role": "user", "content": prompt}])
        text = "".join(b.text for b in resp.content if b.type == "text")
        log_call("panel", brief_id=brief.id, model=MODEL, prompt=prompt, response=text,
                 input_tokens=resp.usage.input_tokens, output_tokens=resp.usage.output_tokens,
                 latency_s=round(time.time() - start, 2), reviewer=reviewer,
                 message_index=message_index, attempt=attempt)
        try:
            data = json.loads(text[text.find("{"): text.rfind("}") + 1])
            flat = {"reviewer": reviewer, "message_index": message_index}
            for c in CRITERIA:
                flat[c] = data[c]["score"]
                flat[f"{c}_reason"] = data[c]["reason"]
            return PanelScore(**flat)       # validates the 1 to 5 range and the reasons
        except (ValueError, KeyError, TypeError) as e:     # includes JSON and pydantic validation errors
            last_error = e
    raise ValueError(f"{reviewer} returned an invalid score twice: {last_error}")


def run_panel(brief: Brief, indexed_messages: list[tuple[int, Message]]) -> list[PanelScore]:
    """Send every message to every reviewer (in parallel). Returns one score set per pair."""
    jobs = [(i, m, r) for i, m in indexed_messages for r in REVIEWERS]
    with ThreadPoolExecutor(max_workers=6) as pool:
        return list(pool.map(lambda j: review(brief, j[1], j[0], j[2]), jobs))


def rank_messages(indexed_messages: list[tuple[int, Message]], scores: list[PanelScore]) -> list[dict]:
    """Rank messages, best first.

    Average = mean of every score a message received. On equal averages the simpler message
    wins: fewer distinct claim IDs, then fewer words, then the lower message index.
    """
    by_msg = defaultdict(list)
    for s in scores:
        by_msg[s.message_index].append(s)

    rows = []
    for idx, m in indexed_messages:
        ss = by_msg.get(idx, [])
        total = sum(s.total for s in ss)
        rows.append({
            "message_index": idx,
            "angle": m.angle,
            "n_scores": len(ss) * len(CRITERIA),
            "total": total,
            "average": round(total / (len(ss) * len(CRITERIA)), 2) if ss else None,
            "claims": len({s.claim_id for s in m.sentences if s.claim_id}),
            "words": sum(len(s.text.split()) for s in m.sentences),
        })
    # Every message has the same number of scores, so totals compare exactly.
    rows.sort(key=lambda r: (-r["total"], r["claims"], r["words"], r["message_index"]))

    for pos, r in enumerate(rows):
        r["rank"] = pos + 1
        r["tie_note"] = ""
        if pos > 0 and r["total"] == rows[pos - 1]["total"]:
            prev = rows[pos - 1]
            r["tie_note"] = ("tied with the message above; ranked lower because it cites more claims"
                             if r["claims"] > prev["claims"] else
                             "tied with the message above; ranked lower because it is longer"
                             if r["words"] > prev["words"] else
                             "tied with the message above; ranked lower because it came later")
    return rows
