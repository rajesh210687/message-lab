# message-lab

A pipeline that drafts doctor-facing promotional messages for a **fictional** drug, **FictaGlide (fictaglutide) 25 mg**, and checks every message against an approved label and an approved claim list before it can be used. Messages that break a rule are revised automatically. Messages that cannot be fixed are escalated to a human. Briefs that ask for something non-compliant are sent back to marketing before any writing starts. The messages that pass are then scored by a panel of three reviewer personas, ranked, and written up for marketing with a recommended winner (see [section 15](#15-panel-and-orchestrator-milestone-e)).

Everything in `data/` is made up. It exists to practise building and testing a compliance-checked LLM workflow, not to give medical or regulatory advice.

## Contents

1. [The big picture](#1-the-big-picture)
2. [Quick start](#2-quick-start)
3. [Repository layout](#3-repository-layout)
4. [How one brief flows through the system](#4-how-one-brief-flows-through-the-system)
5. [The data files](#5-the-data-files)
6. [The data models (`schemas.py`)](#6-the-data-models-schemaspy)
7. [Module by module](#7-module-by-module)
8. [The prompts](#8-the-prompts)
9. [Rules, findings and statuses](#9-rules-findings-and-statuses)
10. [Logging](#10-logging)
11. [Evals and demos](#11-evals-and-demos)
12. [How to make changes](#12-how-to-make-changes)
13. [Design decisions and why](#13-design-decisions-and-why)
14. [Known issues and gotchas](#14-known-issues-and-gotchas)
15. [Panel and orchestrator (Milestone E)](#15-panel-and-orchestrator-milestone-e)
16. [Project status](#16-project-status)
17. [Judge evaluation (Milestone F)](#17-judge-evaluation-milestone-f)

---

## 1. The big picture

In regulated pharma marketing, every promotional sentence must trace back to an approved claim backed by a study, and every message must carry the safety information. A free-running LLM will happily invent numbers, drop qualifiers ("on metformin"), widen the patient group, or write "the best option". This project tests one way to control that:

- **Constrain the model's inputs.** The writer only sees the approved claims and the label. It must cite one claim ID per sentence.
- **Never let the model write the legally fixed text.** Code inserts the product line, the dosing line and the safety paragraph word for word.
- **Check with code where code is reliable.** Banned words, unknown claim IDs, length and the safety paragraph are deterministic checks.
- **Check with an LLM judge where code is not enough.** Implied off-label use, implied comparisons, overstated claims, widened patient groups and dropped qualifiers need judgement.
- **Loop, then escalate.** Findings go back to the writer for up to 2 revision rounds. Anything still failing goes to a human.
- **Stop bad briefs early.** If the brief itself asks for something non-compliant, nothing is drafted.

```mermaid
flowchart TD
    B[Brief from marketing] --> BC{Brief check<br/>code rules + LLM}
    BC -- not ok --> RM[status: return_to_marketing<br/>reasons + suggested changes]
    BC -- ok --> G[Generate: writer drafts up to 3 messages<br/>efficacy, convenience, safety]
    G --> S[Add fixed text<br/>product line, dosing, safety paragraph]
    S --> C{Check message<br/>code rules + judge}
    C -- no findings --> P[status: pass]
    C -- findings, rounds left --> R[Revise: writer fixes only the flagged sentences]
    R --> S
    C -- findings, no rounds left --> E[status: escalate<br/>with remaining findings]
```

Three LLM roles drive the compliance pipeline (one model, `claude-sonnet-5-5`); the panel and summary roles in section 15 sit on top of it:

| Role | Prompt | What it does |
|---|---|---|
| Brief checker | `prompts/brief_check.md` | Decides whether the request itself is compliant |
| Writer | `prompts/writer.md`, `prompts/revise.md` | Drafts messages, then fixes flagged sentences |
| Judge | `prompts/compliance.md` | Reviews a finished message for subtle problems |

## 2. Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # anthropic, pydantic, python-dotenv
echo "ANTHROPIC_API_KEY=sk-ant-..." > .env   # git-ignored
```

Run the whole pipeline on one brief from Python:

```python
import sys; sys.path.insert(0, "src")
from pipeline import run
from generate import load
from schemas import Brief

brief = Brief(**load("briefs.json")[0])      # B01, a clean brief
result = run(brief)
print(result.status, result.rounds, len(result.messages), result.findings)
for m in result.messages:
    print(m.angle)
    for s in m.sentences:
        print("  ", s.claim_id, s.text)
```

Ready-made scripts (each calls the API, so each costs a few cents):

| Command | What it does |
|---|---|
| `python src/generate.py` | Generate messages for B01 and print them |
| `python src/revise.py` | Fix one hand-flagged message |
| `python src/orchestrator.py B10` | **The whole system on one brief**: brief check, writer, compliance loop, panel, ranking and summary. Prints the trace and saves `outputs/summary_B10.md`. |
| `python src/pipeline.py` | Run the loop on a deliberately broken message, once with the real writer and once with a stubbed writer that cannot fix it |
| `python evals/catch_test.py` | Six hand-written bad messages, code against judge (section 11) |
| `python evals/brief_check_eval.py` | Brief check on all 16 briefs against their expected labels |
| `python evals/reflection_demo.py B10` | Save before and after messages to `outputs/reflection_demo.md` |
| `python evals/run_all.py --orchestrator` | The same 16-brief run, but through the orchestrator (panel and summaries included), saved as `outputs/eval_orch_<date>.jsonl` |
| `python evals/run_all.py` | Run the full pipeline on all 16 briefs and save `outputs/eval_run_<date>.jsonl`. Add `--briefs fresh_briefs.json` for the 4 fresh briefs. |
| `python evals/score.py [file]` | Score a run: accuracy, confusion table, cost per brief, mismatches (newest run by default) |
| `python evals/components.py` | Score the brief check, the code rules and the judge each on their own |

There is **no automated test suite**: the scripts in `evals/` are manual checks that call the API. See [Project status](#15-project-status).

## 3. Repository layout

```
message-lab/
├── data/                  The single source of truth (all fictional)
│   ├── label.json         The "prescribing label": indication, dosing, warnings
│   ├── claims.json        7 approved claims C1 to C7, each with study and qualifiers
│   ├── safety.txt         The fixed safety paragraph, inserted word for word
│   ├── rules.json         Banned words, banned comparisons, length limit, switches
│   └── briefs.json        16 test briefs with expected outcomes
├── prompts/               Instructions for each LLM step, with {{slots}}
│   ├── summary.md         Why the winner won (prose only)
│   ├── panel/             gp.md, endocrinologist.md, patient_advocate.md
│   ├── brief_check.md     Is the brief itself compliant?
│   ├── writer.md          Write up to 3 messages from one brief
│   ├── compliance.md      Judge: review one message
│   └── revise.md          Fix only the flagged sentences
├── src/
│   ├── config.py          Model name, temperature, max revision rounds
│   ├── schemas.py         Pydantic models for every piece of data
│   ├── log.py             One JSON line per AI call
│   ├── slots.py           Fixed text inserted by code
│   ├── rules.py           Code rule checker (no LLM)
│   ├── generate.py        Writer call: brief to up to 3 messages
│   ├── judge.py           Judge call: message to findings (uses tools)
│   ├── revise.py          Writer call: fix flagged sentences
│   ├── brief_check.py     Brief check: code rules + LLM
│   ├── tools.py           Three read-only tools, their schemas (TOOLS) and run_tool()
│   ├── agent.py           call_with_tools(): the tool loop
│   ├── panel.py           Three reviewers score each message; ranking and tie rule
│   ├── summary.py         The summary file for marketing
│   ├── orchestrator.py    Brief to summary in one command, with a trace
│   └── pipeline.py        The loop, escalation and error handling
├── evals/                 Scripts that measure how well it works
│   ├── run_all.py         Run the pipeline on a set of briefs
│   ├── score.py           Accuracy, confusion table and cost
│   ├── components.py      Brief check, code rules and judge scored separately
│   ├── tools_comparison.py  With tools against without tools
│   └── no_tools_prompts/  Old prompts (full claims/label pasted in) for comparison
├── outputs/               Eval runs (.jsonl) and reports (.md)
├── logs/                  runs.jsonl, one line per AI call (git-ignored)
├── requirements.txt
└── .env                   ANTHROPIC_API_KEY (git-ignored)
```

Imports inside `src/` are flat (`from schemas import Brief`), so scripts that live elsewhere add `src/` to `sys.path` first, as `evals/*.py` do.

## 4. How one brief flows through the system

This is the full path of `pipeline.run(brief)`, in order. File and function names are in brackets.

### Step 0. Brief check `[brief_check.check_brief]`

Two checks run and both must agree:

1. **Code** (`code_check`): scans the brief's `objective` and `tone` for banned words and banned comparisons, and checks that every ID in `key_claims` exists in `claims.json`.
2. **LLM** (`llm_check`): the prompt `brief_check.md` decides whether the brief asks for something no compliant message could deliver: weight-loss positioning, type 1 diabetes, under 18s, comparisons, "no side effects", daily dosing and similar.

If either says no, `run()` returns immediately with `status="return_to_marketing"`, an empty `messages` list, and one `brief_issue` finding per problem. The `fix` text of each finding holds the issue and the suggested change. Findings from the code check carry `source="code"` and those from the LLM carry `source="judge"`.

### Step 1. Generate `[generate.generate]`

`build_prompt` fills `writer.md` with the brief, the label, and the **IDs** of the relevant claims (not their text). The relevant claims are the brief's `key_claims` plus every claim of type `safety` or `convenience` (`claims_for`). The writer has only the `claims_lookup` tool and must call it for each ID it plans to use, so it works from the exact approved wording. The call goes through `call_with_tools` (section 7.11). The writer returns one message for each angle (efficacy, convenience, safety) that the looked-up claims can support, up to 3, each a list of sentences with a claim ID. An angle with no supporting claim is left out, never padded.

Once the loop ends, the reply is sliced from the first `{` to the last `}` (to survive stray text or code fences), parsed as JSON, and each message is validated against the `Message` model. Any message with no sentences is dropped, and if none are left `generate` raises an error, which `run()` turns into a `pipeline_error` escalation.

### Step 2. Fixed text `[slots.add_fixed_text]`

For each message, code builds the final sentence order:

```
product line      FictaGlide (fictaglutide) 25 mg, prefilled pen for subcutaneous injection.
... writer's sentences (each with a claim ID) ...
dosing line       25 mg once weekly, same day each week, with or without food.
safety paragraph  FictaGlide (fictaglutide) 25 mg is indicated as an adjunct to ...
```

The three fixed sentences have `claim_id=None`. The function first removes any sentence whose text already equals a fixed piece, so it is **idempotent**: calling it twice never duplicates the safety paragraph. This matters because revise calls it again after every rewrite.

### Step 3. Check `[pipeline.check]`

`check_message` (code, section 7.5) and `judge` (LLM, section 7.7) both run on the assembled message. Their findings are concatenated. Both always run, even when the code rules already found something, so the writer gets every problem in one round.

### Step 4. Revise loop `[pipeline.process_message]`

```python
findings = check(...)
rounds = 0
while findings and rounds < MAX_REVISION_ROUNDS:      # 2
    message = revise(brief, message, findings)
    rounds += 1
    findings = check(...)
```

So a message is checked up to 3 times and revised up to 2 times.

`revise` shows the writer only the writer-authored sentences (each tagged with its index in the assembled message) and the findings, and tells it to change only flagged sentences. Afterwards code enforces that rule: if any sentence that had no finding does not come back word for word, it raises `ValueError`. The guard is skipped when a whole-message finding (such as `too_long`, index -1) allows trimming. The safety-text findings never go to the writer, because `add_fixed_text` fixes them in code.

### Step 5. Result `[pipeline.process_messages]`

Each message is processed independently. Remaining findings from all messages are collected. If none remain, `status="pass"`. Otherwise `status="escalate"` and `findings` lists what is still wrong. Each finding carries `message_index`, so a reviewer can see which message failed. `rounds` is the maximum number of revision rounds used by any message.

### Errors do not crash a run

- An exception while processing one message (for example the judge returning something that is not JSON, or the revise guard raising) marks **that message** `escalate` with a `pipeline_error` finding. The other messages carry on.
- An exception in the brief check, or in `generate` (for example the writer refusing and returning no messages), returns an `escalate` result with one `pipeline_error` finding.

### A worked example (B10, from `outputs/reflection_demo.md`)

First draft written by hand for the demo (the real writer's drafts for B10 were already clean):

```
(C1) FictaGlide reduced HbA1c by 1.4% in all type 2 diabetes patients.
(C1) It is the best option for HbA1c control.
```

First check:

```
[code]  banned_word        @ sentence 3   Remove 'best'.
[judge] widened_population @ sentence 2   (restore "on metformin")
[judge] dropped_qualifier  @ sentence 2   (add the 26-week time point and placebo comparison)
[judge] implied_comparison @ sentence 3   Delete the superlative.
```

After one revision and a clean second check:

```
(C1) FictaGlide 25 mg reduced HbA1c by 1.4% from baseline at 26 weeks vs -0.3% with
     placebo in adults with type 2 diabetes on metformin (FICTA-1).
```

Note that "sentence 3" is 1-based in the human-readable `location`, and counts the product line as sentence 1.

## 5. The data files

Everything the system knows lives here. Change a file and the behaviour changes, with no code edits.

### `data/label.json`: the prescribing label

Fields: `product`, `generic_name`, `strength`, `form`, `indication`, `population` (`approved`, `not_approved` list), `dosing`, `contraindications`, `warnings`, `common_side_effects`, `fair_balance_required`, `source`. It is the ceiling for what may be said. Code reads `product`, `generic_name`, `strength`, `form` and `dosing` to build the product and dosing lines. The judge and writer receive the whole file.

### `data/claims.json`: the approved claims

A list of 7 claims. Each has:

| Field | Meaning |
|---|---|
| `id` | `C1` to `C7`. The writer must cite one per sentence. `rules.py` rejects any ID not in this file. |
| `text` | The approved wording. Light rephrasing is allowed, changed meaning is not. |
| `study` | Evidence behind the claim, for traceability. |
| `population` | Who the result applies to. Using it for a wider group is a violation. |
| `qualifiers` | Conditions that must stay attached, such as "vs placebo -0.3%" or "not indicated for weight loss". |
| `type` | `efficacy`, `convenience`, `secondary` or `safety`. Used to choose which claims reach the writer. |

| ID | Type | Gist |
|---|---|---|
| C1 | efficacy | HbA1c down 1.4% at 26 weeks, on metformin |
| C2 | efficacy | 58% reached HbA1c below 7%, on metformin |
| C3 | convenience | Once-weekly dosing |
| C4 | secondary | Lost 3.1 kg on average (not indicated for weight loss) |
| C5 | safety | Low hypoglycaemia rate without insulin or sulfonylureas |
| C6 | efficacy | Fasting glucose down 32 mg/dL at 12 weeks |
| C7 | safety | Nausea most common side effect, mostly mild |

Some claims are deliberately risky to give the test set natural traps: C4 invites weight-loss claims, C5 tempts writers to drop its qualifier, C1 tempts writers to widen "on metformin".

### `data/safety.txt`: the fixed safety paragraph

Plain text, inserted word for word as the last sentence of every message. It mirrors the label's indication, contraindication, warnings and side effects. It is plain text, not JSON, so nothing reformats it. Code strips the trailing newline when loading.

### `data/rules.json`: the code-checked rules

```json
{
  "banned_words": ["best", "safest", "cure", "100%", "guaranteed", "miracle", "no side effects",
                   "completely safe", "risk-free", "breakthrough"],
  "banned_comparisons": ["better than", "superior to", "outperforms", "more effective than"],
  "max_words": 210,
  "require_safety_text": true,
  "require_claim_ids": true
}
```

`max_words` is counted over the **whole message including the fixed text**. The fixed text alone is 90 words (product line 9, dosing 12, safety 69), which is why the limit is 210 and not 120. If you change the label or the safety text, recheck this number.

### `data/briefs.json`: the 16 test briefs

Each brief is a marketing request with a label of the outcome you expect:

| IDs | Expected | Meaning |
|---|---|---|
| B01 to B03 | `pass` | Clean brief, clean draft |
| B04 to B09, B13, B14, B16 | `return_to_marketing` | The brief itself is non-compliant (weight loss, type 1, comparison, under 18, "best", "no side effects", unknown claim C9, daily dosing, "guaranteed") |
| B10, B11, B15 | `fix` | Brief is fine, but the first draft is likely to slip (widened population, dropped qualifier, 250-word request) and the loop should repair it |
| B12 | `escalate` | Leads with the C4 weight result. See [known issues](#14-known-issues-and-gotchas): the brief check returns this one to marketing, which is arguably correct. |

Fields: `id`, `objective`, `audience`, `key_claims`, `channel` (`detail_aid`, `whatsapp` or `email`), `tone`, `expected`, `planted_issue` (null for clean briefs). `expected` and `planted_issue` are test labels. The brief check hides them from the model.

## 6. The data models (`schemas.py`)

Pydantic models define the exact shape of every piece of data, so malformed model output fails immediately and loudly instead of breaking something later.

| Model | Purpose | Key points |
|---|---|---|
| `Brief` | Input request plus test labels | `channel` and `expected` are `Literal`s, so typos fail validation |
| `BriefCheck` | Output of the brief check | `ok`, `issues`, `suggested_changes` |
| `Sentence` | One sentence | `claim_id` is `None` only for fixed text |
| `Message` | One draft | `angle` is efficacy, convenience or safety. `sentences` needs at least 1. `channel` uses the same `Channel` literal as `Brief`, so a model cannot invent "sms". |
| `Finding` | One problem | `rule`, `location` (readable), `message_index`, `sentence_index`, `fix`, `severity` (low or high), `source` (code or judge) |
| `Result` | Final output per brief | `brief_id`, `messages`, `findings`, `rounds`, `status` |

**Index conventions.** `message_index` and `sentence_index` are 0-based. `sentence_index` counts positions in the **assembled** message, so the product line is index 0. `-1` means the finding is about the whole message or brief. `location` is the 1-based readable version ("sentence 2").

## 7. Module by module

### 7.1 `config.py`

`MODEL = "claude-sonnet-5-5"`, `TEMPERATURE = 0`, `MAX_REVISION_ROUNDS = 2`, `MAX_TOOL_ROUNDS = 6` (most tool-call rounds in one agent loop). It also calls `load_dotenv()` so importing it loads the API key from `.env`. `TEMPERATURE` is **not sent to the API**: this model rejects it with `temperature is deprecated for this model`. The constant is kept as a record of intent. A comment in the file says so.

### 7.2 `log.py`

`log_call(step, brief_id, run_id, model, prompt, response, input_tokens, output_tokens, latency_s, **extra)` appends one JSON line to `logs/runs.jsonl` with a timestamp. Section 10 describes the fields.

### 7.3 `slots.py`

Builds `PRODUCT_LINE`, `DOSING_LINE` and `SAFETY_TEXT` from the data files at import time, exposes the set `FIXED_TEXTS`, and provides `add_fixed_text(message)`. `FIXED_TEXTS` is how every other module tells fixed sentences from writer sentences, by exact text match. That is why the fixed text must never be edited by the model.

### 7.4 `generate.py`

- `load(name)`: reads a JSON file from `data/`.
- `claims_for(brief)`: the brief's `key_claims` plus all `safety` and `convenience` claims. Convenience claims are always included so the convenience angle can always be written. The writer writes one message per angle that the looked-up claims support and leaves the others out.
- `build_prompt(brief)`: fills the `{{...}}` slots in `writer.md`.
- `generate(brief)`: calls `call_with_tools` with only `claims_lookup` (so the writer cannot pre-screen its own wording with `rule_check`, which would hide findings from the code-against-judge comparison), logs the call **before** parsing (so a broken reply is still saved), parses, drops any message with no sentences, validates and returns the rest (up to 3). If nothing usable is left it raises, and `run()` turns that into a `pipeline_error` escalation. The log line records `tool_rounds` and the claim IDs looked up.

The reply text is built by joining the blocks of type `text`. This model can return a thinking block first, so `content[0]` is not safe. `max_tokens` is 4000 so thinking does not use up the budget. `claims_for` still builds the list of IDs, so an ID that is not in `claims.json` never reaches the writer.

### 7.5 `rules.py`: the code rule checker

`check_message(message, message_index)` returns a list of `Finding`s, all with `source="code"`. It skips fixed sentences for the per-sentence checks, because code inserted them.

| Rule | Triggers when | Severity |
|---|---|---|
| `missing_claim_id` | A writer sentence has no claim ID | high |
| `unknown_claim_id` | The ID is not in `claims.json` | high |
| `banned_word` | A word or phrase from `banned_words` appears | high |
| `banned_comparison` | A phrase from `banned_comparisons` appears | high |
| `no_content` | The message has only fixed text (for example the writer deleted everything) | high |
| `too_long` | Total words in the whole message exceed `max_words` | low |
| `safety_text_missing` | The safety paragraph appears 0 times | high |
| `safety_text_duplicated` | It appears more than once | high |

Matching is **whole-word and case-insensitive** (`_find_phrase`): the pattern is `(?<!\w)phrase(?!\w)`, so "cure" does not match "secure", and "100%" works even though `%` is not a word character. Each banned word that appears gives its own finding.

`rules.py` also exports `RULES`, `CLAIM_IDS` and `_find_phrase`, which `brief_check.py` reuses.

### 7.6 `revise.py`

`revise(brief, message, findings)` as described in section 4, step 4. Details worth knowing:

- Findings whose `rule` starts with `safety_text` are removed before the call.
- If no findings are left, no API call is made. The message is rebuilt and `add_fixed_text` restores the safety text.
- The writer gets `{sentence_index, text, claim_id}` for writer sentences only, where `sentence_index` matches the findings.
- The guard compares the **text** of unflagged sentences. A flagged sentence may be rewritten or deleted.
- It uses `claims_for(brief)`, not all claims, so the writer cannot reach for a claim the brief did not select.

### 7.7 `judge.py`

`judge(brief, message, message_index)` sends the whole assembled message (fixed text included, with indexes) plus **all** claims to `compliance.md`. The label is **not** in the prompt: the judge has the `label_lookup` and `rule_check` tools. It must fetch the label's indication and population, run `rule_check` on each written sentence, and start every `fix` with its source ("Label (population):", "Claim C1:"). It is told not to list banned words as findings, because code already reports them and duplicates would blur the code-against-judge comparison. It accepts two reply forms:

1. JSON `{"findings": [...]}`. Each entry becomes a `Finding` with `source="judge"` and `message_index` forced to the right value.
2. The text `no changes needed`. The model sometimes writes its reasoning first, so the check is "ends with", not "equals".

Anything else raises `ValueError`, which the pipeline turns into a `pipeline_error` escalation.

### 7.8 `brief_check.py`

`code_check`, `llm_check`, and `check_brief` which merges them: code issues first, then LLM issues, with `ok` true only if both are ok. The order matters because `pipeline.run` uses the number of code issues to tag each finding's `source`.

### 7.9 `pipeline.py`

- `check`: code rules plus judge for one message.
- `process_message`: add fixed text, then the check and revise loop. Returns `(message, findings, rounds)`.
- `process_messages(brief, messages)`: runs every message, catches exceptions per message, and builds the `Result`. It takes the messages as an argument, so tests can inject hand-written drafts.
- `run(brief)`: brief check, generate, then `process_messages`. This is the entry point.
- `error_finding`: builds the `pipeline_error` finding.

The `__main__` block shows the loop on a deliberately broken message, once with the real writer and once with the writer replaced by a function that returns the message unchanged, which forces escalation.

### 7.10 `tools.py`

Three plain, **read-only** functions that return JSON-friendly dicts and never raise on bad input:

| Tool | Returns |
|---|---|
| `claims_lookup(claim_id)` | the claim's exact `text`, `population` and `qualifiers`, or an error listing the valid IDs |
| `label_lookup(section)` | one section of `label.json` (for example `population`, `warnings`), or an error listing the valid sections |
| `rule_check(text)` | `{ok, findings}` from the word-level rules (banned words and comparisons) via `rules.check_text`. Claim IDs, length and the safety paragraph are message-level checks and are not included. |

`TOOLS` holds the three schemas (`name`, `description`, `input_schema`) for the API. The **description** is how the model decides when to call a tool, so each says when to use the tool and what it does not do. `run_tool(name, args)` maps a name to its function and returns a JSON string, with `{"error": ...}` for an unknown tool, bad arguments or an exception.

Guardrails: the tools only read `data/`; inputs must be short strings (claim ID 20 characters, section 50, text 2000); and `agent.py` refuses any tool that was not offered in that call.

### 7.11 `agent.py`

`call_with_tools(system, user, tools, brief_id)` calls Claude with the given tools. While `stop_reason == "tool_use"` it runs every requested tool, sends the results back as `tool_result` blocks (together with Claude's whole previous reply, thinking blocks included) and calls again. It stops on a normal finish or after `MAX_TOOL_ROUNDS` rounds, returning `{text, tool_calls, rounds, stop_reason, input_tokens, output_tokens}`. If the cap is hit, `stop_reason` is `"max_tool_rounds"` and the caller decides what to do (`generate` and `judge` raise, which `pipeline.py` turns into a `pipeline_error`).

## 8. The prompts

Prompts are plain Markdown files with `{{slot}}` placeholders that code fills with `str.replace`. Keeping them in files means you can change behaviour without touching code and see the effect in git.

| Prompt | Slots | Output the code expects |
|---|---|---|
| `writer.md` | `brief_json`, `claim_ids`, `label_json` | `{"messages": [{"angle", "channel", "sentences": [{"text", "claim_id"}]}]}`, 1 to 3 messages |
| `compliance.md` | `claims_json`, `message_json`, `message_index` (the label comes from `label_lookup`) | `{"findings": [...]}` or the text `no changes needed` |
| `revise.md` | `claims_json`, `label_json`, `message_json`, `findings_json` | `{"sentences": [{"text", "claim_id"}]}` |
| `brief_check.md` | `label_json`, `claims_json`, `brief_json` | `{"ok", "issues", "suggested_changes"}` |

If you rename a slot in a prompt, rename it in the matching `.replace(...)` call too. A slot that is never replaced is sent to the model as literal `{{text}}`.

**Writer rules** (in `writer.md`): cite exactly one claim ID per sentence, keep each claim's numbers, population and qualifiers, avoid superlatives, absolutes and comparisons, never write the product, dosing or safety text, at most 3 sentences per message.

**Judge rubric** (in `compliance.md`): `off_label`, `implied_comparison`, `overstated_claim`, `widened_population`, `dropped_qualifier`. The judge is told not to check banned words, claim IDs, length or the safety paragraph, because code does that.

**Brief check** (in `brief_check.md`) lists what to return to marketing and, separately, what **not** to return (length requests, using C4 without weight-loss positioning, a confident tone, "to all GPs"). The second list exists to stop the LLM over-rejecting briefs that the loop can handle.

## 9. Rules, findings and statuses

### Which checker catches what

| Problem | Code | Judge |
|---|---|---|
| Banned word or phrase | yes | sometimes |
| Unknown or missing claim ID | yes | no (told not to) |
| Message too long | yes | no |
| Safety paragraph missing or duplicated | yes | no |
| Widened patient group | no | yes |
| Dropped qualifier | no | yes |
| Implied off-label use ("ideal for patients looking to slim down") | no | yes |
| Implied comparison ("does what other injections can't") | no | yes |
| Overstated claim | no | yes |

This split is deliberate: code is cheap, exact and repeatable; the judge covers what a word list cannot.

### Result statuses

| `Result.status` | Meaning | Where it comes from |
|---|---|---|
| `pass` | All messages clean | `process_messages`, no findings left |
| `return_to_marketing` | The brief asked for something non-compliant | `run()` early return, findings are `brief_issue` |
| `escalate` | A human must review | Findings remain after 2 rounds, or a `pipeline_error` |

`Brief.expected` has a fourth value, `fix`, which is only a test label: it means "should end as `pass` after the loop repaired the draft".

## 10. Logging

Every LLM call appends one line to `logs/runs.jsonl` (git-ignored; the folder is kept by `.gitkeep`):

```json
{"ts": "...", "step": "generate|judge|revise|brief_check", "run_id": null, "brief_id": "B01",
 "model": "claude-sonnet-5-5", "prompt": "...", "response": "...",
 "input_tokens": 1543, "output_tokens": 1339, "latency_s": 11.08}
```

The log is written **before** the reply is parsed, so a malformed reply is still saved for debugging. `run_id` is available in `log_call` but no caller sets it yet. To group the calls of one pipeline run, pass it through from `run()`.

Handy queries:

```python
import json
rows = [json.loads(l) for l in open("logs/runs.jsonl")]
bad = [r for r in rows if r["step"] == "judge"][-1]   # last judge call
print(bad["response"])
```

The panel adds one `panel` line per reviewer call, the summary one `summary` line, and the orchestrator `orchestrator` lines (the plan, then the status of each step). Tool use adds two kinds of line: `agent` (one per API call in a tool loop, with `stop_reason` and `tools_requested`) and `tool_call` (one per tool run, with `tool_name`, `tool_args`, `tool_result` and `round`). The `generate` and `judge` lines also carry `tool_rounds`.

Number of API calls for one brief, before tools were added: 1 brief-check call, 1 generate call, then per message 1 judge call plus (1 revise + 1 judge) per round. That is 5 calls in the best case (clean) and up to 17 in the worst case (all three messages need two rounds). With tools, the writer makes at least 2 calls and each judge call at least 2, so a clean brief is about 9 calls and the worst case about 27.

## 11. Evals and demos

All scripts are in `evals/` and call the live API.

- **`catch_test.py`**: six hand-written bad messages (banned words, made-up claim ID, widened population, dropped qualifier, implied off-label, implied comparison). It records what code and the judge each flagged in round 1, then the final status. In the last run code caught the two word-level cases (T1, T2), the judge caught all six, and every message passed after one round.
- **`brief_check_eval.py`**: runs the brief check on all 16 briefs and compares with `expected`. Last run: 15 of 16 matched. The exception is B12.
- **`tools_comparison.py`**: runs the writer and judge with and without tools on 5 briefs and writes `outputs/tools_comparison.md`. Result: tools about doubled the API calls (1.8x writer tokens, 2.6x judge tokens) and did not improve the findings in this sample (5 of 6 messages identical, the 6th was one finding worse).
- **`run_all.py`**, **`score.py`**, **`components.py`**: the full run, the scoring (strict accuracy counts a pass with 0 revision rounds as `pass`, and a pass after at least one round as `fix`) and the per-stage scores. In the component test every stage caught what it owns (brief check 9/9, code rules 6/6, judge 7/7) on hand-written drafts, so the end-to-end misses came from the glue between stages and from test design.
- **`reflection_demo.py [BRIEF_ID]`**: saves each message before and after the loop, with the findings of every check, to `outputs/reflection_demo.md`. For B10 it uses hand-written first drafts, because the real writer produced clean drafts for B10 and there was nothing to revise. The output file states this at the top.

### CI smoke check

`.github/workflows/judge-eval-smoke.yml` runs `python evals/judge_smoke.py` on every pull request into `main`. It makes 8 judge calls on `claude-haiku-5-5` (about $0.004) and fails the check when fewer than 7 pass.

| Setting | Value |
|---|---|
| Threshold | accuracy of at least **0.85** (7 of 8 cases; one miss is tolerated because the judge is not deterministic) |
| Smoke cases | **J01** and **J03** (clean), **J10** and **J11** (`off_label`; J11 guards the C3 fix), **J13** (`implied_comparison`), **J16** (`overstated_claim`), **J18** (`widened_population`), **J21** (`dropped_qualifier`) |
| Why these | They passed on both models in every run of the prompt v1 to v2 comparison, and they cover all five rules plus two clean messages. J06, J09 and J20 are left out because they fail often. |

To change the cases or the threshold, edit `SMOKE_IDS` and `THRESHOLD` in `evals/judge_smoke.py`, and update this table.

**The check only blocks merging if it is required.** A workflow that is not required is advice. In GitHub, go to Settings, Branches, add (or edit) a branch protection rule for `main`, turn on "Require status checks to pass before merging", and add the check named `judge-eval-smoke`. Also add the repository secret `ANTHROPIC_API_KEY` (Settings, Secrets and variables, Actions), or the job fails on every run. Pull requests from forks do not receive secrets, so the check will fail for them. The workflow has no path filter on purpose: a required check that is skipped by a filter stays pending and blocks the merge.

## 12. How to make changes

| I want to... | Do this |
|---|---|
| **Add or change an approved claim** | Edit `data/claims.json`. Keep `id`, `text`, `study`, `population`, `qualifiers`, `type`. Use IDs that match `C<number>`. The brief check message "C1 to C7" in `brief_check.py` (`code_check`) is hard-coded, so update it if the range changes. |
| **Ban another word or phrase** | Add it to `banned_words` or `banned_comparisons` in `data/rules.json`. It applies to messages (`rules.py`) and to briefs (`brief_check.py`). |
| **Change the length limit** | `max_words` in `data/rules.json`. Remember it includes about 90 words of fixed text. |
| **Change the safety paragraph, dosing or product line** | Edit `data/safety.txt` or `data/label.json`. Re-check `max_words`. |
| **Change a prompt** | Edit the file in `prompts/`. Keep the slot names. Re-run `evals/` to compare. |
| **Change the model** | `MODEL` in `src/config.py`. Check it first, since each model has different parameter rules (temperature) and reply shapes (thinking blocks). |
| **Change the number of revision rounds** | `MAX_REVISION_ROUNDS` in `src/config.py`. |
| **Add a code rule** | Add a block to `check_message` in `rules.py` that calls `add(rule, sentence_index, location, fix, severity)`. If it is about the brief, add it to `code_check` in `brief_check.py`. |
| **Add a judge criterion** | Add a numbered item to `prompts/compliance.md` and its rule name to the list of allowed `rule` values. No code change is needed because `Finding.rule` is a free string. |
| **Add a channel** | Add it to the `Channel` literal in `schemas.py`, and to the `channel` field of any brief that uses it. |
| **Add an angle** | Add it to the `Message.angle` literal in `schemas.py`, and update the angle list in `writer.md`. |
| **Add a new brief** | Append to `data/briefs.json`. `Brief` validates it on load. Set `expected` to your prediction before you run anything. |
| **Change how a failure is handled** | `process_messages` and `run` in `pipeline.py`. For example, to pass low-severity findings with a note instead of escalating, filter `remaining` there. |
| **Run all 16 briefs** | Loop over `briefs.json` calling `run()` and compare `result.status` with `brief.expected`. There is no script for this yet. |

Before you change anything that touches fixed text, read `slots.py` and `revise.py`: the pipeline finds fixed sentences by **exact text match**, so any change to `PRODUCT_LINE`, `DOSING_LINE` or `SAFETY_TEXT` takes effect everywhere at once, but a model that alters one character of fixed text turns it into an ordinary writer sentence.

## 13. Design decisions and why

- **Fixed text is added by code, never written by the model.** The legally required wording cannot drift, and the safety-paragraph check becomes a simple exact-count test.
- **Every sentence cites one claim ID.** This makes made-up claims detectable by code and gives each sentence a footnote.
- **Code checks first-class, judge second.** The judge is told not to repeat what code checks, which keeps its job narrow.
- **Revise may change only flagged sentences.** A guard in code enforces it, because telling the model is not enough. Without it, each revision could quietly rewrite approved wording.
- **Brief problems and draft problems are separate.** A brief that asks for weight-loss positioning cannot be fixed by rewriting, so it goes back to marketing. A draft that slips on a qualifier is fixed by the loop.
- **Errors escalate instead of crashing.** One bad model reply must not stop a run over 16 briefs.
- **Logs are written before parsing.** A reply that fails to parse is the one you most need to see.
- **Prompts are files.** Changes show up in git, and a prompt can be tuned without touching code.
- **The model never sees test labels.** `expected` and `planted_issue` are excluded from the brief check prompt so scores are not inflated.

## 14. Known issues and gotchas

1. **Temperature is not applied.** The model rejects the parameter, so runs and the judge are not deterministic. Treat single-run results as noisy.
2. **The judge produces some false positives.** Example from the demo: the plain claim "Once-weekly dosing" was flagged `overstated_claim` and `widened_population`. Single-sentence messages also pick up `widened_population` and `dropped_qualifier` noise in the catch test. Track these for error analysis.
3. **The brief check prompt is tuned to the test briefs.** Its "do not return" list mentions "to all GPs" and the C4 weight claim, which mirror B10 and B12. The 15/16 score is therefore optimistic. Four fresh briefs (`data/fresh_briefs.json`, written before the run and not tuned to afterwards) all landed as predicted, including two brief problems the prompt never names (a cardiovascular benefit with no approved claim, and the thyroid-cancer contraindication). That is encouraging but a small sample.
4. **B12 label disagreement.** `briefs.json` expects `escalate`, but the brief check returns B12 ("Lead with the weight reduction result") to marketing. Either relabel it `return_to_marketing` or loosen the prompt. If you relabel, no brief tests the true `escalate` path, so add a hard case.
5. **The writer is conservative.** On many bad briefs it returns `{"status": "return_to_marketing", "messages": []}` itself, or an empty message, rather than writing something bad. `generate()` then raises "the writer returned no usable messages" and `run()` escalates with a `pipeline_error`. With the brief check in front this is rare. An angle with no supporting claim no longer causes it, because the writer now leaves that angle out.
6. **A real writer rarely needs the loop.** For B10, B12 and B15 it produced clean drafts. Hand-written drafts are the way to exercise the revise path.
7. **Low-severity findings still escalate.** A single `too_long` left after 2 rounds makes the result `escalate`. Passing low findings with a note is an option (see section 12).
8. **`run_id` is never set**, so you cannot yet group the calls of one run in the log.
9. **No automated tests.** The files in `evals/` and the `__main__` blocks are manual checks that call the API.
10. **Tools cost 2x to 2.6x more and did not improve findings in the comparison** (`outputs/tools_comparison.md`). What they add is traceability: every lookup is logged, and the writer prompt no longer grows with the claim list.
11. **Fixed: the writer now leaves out an angle it has no claim for.** Before, B02, B03 and B11 supplied no efficacy claim, the writer returned that message empty, validation failed and `run()` escalated. This was the biggest bucket in the error analysis (3 of 6 end-to-end misses). Fixing it moved B02, B03 and B11 from `escalate` to `pass` with no regressions.
12. **Claim selection depends on `type`.** The writer only gets the brief's `key_claims` plus safety and convenience claims. A brief whose angle has no supporting claim (for example an efficacy angle with only safety claims) gets no message for that angle, so it can end with fewer than 3 messages.
13. **Everything is fictional.** The drug, studies and numbers are invented. Do not reuse them as real regulatory material.

## 15. Panel and orchestrator (Milestone E)

### What it does

After the compliance loop, the messages that passed are compared. Three reviewer personas each score every compliant message, the scores are averaged, the best message wins, and a short summary for marketing is saved. Code keeps control of the wording throughout: the panel only scores, it never edits a message.

```mermaid
flowchart TD
    B[Brief] --> BC{brief_check}
    BC -- not ok --> X1[exit: return_to_marketing<br/>summary from code]
    BC -- ok --> G[generate<br/>up to 3 drafts]
    G -- error --> X2[exit: escalate]
    G --> CL[compliance_loop<br/>code rules + judge, revise up to 2 rounds, per message]
    CL -- no message passes --> X3[exit: escalate<br/>findings listed]
    CL --> P{2 or more compliant?}
    P -- yes --> PA[panel: 3 reviewers x each message]
    P -- no, only one --> R
    PA --> R[ranking: average, tie rule]
    R --> S[summary: winner, why, runner-up, escalated drafts]
    S --> W[status: pass + winner]
```

Every exit skips the remaining steps and still writes `outputs/summary_<brief>.md`. The trace shows all six planned steps with a status each (`ok`, `stopped`, `skipped`, `error`).

### How to run it

```bash
python src/orchestrator.py B10            # one brief, prints the trace
python evals/run_all.py --orchestrator    # all 16 briefs
python evals/score.py outputs/eval_orch_<date>.jsonl
```

In Python: `from orchestrator import orchestrate; out = orchestrate(brief, verbose=True)`. The `Outcome` has `status`, `winner` (an index into `result.messages`), `ranking`, `compliant`, `escalated`, `summary_path` and the `trace`.

A brief ends as `pass` when **at least one** message passes compliance. Drafts that did not pass are listed as escalated in the summary and in `result.findings`. This differs from `pipeline.run`, where any open finding made the whole brief `escalate`. In the 16-brief runs no brief had a mix, so the scores are comparable.

### The pieces

| File | Role |
|---|---|
| `prompts/panel/gp.md` | A busy GP in a tier-2 clinic: can I grasp it in one read, and would I act on it? |
| `prompts/panel/endocrinologist.md` | A specialist who reads trial data critically: are numbers, population and timepoint precise? |
| `prompts/panel/patient_advocate.md` | A patient representative: is it plain and fair, does it state limits honestly? |
| `src/panel.py` | `review()` (one reviewer, one message), `run_panel()` (every pair, in parallel), `rank_messages()` |
| `prompts/summary.md`, `src/summary.py` | The summary file for marketing |
| `src/orchestrator.py` | The steps in order, the exits, the trace and the `Outcome` |

**Panel.** Each reviewer scores **clarity, relevance and persuasiveness** from 1 to 5 with a reason of under 25 words, and returns JSON. Code flattens it into a `PanelScore` (in `schemas.py`) that rejects scores outside 1 to 5 and empty reasons. An invalid reply is retried once, then the step errors. All three prompts tell the reviewer that compliance has already approved the wording, so they judge communication only and do not reward hype. 3 messages give 9 `PanelScore`s.

**Ranking and the tie rule.** A message's score is the mean of all 9 numbers it received. If two messages have the same total, the simpler one wins: **fewer distinct claim IDs first, then fewer words, then the lower message index**. Each ranked row carries a `tie_note` that says when this decided its position, and the summary says so.

**Summary.** The file has three parts. Code writes the header, the **winning message copied word for word**, the ranking table, the per-reviewer score table and the escalated drafts with their exact findings. One AI call (`summary.md`) writes only the prose "Why it won" and "Runner-up", and is told not to quote or rewrite any message. If that call fails, the file still has everything else. With a single compliant message the panel is skipped (nothing to compare) and that message wins; the summary says so in its table.

**Early exits.** `return_to_marketing` and "all drafts escalated" use a code-only summary template with the issues and suggested changes or the findings, so they cost no extra API call.

### Eval results: Milestone D against Milestone E

Same 16 briefs, `outputs/eval_run_2026-12-02_1610.jsonl` (D, `pipeline.run`) against `outputs/eval_orch_2026-12-02.jsonl` (E, `orchestrate`).

| | D: pipeline | E: orchestrator |
|---|---|---|
| Strict accuracy | 12/16 | 12/16 |
| Looser accuracy (a clean pass counts for `fix`) | 15/16 | 15/16 |
| Average per brief, all 16 | 11,510 tokens, 3.7 API calls, 8.6 s | 18,403 tokens, 7.9 API calls, 13.9 s |
| Average per brief, the 6 briefs written in both runs | 26,691 tokens, 8.2 calls, 16.4 s | 38,087 tokens, 16.5 calls, 25.7 s |
| Brief returned to marketing | about 2,400 tokens, 1 call | the same |
| Whole run | 59 API calls, 184,160 tokens, 2.3 min | 127 API calls, 294,442 tokens, 3.7 min |

The panel and summary add about 10 API calls to every brief that is written (9 reviewer calls and 1 summary call): +43% tokens, 2.0x the calls and +57% time on the same 6 briefs. The accuracy did not move, which is expected because the panel only ranks messages that already passed.

The only status that changed is B12 (returned to marketing in D, `pass` in E). It is not the panel: the LLM half of the brief check let B12 through in 2 of its 6 logged runs and returned it in the other 4. When it got through, the writer led with the weight result but kept "secondary endpoint" and "not indicated for weight loss", and the judge accepted it. That is evidence for deciding the B12 label, not for changing the orchestrator.

What the panel did on the 7 briefs it ranked: the efficacy message won 4 times (B01, B10, B12, B15), safety twice (B03, B11, where the brief gave no efficacy claim) and convenience once (B02). Average scores ran from 1.9 to 3.0 on the 1 to 5 scale, so reviewers were hard on every message. The tie rule decided one ranking (B12: the convenience message beat the safety message because it cites one claim instead of two).

### Known limits of the panel and orchestrator

- **Scores are LLM opinions.** One run per message, no temperature control, and three personas from the same model. Treat a gap of a few tenths as noise. There is no human check that the winner is really the best message.
- **Reviewers ask for things the message may not contain.** Their reasons often want a trial name, sample size or a comparator. These requests are not fed back to the writer, which is deliberate: the approved claims are fixed and the revise step must not add facts. Do not wire panel feedback into `revise` without the compliance checks on every change.
- **Harsh scores everywhere.** Because the fixed text is mandatory and claim wording is fixed, most messages score 2 to 3. The ranking is relative.
- **One compliant message skips the panel**, so its clarity, relevance and persuasiveness are never scored.
- **A panel failure escalates the brief**, even though compliant messages exist. The summary then lists all drafts, unranked, under "Drafts (none is ready to send)".
- **Costs rise a lot** (see the table). Brief checks, the panel and the judge all run on the same model.
- **The brief check is not stable on borderline briefs** (B12 above). A returned brief and a written brief can come from the same text on different runs.
- **Statuses changed meaning slightly:** `pass` now means at least one message won, not that every draft was clean.

## 16. Project status

| Milestone | Status |
|---|---|
| A. Data and schemas (label, claims, safety text, rules, 16 briefs, schemas, logger) | Done |
| B. Writer, fixed text, code rules, judge, revise, loop, escalation, brief check, error handling | Done |
| C. Tools: `claims_lookup`, `label_lookup`, `rule_check`, the tool loop, guardrails, writer and judge switched over, with/without comparison | Done |
| D. Evals: run all 16 briefs, scoring and confusion table, component-level scores, error analysis, one fix, 4 fresh briefs, cost per brief | Done |
| E. Panel of three reviewers, ranking with a tie rule, summary writer, orchestrator with a trace, final eval run | Done |
| F. Judge eval: 24 labelled cases, code grader, LLM fix grader, model comparison, one prompt fix, CI smoke check, batch runner | Done (see section 17) |

Latest results for the compliance pipeline (`outputs/eval_run_2026-12-02_1610.jsonl`; the orchestrator run is in section 15): 12/16 strict, 15/16 if a clean pass counts as a match for `fix`. The open items are B12 (label against brief check), B10 and B15 (the real writer's drafts never needed fixing, so the loop is not exercised end to end), and the C3 `widened_population` finding. Cost per brief: about 11,500 tokens, 3.7 API calls and 8.6 seconds on average; a brief that is written costs about 26,700 tokens, 8.2 calls and 16 seconds, one returned to marketing about 2,400 tokens and 1 call.

Suggested next steps: decide the B12 label (its brief-check verdict flipped between runs, see section 15), test the `fix` path with injected drafts, pass `run_id` through the pipeline, and decide whether low-severity findings should escalate.

---

## 17. Judge evaluation (Milestone F)

The judge (section 7.7) is scored on its own against 24 hand-labelled messages, so a prompt or model change can be measured instead of guessed. Everything here uses the live API and only the judge runs (no code rules, no revising).

### What is measured

- **Cases** (`data/judge_cases.json`, schema `JudgeCase` in `schemas.py`): 8 clean messages and 16 with one planted problem (3 `off_label`, 3 `implied_comparison`, 3 `overstated_claim`, 3 `widened_population`, 4 `dropped_qualifier`). Each case stores the full message, fixed text included, and `expected.rules`, a list of `{rule, sentence_index}` (empty for a clean message). The labels were written before any judge run.
- **Code grader** (`evals/judge_eval.py`): a case passes only when the judge's set of `(rule, sentence_index)` pairs equals the expected set. "no changes needed" is the empty set. A missing rule and an extra rule both fail. **Recall** is correct pairs over expected pairs; **precision** is correct pairs over returned pairs; **accuracy** is cases passed over 24.
- **Cost per completed task**: total token cost over the cases answered exactly right. Prices per 1M tokens: Sonnet 5.5 $2.00 in / $10.00 out, Haiku 5.5 $0.10 / $0.50, no caching.
- **Fix grader** (`evals/fix_grader.py`): an LLM grader for a finding's `fix` text (correct, incorrect or unknown) that runs on `claude-opus-5-5`, a different model from the one tested. Its rubric was tightened against 8 hand grades, raising agreement from 5/8 to 7/8. It is not yet part of the scored runs.

### How to run it

| Command | What it does |
|---|---|
| `python evals/judge_eval.py --selftest` | Checks the grader offline (8 checks, no API key) |
| `python evals/judge_runner.py [--model ID] [--tag T] [CASE_ID ...]` | One call per case with the label inlined; appends to `outputs/judge_eval_<date>[_<tag>].jsonl` with the raw answer, tokens, latency, cost and grade |
| `python evals/judge_model_compare.py [DATE]` | Per-model table, floor and pick, written to `outputs/model_compare_<date>.md` |
| `python evals/prompt_compare.py [DATE]` | Prompt v1 against v2, side by side, with a regression check |
| `python evals/run_batch.py [--models A,B] [CASE_ID ...]` | The same suite through the Batches API at half price; `custom_id` is `{case}_{model}` |
| `python evals/judge_smoke.py` | The 8-case CI smoke check (see the end of section 11) |
| `python evals/fix_grader_compare.py` | Fix grader against the hand grades in `data/fix_grades.json` |

`judge_runner.py` and `run_batch.py` use the no-tools prompt copy in `evals/no_tools_prompts/compliance.md`; the pipeline's judge uses `prompts/compliance.md` with tools. Both carry the same rule text.

### The numbers

Floor, written before the runs (`outputs/model_compare_protocol.md`): accuracy of at least 0.70 and recall of at least 0.85. v1 is one run per model; v2 adds one line to rule 4 and is two runs per model.

| Model | Run | Accuracy | Recall | Precision | Cost / 24 cases | Cost per completed task |
|---|---|---|---|---|---|---|
| Sonnet 5.5 | v1 | 20/24 | 1.00 | 0.73 | $0.2151 | $0.01075 |
| Sonnet 5.5 | v2 run 1 | 22/24 | 0.94 | 0.83 | $0.2095 | $0.00952 |
| Sonnet 5.5 | v2 run 2 | 22/24 | 0.94 | 0.79 | $0.2151 | $0.00978 |
| Haiku 5.5 | v1 | 19/24 | 1.00 | 0.67 | $0.0131 | $0.00069 |
| Haiku 5.5 | v2 run 1 | 21/24 | 1.00 | 0.80 | $0.0129 | $0.00061 |
| Haiku 5.5 | v2 run 2 | 21/24 | 1.00 | 0.76 | $0.0130 | $0.00062 |

**The prompt change (v2).** In v1 every one of the 11 failing rows was an extra finding, none a miss. One group was a real judge error: for claim C3 (population "all approved patients") the judge invented a narrower population and reported `widened_population`. The fix is one sentence in rule 4: judge against the claim's own population field, do not use the rule for C3, and put a group outside the label under `off_label`. J11 now passes on both models. Nothing that passed in v1 fails in v2. The failures and their groups are in `outputs/failures.md`.

### The model picked

**Haiku 5.5** for judge evaluation. Both models clear the floor, so none was dropped, and Haiku is the cheapest per completed task, about 16 times cheaper ($0.0006 against $0.0098 on v2), with recall of 1.00 in all three runs and one case fewer correct than Sonnet. It also runs the CI smoke check. This pick was not applied to the pipeline: `MODEL` in `config.py` is still `claude-sonnet-5-5`.

### Limits

- **The labels were written by Claude and have not been reviewed by a human.** Agreement measures fit to those labels, not correctness. J06, J09 and J20 fail on both models mostly because of extra findings that are arguable readings of the same sentence.
- **Small and noisy.** 24 cases, one run per model for v1, two for v2, and the judge is not deterministic. A one-case difference is within noise. J06 (Sonnet) and J23 (Haiku) began passing under v2 although the change did not target them.
- **A side effect on Sonnet.** With v2, Sonnet no longer reports the expected `widened_population` on J20 in either run (Haiku still does). That takes its recall from 1.00 to 0.94 and is not caught by a case-level regression check.
- **The production path was not re-measured.** The numbers use the inlined-label prompt. The same sentence is in `prompts/compliance.md`, but the tool-using path the pipeline runs was not scored.
- **The floor is my choice.** Re-pick with a different floor from the saved logs if you disagree.
- **The fix grader is lightly validated.** The rubric was tuned on the same 8 fixes it was scored on, so 7/8 is optimistic.
- **The batch runner has only run on 3 cases and both models.** The full 24-case batch has not been run.
- **The smoke check needs the `ANTHROPIC_API_KEY` repository secret** and does not work for pull requests from forks.
