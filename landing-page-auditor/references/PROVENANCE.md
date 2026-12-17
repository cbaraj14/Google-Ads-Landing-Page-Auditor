# v1.1.0

# CONFIG

Dependency versions are declared in requirements.txt and USAGE.md. Upstream software and models retain their own licenses. This package does not vendor their executables or model weights.

# Sources and licenses

This is an original integration, not a distribution of the complete Paid Ads product. Its evidence → diagnosis → action workflow and landing-page review dimensions are informed by [AgriciDaniel/claude-ads](https://github.com/AgriciDaniel/claude-ads), particularly the landing-page audit skill. The upstream MIT notice is included conservatively in `UPSTREAM-LICENSES.txt`. Its account-wide health scorer and multi-platform workflows are not imported; this package's landing-page scoring formula is original and explicitly uncalibrated.

[Lighthouse](https://github.com/GoogleChrome/lighthouse) and [Sentence Transformers](https://github.com/huggingface/sentence-transformers) are Apache-2.0 dependencies installed separately. [Playwright](https://github.com/microsoft/playwright) is also Apache-2.0. Their distributions supply applicable license/notice files. The default model [cross-encoder/ms-marco-MiniLM-L6-v2](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2) has its own model card/license; review these before redistributing weights or substituting a model.

Google's help documentation is referenced as evidence, not copied into this skill. No affiliation, endorsement or ability to reproduce Google's proprietary scoring is claimed.

Version 1.1.0 adds an original GAQL collector informed by [Wookstar’s Google Ads Scripts approach](https://github.com/henkisdabro/wookstar-claude-plugins/blob/main/plugins/google-ads-scripts/skills/google-ads-scripts/SKILL.md): correct GAQL sources, server filtering, cost-micros conversion and bounded operations. It does not bundle the full Wookstar plugin pack or any account mutation workflows. The upstream MIT notice is included in UPSTREAM-LICENSES.txt.
