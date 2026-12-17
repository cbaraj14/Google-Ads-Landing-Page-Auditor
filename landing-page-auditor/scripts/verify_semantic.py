# v1.3.1
# CONFIG — real-model smoke test; no synthetic logits are used here.
from pathlib import Path
SKILL_ROOT = Path(__file__).resolve().parents[1]  # Package location for sample assets.
KEYWORD = "invoicing software for small business"  # Intent shared by the two sample pages.
ALIGNED_FILE = SKILL_ROOT / "samples/aligned.html"  # Relevant synthetic service page.
MISMATCHED_FILE = SKILL_ROOT / "samples/mismatched.html"  # Unrelated synthetic article page.

import json
from audit import DEFAULTS, SemanticScorer, evaluate_query, offline_page, passages_for


def main():
    scorer = SemanticScorer(DEFAULTS)
    results = {}
    for label, path in {"aligned": ALIGNED_FILE, "mismatched": MISMATCHED_FILE}.items():
        page = offline_page(path, "https://example.com", DEFAULTS)
        passages, _ = passages_for(page, DEFAULTS)
        results[label] = evaluate_query(KEYWORD, page, passages, scorer, DEFAULTS)
    print(json.dumps(results, indent=2))
    if results["aligned"]["score"] <= results["mismatched"]["score"]:
        raise AssertionError("The real model did not rank the relevant sample above the unrelated sample")
    print("PASS: actual model inference distinguishes these two synthetic pages; this does not validate Google prediction.")


if __name__ == "__main__":
    main()
