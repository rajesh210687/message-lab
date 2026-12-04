# Judge model comparison (2026-12-04)

Floor: accuracy >= 0.70 and recall >= 0.85. Cost per completed task = total cost / cases answered exactly right. One run per model, 24 cases.

| Model | Accuracy | Recall | Precision | Cost (24 cases) | Cost per completed task | Avg latency | Tokens in/out | Floor |
|---|---|---|---|---|---|---|---|---|
| claude-haiku-5-5 | 19/24 (79%) | 1.00 | 0.67 | $0.0131 | $0.00069 | 2.9s | 63796/13495 | pass |
| claude-sonnet-5-5 | 20/24 (83%) | 1.00 | 0.73 | $0.2151 | $0.01075 | 3.2s | 63796/8750 | pass |

Failed cases per model:
- claude-haiku-5-5: J06 (missing [], extra [['widened_population', 1]]); J09 (missing [], extra [['dropped_qualifier', 1], ['overstated_claim', 1], ['widened_population', 1]]); J11 (missing [], extra [['widened_population', 1]]); J20 (missing [], extra [['dropped_qualifier', 1]]); J23 (missing [], extra [['off_label', 1], ['overstated_claim', 1]])
- claude-sonnet-5-5: J06 (missing [], extra [['widened_population', 1]]); J09 (missing [], extra [['dropped_qualifier', 1], ['overstated_claim', 1], ['widened_population', 1]]); J11 (missing [], extra [['widened_population', 1]]); J20 (missing [], extra [['dropped_qualifier', 1]])

Cheapest model above the floor: **claude-haiku-5-5**.
