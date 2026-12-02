"""Pipeline: generate -> fixed text -> (code rules + judge -> revise) x up to 2 -> escalate."""
from itertools import zip_longest

from brief_check import check_brief, code_check
from config import MAX_REVISION_ROUNDS
from generate import generate, load
from judge import judge
from revise import revise
from rules import check_message
from schemas import Brief, Finding, Message, Result
from slots import add_fixed_text


def check(brief: Brief, message: Message, index: int) -> list[Finding]:
    return check_message(message, index) + judge(brief, message, index)


def process_message(brief: Brief, message: Message, index: int):
    """Check, then revise up to MAX_REVISION_ROUNDS times. Returns (message, findings, rounds)."""
    message = add_fixed_text(message)
    findings = check(brief, message, index)
    rounds = 0
    while findings and rounds < MAX_REVISION_ROUNDS:
        message = revise(brief, message, findings)
        rounds += 1
        findings = check(brief, message, index)
    return message, findings, rounds


def error_finding(index: int, where: str, error: Exception) -> Finding:
    return Finding(rule="pipeline_error", location=where, message_index=index, sentence_index=-1,
                   fix=f"{type(error).__name__}: {str(error)[:200]}. A human should review.",
                   severity="high", source="code")


def process_messages(brief: Brief, messages: list[Message]) -> Result:
    final, remaining, rounds = [], [], 0
    for i, m in enumerate(messages):
        try:
            m, findings, r = process_message(brief, m, i)
        except Exception as e:           # a bad reply must escalate this message, not stop the run
            m, findings, r = add_fixed_text(m), [error_finding(i, f"message {i + 1}", e)], 0
        final.append(m)
        remaining += findings          # anything still failing after the last round
        rounds = max(rounds, r)
    return Result(brief_id=brief.id, messages=final, findings=remaining, rounds=rounds,
                  status="escalate" if remaining else "pass")


def brief_issue_findings(brief: Brief, bc) -> list[Finding]:
    """One finding per brief issue. Code issues come first in a BriefCheck, so they are tagged "code"."""
    n_code = len(code_check(brief).issues)
    pairs = zip_longest(bc.issues, bc.suggested_changes, fillvalue="")   # never drop an issue
    return [Finding(rule="brief_issue", location="brief", message_index=-1, sentence_index=-1,
                    fix=f"{issue} Suggested change: {change}" if change else issue,
                    severity="high", source="code" if i < n_code else "judge")
            for i, (issue, change) in enumerate(pairs)]


def run(brief: Brief) -> Result:
    """Brief check first. A non-compliant brief goes back to marketing with no drafting."""
    def escalate(where, e):
        return Result(brief_id=brief.id, messages=[], findings=[error_finding(-1, where, e)],
                      rounds=0, status="escalate")

    try:
        bc = check_brief(brief)
    except Exception as e:
        return escalate("brief check", e)
    if not bc.ok:
        return Result(brief_id=brief.id, messages=[], findings=brief_issue_findings(brief, bc),
                      rounds=0, status="return_to_marketing")
    try:
        drafts = generate(brief)
    except Exception as e:                # the writer refused, or returned an unusable reply
        return escalate("generate", e)
    return process_messages(brief, drafts)


if __name__ == "__main__":
    from schemas import Sentence

    def show(title, result):
        print(f"{title}: status={result.status} rounds={result.rounds}")
        for f in result.findings:
            print(f"  [{f.source}] {f.rule} @ {f.location}: {f.fix[:90]}")

    brief = Brief(**load("briefs.json")[3])   # B04: weight-loss positioning
    broken = Message(angle="efficacy", channel="email", sentences=[
        Sentence(text="The best way for type 1 patients to lose weight fast.", claim_id="C4")])

    # 1. Fixable: the writer rewrites it into a compliant sentence.
    show("fixable", process_messages(brief, [broken]))

    # 2. Unfixable: the writer is stubbed to return the message unchanged,
    #    so every round fails and the message must be escalated.
    revise = lambda brief, message, findings: message
    show("stuck writer", process_messages(brief, [broken]))
