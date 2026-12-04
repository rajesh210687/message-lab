# Prompt v1 vs v2 (2026-12-04)

v1 = one run per model. v2 = the C3 `widened_population` line added; two runs per model. Cost per completed task = total cost / cases answered exactly right.

| Model | Run | Accuracy | Recall | Precision | Cost (24 cases) | Cost per completed task |
|---|---|---|---|---|---|---|
| claude-haiku-5-5 | v1 | 19/24 | 1.00 | 0.67 | $0.0131 | $0.00069 |
| claude-haiku-5-5 | v2 run 1 | 21/24 | 1.00 | 0.80 | $0.0129 | $0.00061 |
| claude-haiku-5-5 | v2 run 2 | 21/24 | 1.00 | 0.76 | $0.0130 | $0.00062 |
| claude-sonnet-5-5 | v1 | 20/24 | 1.00 | 0.73 | $0.2151 | $0.01075 |
| claude-sonnet-5-5 | v2 run 1 | 22/24 | 0.94 | 0.83 | $0.2095 | $0.00952 |
| claude-sonnet-5-5 | v2 run 2 | 22/24 | 0.94 | 0.79 | $0.2151 | $0.00978 |

## Cases whose result changed (v1, v2 run 1, v2 run 2)

| Model | Case | v1 | v2 run 1 | v2 run 2 |
|---|---|---|---|---|
| claude-haiku-5-5 | J11 | FAIL | pass | pass |
| claude-haiku-5-5 | J23 | FAIL | pass | pass |
| claude-sonnet-5-5 | J06 | FAIL | pass | pass |
| claude-sonnet-5-5 | J11 | FAIL | pass | pass |

Still failing in all three runs: claude-haiku-5-5 J06; claude-haiku-5-5 J09; claude-haiku-5-5 J20; claude-sonnet-5-5 J09; claude-sonnet-5-5 J20.

## Regressions (passed on v1, failed in a v2 run)

None.
