# v1.3.1

# CONFIG

All weights, model settings and review thresholds are editable in `config.toml` / `scripts/audit.py`. They are internal choices, not estimated Google weights.

# Interpretation

The default MS MARCO CrossEncoder judges query/passage relevance. We force identity activation to preserve raw logits. Normalize each logit linearly between the configurable -12 and +10 anchors and clamp to 0–100. Version 1.3.0 widened the anchors from -6/+6: with this model, real logits ran from about -11.5 (unrelated page) to +9.7 (matching page), so the old anchors pushed most H1s and many pages to exactly 0 or 100. The new anchors come from that observed range, not from calibration against Google ratings. Changing anchors changes every score, so `history.py` withholds deltas between runs with different settings. This is not a probability and has no validated correspondence to Google's categories. Other model families can require different prompts, activation, output shape, languages and anchors; review before substituting.

For each row:

- Keyword-page: mean of keyword-to-H1 score and keyword-to-strongest-body-passage score. Title substitutes for absent H1. Both parts are stored (`hero_score`, `body_score`). If the page has neither H1 nor title, the component uses the body score alone (`hero_scored: false`) and a finding says so; an empty heading is no longer scored as an irrelevant one.
- Diagnosis from the two parts: body below `review_below` means no passage answers the query (high priority). Body above it with a low H1 means the content fits but the headline does not (medium, headline fix). The position of the best passage is stored (`best_passage_index` of `passages_scored`); when it sits in the second half of the page a low-priority "appears late" flag is added.
- Ad-page: the same comparison using combined headlines/descriptions as the query.
- Technical: 65% Lighthouse performance, 20% accessibility and 15% best practices, using median category scores over three mobile runs. SEO is available in raw reports but excluded from the aggregate.
- Overall: 40% keyword-page, 35% ad-page, 25% technical, only if all three exist and no evidence error is recorded.

The strongest body passage can overrate a mostly unrelated page. Inspect the quoted evidence, screenshot and offer manually. Separate review of claims and intent is essential; similar words can describe a different business model. The engine evaluates ad-to-page and keyword-to-page relevance, not keyword-to-ad as a separate numerical component.

Passages are capped at 140 words, up to 60 passages. The configured token budget is 512, including query and passage; lengthy ads or unusual tokenization can truncate. Passage cap exhaustion marks the audit partial. Capture truncation and render timing can still omit evidence: compare source content and screenshot. A long mobile screenshot does not by itself locate a CTA above the fold.

Claim checks use English pattern matching: free offers, guarantees, same-day, 24/7, percentages (including decimals such as 99.9%), counts such as 500+ or 10M+, and durations. Before comparing with the page, both sides are normalized so '30-day' matches '30 days', 'hrs' matches 'hours' and 'guaranteed' matches 'guarantee'. Each claim is reported once. Missing 'free' is a review flag, not proof the offer is absent. Conversely, a matching word does not verify offer conditions. CTA and field-count checks are also heuristics. CTA phrases (`cta_terms`) match whole words, so 'start' does not match 'restart'. Page scripts may lazy-load content after the capture wait.

Google's landing page experience uses relevance and usefulness; its reported components compare advertisers on the same searches over 90 days. Neither this tool nor Lighthouse sees that comparison dataset. Conversion rate is not a direct input into the reported landing page status. This tool does not predict expected CTR or Google's 1–10 Quality Score.

# Calibrating to your account

Join audits to keyword-level Google ratings with capture timestamps and page hashes. Hold out entire URLs/ad-group themes when evaluating predictive thresholds; random rows sharing the same page can leak information. Keep brand/nonbrand and language groups distinguishable. Measure confusion matrices, balanced accuracy and coverage on held-out data before attaching Google-like labels. Revalidate after model or template changes. Do not fit and assess on the same examples.

Authoritative references:

- [Google Quality Score](https://support.google.com/google-ads/answer/6167118)
- [Google improvement guidance](https://support.google.com/google-ads/answer/6167130)
- [Lighthouse scoring](https://developer.chrome.com/docs/lighthouse/performance/performance-scoring)
- [Sentence Transformers CrossEncoder](https://sbert.net/docs/cross_encoder/usage/usage.html)
