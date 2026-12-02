"""Orchestrator: one brief, end to end.

Plan: brief_check -> generate -> compliance_loop -> panel -> ranking -> summary

Exits (each skips the remaining steps and still writes outputs/summary_<brief>.md):
  - return_to_marketing: the brief itself is non-compliant
  - escalate:            a step failed, or no message passed compliance

A brief where at least one message passes compliance ends as "pass" with a winner. Messages that
did not pass are listed as escalated in the summary and in `findings`.

Run:  python src/orchestrator.py B10        (prints the trace and the summary path)
"""
import sys
import time
from typing import Literal, Optional

from pydantic import BaseModel

from brief_check import check_brief
from generate import generate, load
from log import log_call
from panel import rank_messages, run_panel
from pipeline import brief_issue_findings, error_finding, process_messages
from schemas import Brief, Finding, Message, Result
from summary import write_early_summary, write_summary

PLAN = ["brief_check", "generate", "compliance_loop", "panel", "ranking", "summary"]


class Outcome(BaseModel):
    brief_id: str
    status: Literal["pass", "return_to_marketing", "escalate"]
    result: Result                       # messages (with fixed text) and the findings still open
    compliant: list[int] = []            # indexes of messages that passed compliance
    escalated: list[int] = []            # indexes of messages that did not
    ranking: list[dict] = []             # panel ranking, best first
    winner: Optional[int] = None         # index into result.messages
    summary_path: Optional[str] = None
    trace: list[dict] = []               # one entry per planned step


class Trace:
    """The plan and the status of each step, kept in the outcome and in runs.jsonl."""

    def __init__(self, brief_id: str, verbose: bool = False):
        self.brief_id, self.verbose, self.steps = brief_id, verbose, []
        log_call("orchestrator", brief_id=brief_id, event="plan", plan=PLAN)
        self._say(f"[{brief_id}] plan: " + " -> ".join(PLAN))

    def _say(self, text: str):
        if self.verbose:
            print(text, flush=True)

    def record(self, name: str, status: str, detail: str = "", seconds: float = 0.0):
        self.steps.append({"step": name, "status": status, "detail": detail, "seconds": round(seconds, 1)})
        log_call("orchestrator", brief_id=self.brief_id, event="step", name=name, status=status,
                 detail=detail, seconds=round(seconds, 1))
        self._say(f"[{self.brief_id}] {name:<16} {status:<8} {seconds:5.1f}s  {detail}")

    def skip_rest(self, reason: str):
        done = {s["step"] for s in self.steps}
        for name in PLAN:
            if name not in done:
                self.record(name, "skipped", reason)


def orchestrate(brief: Brief, verbose: bool = False) -> Outcome:
    trace = Trace(brief.id, verbose)

    def exit_early(status, findings, step, reason, messages=None, rounds=0, escalated=()):
        """Stop here: record the exit, skip the rest, write a code-only summary."""
        trace.skip_rest(reason)
        path = write_early_summary(brief, status, findings, messages)
        return Outcome(brief_id=brief.id, status=status,
                       result=Result(brief_id=brief.id, messages=messages or [], findings=findings,
                                     rounds=rounds, status=status),
                       escalated=list(escalated), summary_path=str(path), trace=trace.steps)

    # 1. brief check
    t = time.time()
    try:
        bc = check_brief(brief)
    except Exception as e:
        trace.record("brief_check", "error", f"{type(e).__name__}", time.time() - t)
        return exit_early("escalate", [error_finding(-1, "brief check", e)], "brief_check", "brief check failed")
    if not bc.ok:
        trace.record("brief_check", "stopped", f"{len(bc.issues)} issue(s): returned to marketing", time.time() - t)
        return exit_early("return_to_marketing", brief_issue_findings(brief, bc), "brief_check",
                          "brief returned to marketing")
    trace.record("brief_check", "ok", "brief is compliant", time.time() - t)

    # 2. generate
    t = time.time()
    try:
        drafts = generate(brief)
    except Exception as e:
        trace.record("generate", "error", f"{type(e).__name__}", time.time() - t)
        return exit_early("escalate", [error_finding(-1, "generate", e)], "generate", "writer failed")
    trace.record("generate", "ok", f"{len(drafts)} draft(s): " + ", ".join(m.angle for m in drafts), time.time() - t)

    # 3. compliance loop (code rules + judge, revise up to 2 rounds, per message)
    t = time.time()
    result = process_messages(brief, drafts)
    open_idx = {f.message_index for f in result.findings if f.message_index >= 0}
    n = len(result.messages)
    compliant = [i for i in range(n) if i not in open_idx]
    escalated = [i for i in range(n) if i in open_idx]
    if not compliant:
        trace.record("compliance_loop", "stopped", f"all {n} message(s) escalated", time.time() - t)
        return exit_early("escalate", result.findings, "compliance_loop", "all messages escalated",
                          messages=result.messages, rounds=result.rounds, escalated=escalated)
    trace.record("compliance_loop", "ok", f"{len(compliant)} compliant, {len(escalated)} escalated, "
                 f"{result.rounds} revision round(s)", time.time() - t)

    indexed = [(i, result.messages[i]) for i in compliant]

    # 4. panel (only worth running when there is something to compare)
    t = time.time()
    scores = []
    if len(indexed) >= 2:
        try:
            scores = run_panel(brief, indexed)
        except Exception as e:
            trace.record("panel", "error", f"{type(e).__name__}", time.time() - t)
            fs = result.findings + [error_finding(-1, "panel", e)]
            return exit_early("escalate", fs, "panel", "panel failed", messages=result.messages,
                              rounds=result.rounds, escalated=escalated)
        trace.record("panel", "ok", f"{len(scores)} scores from {len(scores) // len(indexed)} reviewers", time.time() - t)
    else:
        trace.record("panel", "skipped", "only one compliant message, nothing to compare", 0.0)

    # 5. ranking (average score, ties go to fewer claims then shorter)
    ranking = rank_messages(indexed, scores)
    winner = ranking[0]["message_index"]
    ties = [r for r in ranking if r["tie_note"]]
    trace.record("ranking", "ok", f"winner: message {winner + 1} ({ranking[0]['angle']})"
                 + (f", tie rule used {len(ties)} time(s)" if ties else ""), 0.0)

    # 6. summary (one AI call for the prose; the winning text and tables come from code)
    t = time.time()
    path = write_summary(brief, result.messages, ranking, scores, result.findings)
    trace.record("summary", "ok", path.name, time.time() - t)

    return Outcome(brief_id=brief.id, status="pass",
                   result=Result(brief_id=brief.id, messages=result.messages, findings=result.findings,
                                 rounds=result.rounds, status="pass"),
                   compliant=compliant, escalated=escalated, ranking=ranking, winner=winner,
                   summary_path=str(path), trace=trace.steps)


if __name__ == "__main__":
    wanted = sys.argv[1] if len(sys.argv) > 1 else "B01"
    pool = load("briefs.json") + load("fresh_briefs.json")
    brief = next((Brief(**b) for b in pool if b["id"] == wanted), None)
    if brief is None:
        sys.exit(f"No brief with id {wanted}. Try one of: {', '.join(b['id'] for b in pool)}")
    out = orchestrate(brief, verbose=True)
    print(f"\nstatus: {out.status} | winner: "
          f"{'message ' + str(out.winner + 1) if out.winner is not None else 'none'} | summary: {out.summary_path}")
