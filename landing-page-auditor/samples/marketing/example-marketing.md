# v1.3.1

# Marketing landing page audit

SYNTHETIC FIXTURE DATA

Offer: Cloud invoicing software for small businesses
Audience: Small businesses that bill clients
Period: 2026-11-17 to 2026-12-14 · Currency: USD

## Input coverage

| Input | Provided | Accepted rows | Excluded rows |
|---|---|---|---|
| search_terms | True | 4 | 0 |
| geography | True | 2 | 0 |
| targeting | True | 1 | 0 |
| commercial | True | 2 | 0 |

Completion ledger verified: False

## Commercial interpretation

Status: verified_counts
Primary goal: qualified_lead
Targets: CPA 10.0 / ROAS Not supplied

- Verified primary outcomes: 7.00
- Reported actual revenue: Not established from available evidence
- Cost per primary outcome: 14.29
- Revenue / ad spend: Not established from available evidence

## Prioritized findings

### 1. Geographic

Affected cost: 30.00 USD · Evidence weight: 0.95 · Basis: geography

Evidence: {"physical_location": "IN", "declared_service_coverage": ["GB", "US"]}

Action: Verify service eligibility, then review location exclusions and presence-versus-interest targeting. If this market is valid, localize availability, currency and messaging instead.

### 2. Commercial

Affected cost: 100.00 USD · Evidence weight: 0.9 · Basis: reviewed

Evidence: {"status": "verified_counts", "primary_goal": "qualified_lead", "target_cpa": 10.0, "target_roas": null, "verified_goal_count": 7.0, "reported_actual_revenue": null, "cpa": 14.285714285714286, "roas": null, "campaign_cost": 100.0, "target_assessment": "eligible"}

Action: Investigate the highest-confidence traffic, geography and page findings against the primary outcome. Above-target CPA or below-target ROAS does not identify a page as the cause.

### 3. Ad Message

Affected cost: 10.00 USD · Evidence weight: 0.9 · Basis: reviewed

Evidence: {"search_term": "invoicing for freelancers", "review_evidence": "Synthetic review: appropriate service query; fixture ad and page describe payroll software instead."}

Action: Match the verified offer and search intent in the ad assets; test specific benefits and CTA.

### 4. Landing Page

Affected cost: 10.00 USD · Evidence weight: 0.9 · Basis: reviewed

Evidence: {"search_term": "invoicing for freelancers", "review_evidence": "Synthetic review: appropriate service query; fixture ad and page describe payroll software instead."}

Action: Match the verified offer and search intent in the page H1, opening offer and CTA, or route to the appropriate service/product page.

### 5. Traffic

Affected cost: 20.00 USD · Evidence weight: 0.65 · Basis: rule

Evidence: {"search_term": "free invoice template", "intent": "off_offer", "basis": ["invoice template"]}

Action: Review this query against the actual offer. If unsuitable, draft a targeted negative or separate intent/ad group; check valuable conversion evidence before excluding.

## Interpretation limits

- Affected-cost figures can overlap; do not sum them or call them recoverable waste.
- Rules are user-declared intent hypotheses unless explicitly reviewed with evidence.
- Search term visibility is partial; no hidden-term intent or spend is inferred.
- Physical-country data are campaign-level; no geographic spend is allocated to a keyword or page.
- Conversion value is not assumed to be revenue; optional data can remain unavailable.
- Context analysis describes a reporting window; it is not a causal before/after experiment or a Google score prediction.
