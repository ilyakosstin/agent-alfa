| метод | recall_primary | recall_primary_top3 | precision_gt(primary+acceptable) | manual_good_rate(P+a+plausible) | off_target_rate | same_factor_rate | evidence_grounded | pairs_fully_grounded | judge_mean(1-5) | pairs_out | cost_rub | llm_calls | wall_s | rub_per_primary_hit |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| m1_llm_generator | 0.7 | 0.7 | 0.44 | 0.72 | 0.04 | 0.12 | 0.96 | 0.92 | 4.6 | 25 | 0.5772 | 5 | 75.4 | 0.082 |
| m2_pairwise_judge | 0.5 | 0.5 | 0.524 | 0.952 | 0.0 | 0.095 | 1.0 | 1.0 | 4.89 | 21 | 5.3376 | 490 | 240.1 | 1.068 |
| m3_business_parts | 0.8 | 0.6 | 0.64 | 0.92 | 0.0 | 0.04 | 1.0 | 1.0 | 4.86 | 25 | 2.7848 | 42 | 122.1 | 0.348 |
| m4_risk_vectors | 0.0 | 0.0 | 0.118 | 0.412 | 0.176 | 0.0 | 0.947 | 0.882 | 4.82 | 17 | 2.1817 | 40 | 73.4 | None |
| m5_hypotheses | 0.6 | 0.6 | 0.45 | 0.85 | 0.0 | 0.0 | 0.976 | 0.95 | 4.83 | 20 | 3.3594 | 71 | 138.9 | 0.56 |
| m6_consequence_chains | 0.5 | 0.5 | 0.435 | 0.739 | 0.087 | 0.087 | 0.978 | 0.957 | 4.76 | 23 | 1.8346 | 42 | 130.8 | 0.367 |
| m7_hybrid_vector_llm | 0.3 | 0.3 | 0.583 | 0.75 | 0.167 | 0.25 | 0.917 | 0.833 | 4.65 | 12 | 9.8638 | 29 | 251.6 | 3.288 |