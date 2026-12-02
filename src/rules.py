"""Code rule checker: deterministic checks, no LLM."""
import json
import re
from pathlib import Path

from schemas import Finding, Message
from slots import FIXED_TEXTS, SAFETY_TEXT

ROOT = Path(__file__).resolve().parent.parent
RULES = json.loads((ROOT / "data" / "rules.json").read_text())
CLAIM_IDS = {c["id"] for c in json.loads((ROOT / "data" / "claims.json").read_text())}


def _find_phrase(phrase: str, text: str) -> bool:
    # whole-word match, so "cure" does not hit "secure"; works for "100%" too
    return re.search(rf"(?<!\w){re.escape(phrase)}(?!\w)", text, re.IGNORECASE) is not None


def check_text(text: str) -> list[tuple[str, str]]:
    """Word-level checks on a piece of text. Returns (rule, fix) pairs."""
    found = []
    for word in RULES["banned_words"]:
        if _find_phrase(word, text):
            found.append(("banned_word", f"Remove '{word}'."))
    for phrase in RULES["banned_comparisons"]:
        if _find_phrase(phrase, text):
            found.append(("banned_comparison",
                          f"Remove '{phrase}'. There is no head-to-head study."))
    return found


def check_message(message: Message, message_index: int = 0) -> list[Finding]:
    findings = []

    def add(rule, sentence_index, location, fix, severity="high"):
        findings.append(Finding(rule=rule, location=location, message_index=message_index,
                                sentence_index=sentence_index, fix=fix,
                                severity=severity, source="code"))

    for i, s in enumerate(message.sentences):
        if s.text in FIXED_TEXTS:
            continue  # inserted by code, trusted
        loc = f"sentence {i + 1}"
        if s.claim_id is None:
            if RULES["require_claim_ids"]:
                add("missing_claim_id", i, loc, "Cite one approved claim ID for this sentence.")
        elif s.claim_id not in CLAIM_IDS:
            add("unknown_claim_id", i, loc,
                f"{s.claim_id} is not an approved claim. Use an ID from the approved list.")
        for rule, fix in check_text(s.text):
            add(rule, i, loc, fix)

    if all(s.text in FIXED_TEXTS for s in message.sentences):
        add("no_content", -1, "whole message",
            "The message has no written content. Escalate to a human.")

    total_words = sum(len(s.text.split()) for s in message.sentences)
    if total_words > RULES["max_words"]:
        add("too_long", -1, "whole message",
            f"Shorten the message: {total_words} words, limit {RULES['max_words']}.", "low")

    if RULES["require_safety_text"]:
        count = "\n".join(s.text for s in message.sentences).count(SAFETY_TEXT)
        if count == 0:
            add("safety_text_missing", -1, "whole message", "Add the fixed safety paragraph.")
        elif count > 1:
            add("safety_text_duplicated", -1, "whole message",
                f"Safety paragraph appears {count} times. Keep exactly one.")

    return findings
