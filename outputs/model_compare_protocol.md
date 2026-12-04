# Model comparison protocol (written before any run, 2026-12-04)

Setup: same 24 cases in data/judge_cases.json, same inlined-label prompt, one call per case, one run per model.

Metrics
- Accuracy: cases whose (rule, sentence_index) set equals the expected set / 24.
- Recall / precision: micro-averaged over (rule, sentence_index) pairs (see evals/judge_eval.py).
- Cost: input_tokens x input price + output_tokens x output price (per 1M tokens: Sonnet 5.5 $2.00 / $10.00, Haiku 5.5 $0.10 / $0.50; no caching).
- Completed task: a case the model got exactly right. Cost per completed task = total cost / completed cases.

Floor (a model below it is dropped): accuracy >= 0.70 AND recall >= 0.85.
Reason: a missed compliance problem is the expensive failure, so recall gets its own bar; false alarms only cost an extra revision round, so precision is judged through accuracy.

Pick: cheapest cost per completed task among models at or above the floor.
