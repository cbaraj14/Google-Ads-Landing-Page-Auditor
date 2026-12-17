# v1.3.1

# CONFIG

Source: the two synthetic HTML files and `input.csv` in this folder. This is an illustrative manual review, not a real account audit or evidence of Google's ratings. Numerical scores must come from an actual run.

# Example specific recommendations

## Unrelated destination: mismatched.html

Evidence: the ad promises “Invoicing Software for Small Business” and a “free trial”; the captured H1 is “Grow your business” and the body discusses office design and indoor plants.

Diagnosis: the destination addresses a different need. This is stronger evidence than merely failing to repeat a keyword.

Priority: high. First find an existing page that actually offers the advertised invoicing product and change the destination to that page. If this business does not sell invoicing software, correct the campaign rather than adding unsupported claims to the page. If building a new page is appropriate, use verified business facts and draft:

- H1 proposal: “Invoicing Software for Small Business”.
- Opening proposal: “Send invoices and track payments in one cloud app.” Confirm that this accurately describes the product before use.
- CTA proposal: “Start free trial”, assuming a trial is the actual next step.
- Offer correction: verify whether a free trial exists. If it exists, explain its length and conditions; otherwise remove the trial promise from the ad.

Validation: inspect the final URL and mobile screenshot; check that the sign-up form works without creating a real account. Test the destination change while keeping ad messaging constant, then compare trial sign-ups, paid conversions and actual Google component diagnostics.

## Relevant destination: aligned.html

Evidence: the H1 names invoicing software for small business; the body covers sending invoices, online payments, reminders and reports; a free-trial CTA is present.

Diagnosis: content supports the intent and ad promise. Do not invent a weak-relevance issue just to produce recommendations. Technical quality still needs Lighthouse evidence and a mobile capture.

Potential improvement, conditional on verified customer needs: add pricing or plan limits near the trial CTA and state whether a card is required. This is a test hypothesis, not an established deficiency or guaranteed score improvement.
