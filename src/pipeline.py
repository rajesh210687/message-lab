"""Pipeline: generate -> fixed text -> (code rules + judge -> revise) x up to 2 -> escalate."""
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


def process_messages(brief: Brief, messages: list[Message]) -> Result:
    final, remaining, rounds = [], [], 0
    for i, m in enumerate(messages):
        m, findings, r = process_message(brief, m, i)
        final.append(m)
        remaining += findings          # anything still failing after the last round
        rounds = max(rounds, r)
    return Result(brief_id=brief.id, messages=final, findings=remaining, rounds=rounds,
                  status="escalate" if remaining else "pass")


def run(brief: Brief) -> Result:
    return process_messages(brief, generate(brief))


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
