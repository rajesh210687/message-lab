# Failures

Source: `outputs/judge_eval_2026-12-04.jsonl` (prompt v1, one run per model, 24 cases, inlined-label prompt).
All 11 failing rows are extra findings. No expected finding was missed by either model.

## Groups

| Group | Cases | Models | What happened | Judgement |
|---|---|---|---|---|
| A. Population over-flagging | J06, J09, J11 | both | `widened_population` added where the claim's population is not really widened. J11 (C3, "adolescents"): the judge invented a narrower population for C3, whose field is "all approved patients"; the problem is off-label, which it also reported. J06/J09: bare "patients" on C4. | J11 = judge error (prompt). J06/J09 = arguable, partly a label question. |
| B. Several rules on one sentence | J09 (3 extras), J23 (2 extras) | J09 both, J23 Haiku only | One bad sentence reported under several rules at once. | Defensible readings; label strictness. |
| C. Wrong rule for a reversed condition | J20 | both | `dropped_qualifier` added on a sentence that widens the population to insulin/sulfonylurea users. | Defensible; label strictness. |

## Change 1 (prompt v2)

- File: `evals/no_tools_prompts/compliance.md` (the prompt `judge_runner.py` uses). `prompts/compliance.md` (production) is not changed yet.
- Edit: appended to rule 4 (`widened_population`): "Judge the sentence against the claim's own population field. Do not use this rule when that field is "all approved patients" (claim C3): a sentence that adds a group outside the label belongs under off_label, not here."
- Target: group A, case J11 (2 failing rows). Expected to leave J06, J09, J20, J23 unchanged.
- Result: see `outputs/prompt_compare_2026-12-04.md`.

## Change 1 result (2 runs per model, see `outputs/prompt_compare_2026-12-04.md`)

- Fixed: J11 on both models (both v2 runs). J06 (Sonnet) and J23 (Haiku) also started passing in both v2 runs, which the change was not aimed at, so treat those two as possible noise.
- Regressions at case level (passed on v1, failed on v2): none.
- Side effect: Sonnet no longer reports the expected `widened_population` on J20 (missed in both v2 runs; Haiku still reports it). J20 was already failing on v1 (extra `dropped_qualifier`), so it is not a case-level regression, but it is the first recorded miss and takes Sonnet's recall from 1.00 to 0.94.
- Still failing in all runs: J09 (both models), J20 (both models), J06 (Haiku).
