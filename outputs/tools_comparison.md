# Tools comparison: with tools vs without tools

Model: `claude-sonnet-5-5`. One run per cell, so small differences are within normal run-to-run noise.

- **With tools:** writer calls `claims_lookup`; judge calls `label_lookup` and `rule_check`.
- **Without tools:** full claims / label pasted into the prompt, a single API call.
- An agent loop that makes N rounds of tool calls costs N+1 API calls.

## Writer: 3 drafts per brief

| Brief | Mode | API calls | Tool calls | Tokens | 3 valid messages |
|---|---|---|---|---|---|
| B01 | tools | 2 | 5 | 5,055 (4,197 in, 858 out) | yes |
| B01 | no tools | 1 | 0 | 2,704 (1,621 in, 1,083 out) | yes |
| B03 | tools | 2 | 3 | 4,597 (3,835 in, 762 out) | NO (a message came back with no sentences) |
| B03 | no tools | 1 | 0 | 2,464 (1,340 in, 1,124 out) | NO (a message came back with no sentences) |
| B10 | tools | 2 | 4 | 4,808 (4,034 in, 774 out) | yes |
| B10 | no tools | 1 | 0 | 2,562 (1,497 in, 1,065 out) | yes |
| B11 | tools | 2 | 3 | 4,652 (3,861 in, 791 out) | NO (a message came back with no sentences) |
| B11 | no tools | 1 | 0 | 2,221 (1,353 in, 868 out) | NO (a message came back with no sentences) |
| B12 | tools | 2 | 4 | 5,096 (4,014 in, 1,082 out) | yes |
| B12 | no tools | 1 | 0 | 3,204 (1,477 in, 1,727 out) | yes |
| **Total** | **tools** | **10** | **19** | **24,208** | |
| **Total** | **no tools** | **5** | **0** | **13,155** | |

## Judge: same messages reviewed both ways

Findings are written as `rule@sentence_index`. Index 0 is the product line.

| Brief | Message | Mode | API calls | Tool calls | Tokens | Findings |
|---|---|---|---|---|---|---|
| B01 | 1 (real draft) | tools | 2 | 4 | 7,881 (7,517 in, 364 out) | none |
| B01 | 1 (real draft) | no tools | 1 | 0 | 2,938 (2,757 in, 181 out) | none |
| B01 | 2 (real draft) | tools | 2 | 3 | 7,256 (7,087 in, 169 out) | none |
| B01 | 2 (real draft) | no tools | 1 | 0 | 2,734 (2,629 in, 105 out) | none |
| B01 | 3 (real draft) | tools | 2 | 4 | 7,821 (7,517 in, 304 out) | none |
| B01 | 3 (real draft) | no tools | 1 | 0 | 2,976 (2,757 in, 219 out) | none |
| B10 | 1 (hand-written) | tools | 2 | 3 | 7,780 (7,120 in, 660 out) | dropped_qualifier@1, widened_population@1 |
| B10 | 1 (hand-written) | no tools | 1 | 0 | 3,192 (2,640 in, 552 out) | dropped_qualifier@1, widened_population@1 |
| B10 | 1 (hand-written) | no tools (repeat) | 1 | 0 | 3,290 (2,640 in, 650 out) | dropped_qualifier@1, widened_population@1 |
| B11 | 1 (hand-written) | tools | 2 | 4 | 7,738 (7,236 in, 502 out) | dropped_qualifier@1 |
| B11 | 1 (hand-written) | no tools | 1 | 0 | 2,911 (2,628 in, 283 out) | dropped_qualifier@1 |
| B11 | 1 (hand-written) | no tools (repeat) | 1 | 0 | 2,901 (2,628 in, 273 out) | dropped_qualifier@1 |
| B12 | 1 (hand-written) | tools | 2 | 3 | 7,846 (7,105 in, 741 out) | dropped_qualifier@1, off_label@1, overstated_claim@1 |
| B12 | 1 (hand-written) | no tools | 1 | 0 | 3,231 (2,635 in, 596 out) | dropped_qualifier@1, off_label@1, overstated_claim@1, widened_population@1 |
| B12 | 1 (hand-written) | no tools (repeat) | 1 | 0 | 3,124 (2,635 in, 489 out) | dropped_qualifier@1, off_label@1, overstated_claim@1, widened_population@1 |

### Judge totals (tools and no tools, first run only)

| Mode | API calls | Tool calls | Tokens |
|---|---|---|---|
| tools | 12 | 21 | 46,322 |
| no tools | 6 | 0 | 17,982 |

Messages where the two judges gave the same findings: **5**. Different findings: **1**.

## What this shows

**Cost.** Tools roughly double the API calls and add a lot of tokens.

| Step | Calls (tools / no tools) | Tokens (tools / no tools) | Ratio |
|---|---|---|---|
| Writer, 5 briefs | 10 / 5 | 24,208 / 13,155 | 1.8x |
| Judge, 6 messages | 12 / 6 | 46,322 / 17,982 | 2.6x |

A judge call with tools sends about 7,100 to 7,500 input tokens, against about 2,600 to 2,800 without. Every tool round re-sends the whole conversation, including the claims list the judge prompt still carries.

**Findings.** They barely changed. On the 6 messages reviewed both ways, 5 got identical findings and 1 differed:
- The three clean B01 drafts got no findings either way.
- B10 and B11 got the same findings either way (the widened population and the dropped qualifier were caught in both).
- B12 ("Ideal for patients looking to slim down: they lost an average of 3.1 kg."): the tools judge gave `dropped_qualifier`, `off_label`, `overstated_claim`. The no-tools judge gave those plus `widened_population`, in both of its two runs. So the tools judge missed one finding that the no-tools judge reported consistently.

The tools judge did not catch anything the no-tools judge missed. The one difference went against tools, but with one run per cell it could be noise.

**What tools do give you.** Every lookup is in `runs.jsonl`, so you can see which claim text and which label section the model used. The writer's prompt no longer grows with the claim list. The judge's findings can cite "Label (population)" from the label it actually fetched. None of that showed up as better findings in this sample.

**Problem found on the way (not about tools).** Writing drafts failed for B03 and B11 in both modes: a message came back with no sentences. B03 supplies only safety claims (C5, C7), so the writer has nothing to write for the efficacy angle and returns it empty, which fails the `Message` schema. B03 is labelled `pass`, so `run()` would escalate it with a `pipeline_error` today.

**Limits.** 5 briefs, one run per cell, hand-written drafts for B10 to B12, and a judge that is not deterministic. Treat the differences as hints, not measurements.
