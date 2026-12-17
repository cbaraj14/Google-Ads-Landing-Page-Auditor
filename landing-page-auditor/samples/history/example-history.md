# v1.1.0

# Google diagnostics and internal audit history

SYNTHETIC FIXTURE DATA

Google diagnostics are keyword-level current snapshots. Candidate ad pairings are not served combinations. Rolling performance windows must not be summed. Internal score changes are not evidence of causation or Google algorithm replication.

Coverage: {"complete_runs": 3, "ignored_orphan_rows": 0, "keyword_snapshots": 3, "candidate_comparisons": 3, "matched": 3}

## Actual Google diagnostics (one row per keyword snapshot)

| Captured UTC | Keyword identity | QS | Landing page | Ad relevance | Expected CTR | CTR % | CPA | QS change |
|---|---|---|---|---|---|---|---|---|
| 2026-12-01T12:00:00Z | 1234567890/100/200/300 | 3.0 | BELOW_AVERAGE | ABOVE_AVERAGE | BELOW_AVERAGE | 4.5 | 33.333333333333336 | None |
| 2026-12-08T12:00:00Z | 1234567890/100/200/300 | 5.0 | AVERAGE | ABOVE_AVERAGE | AVERAGE | 6.5 | 20.0 | 2.0 |
| 2026-12-15T12:00:00Z | 1234567890/100/200/300 | 7.0 | ABOVE_AVERAGE | ABOVE_AVERAGE | AVERAGE | 8.0 | 14.285714285714286 | 2.0 |

## Internal comparisons

- fixture-01 / 300 / ad 400: matched; scores={'keyword_page': 45, 'ad_page': 50, 'technical': 55, 'overall': 49}; changes=None
- fixture-08 / 300 / ad 400: matched; scores={'keyword_page': 65, 'ad_page': 70, 'technical': 75, 'overall': 69}; changes={'keyword_page': 20, 'ad_page': 20, 'technical': 20, 'overall': 20}
- fixture-15 / 300 / ad 400: matched; scores={'keyword_page': 80, 'ad_page': 85, 'technical': 90, 'overall': 84}; changes={'keyword_page': 15, 'ad_page': 15, 'technical': 15, 'overall': 15}
