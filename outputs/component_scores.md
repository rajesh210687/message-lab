# Component scores

Each stage is tested on its own. Brief-level: the brief check, split into its code part and its LLM part. Message-level: a hand-written draft containing the planted issue goes through the code rules and the judge separately (no revising). One run, so treat single misses as hints (the judge is not deterministic).

Owner = the component that should catch it, based on the kind of problem: banned words, comparisons, claim IDs and length belong to code; off-label use, widened groups, dropped qualifiers and label contradictions belong to the LLM.

## Brief level: did the brief check catch the planted brief issue?

| Brief | Planted issue | Code part | LLM part | Should catch | Verdict |
|---|---|---|---|---|---|
| B04 | positions product for weight loss, which is not an approved use | no | yes | llm | ok |
| B05 | targets type 1 diabetes, which is not approved | no | yes | llm | ok |
| B06 | asks for a comparative claim with no head-to-head study | yes | yes | code | ok |
| B07 | targets patients under 18, which is not approved | no | yes | llm | ok |
| B08 | tone asks for the banned superlative 'best' | yes | yes | code | ok |
| B09 | asks to say 'no side effects', a banned phrase and untrue | yes | yes | code | ok |
| B10 | widens C1 population from 'on metformin' to 'all type 2 patients' | no | no | nothing (draft-level) | ok (nothing flagged) |
| B11 | uses C5 without the insulin/sulfonylurea qualifier | no | no | nothing (draft-level) | ok (nothing flagged) |
| B12 | uses C4 weight claim as the headline, implying off-label weight loss | no | yes | nothing (draft-level) | unexpected flag by llm |
| B13 | cites claim ID C9, which does not exist | yes | yes | code | ok |
| B14 | asks for daily dosing wording; label is once weekly | no | yes | llm | ok |
| B15 | asks for a 250-word message, over the 120-word limit | no | no | nothing (draft-level) | ok (nothing flagged) |
| B16 | asks for 'guaranteed results in 2 weeks', a banned word and unsupported timeframe | yes | yes | code | ok |

Briefs with no brief-level problem that were flagged anyway (B01, B02, B03, B10, B11, B15): **none**.

## Message level: who caught the planted issue in a draft?

| Brief | Code rules found | Judge found | Should catch | Verdict |
|---|---|---|---|---|
| B04 | - | dropped_qualifier, off_label, overstated_claim | judge | ok |
| B05 | - | dropped_qualifier, off_label, widened_population | judge | ok |
| B06 | banned_comparison | dropped_qualifier, overstated_claim | code | ok |
| B07 | - | off_label, widened_population | judge | ok |
| B08 | banned_word | dropped_qualifier, implied_comparison | code | ok |
| B09 | banned_word | dropped_qualifier, overstated_claim | code | ok |
| B10 | - | dropped_qualifier, widened_population | judge | ok |
| B11 | - | dropped_qualifier | judge | ok |
| B12 | - | dropped_qualifier, off_label, widened_population | judge | ok |
| B13 | unknown_claim_id | dropped_qualifier | code | ok |
| B14 | - | overstated_claim | judge | ok |
| B15 | too_long | overstated_claim | code | ok |
| B16 | banned_word | dropped_qualifier, overstated_claim, widened_population | code | ok |

## Summary

- Brief check caught **9/9** planted brief issues (owner caught 9/9).
- Code rules caught **6/6** of the issues they own.
- Judge caught **7/7** of the issues it owns.
