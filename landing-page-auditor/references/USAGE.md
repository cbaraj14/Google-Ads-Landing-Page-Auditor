# v1.3.0

# CONFIG

Edit `config.toml` for the model, weights and thresholds. CSV columns specify per-audit URLs and ad inputs. Use a fresh output folder for each run. Commands below assume the shell's current directory is the extracted `landing-page-auditor` folder.

# Install

Add the skill to your agent: in Claude, upload the ZIP as a skill (or place the folder under `~/.claude/skills/`); in Codex, place it under `~/.codex/skills/landing-page-auditor` and invoke `$landing-page-auditor`. Start a new chat afterwards. Copying the skill is separate from dependency installation. Nothing in this ZIP installs globally or modifies Google Ads.

Requires Python 3.11–3.13 (3.12 recommended; on 3.10, `pip install tomli` lets `--config` and `marketing.py` read TOML), Node.js 22.19+ or 24+, npm, Chrome and disk space for PyTorch/model weights. A model-capable agent is needed for the final qualitative assessment and copy recommendations. Automated CLI reporting works without an agent.

Setup in the skill folder:

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m playwright install chromium
npm install --no-save --package-lock=false lighthouse@13.8.0
```

On Windows use `.venv\Scripts\python.exe`. If using another Lighthouse version, record its version and rerun validation. Python dependency ranges allow compatible updates; record `pip freeze` in your environment for repeatability. This is not a hash-locked environment. First model use downloads Hugging Face weights; `local_models_only=true` prevents later downloads. Do not enable remote model code.

Alternatively set `browser_executable` in config to an installed Chrome executable to use it for Playwright capture without downloading a separate Chromium build. Lighthouse also needs Chrome; when it is not auto-detected, set the standard `CHROME_PATH` environment variable to that executable.

# Inputs

To build the input CSV from Google Ads data, see [DATA-SOURCES.md](DATA-SOURCES.md) and run:

```bash
python3 scripts/ads_to_csv.py --keywords raw/keywords.json --ads raw/ads.json --output runs/my-audit/input.csv
```

It reads connector JSON or Google Ads UI CSV downloads and writes `input.coverage.json` with warnings (truncated pulls, name-only joins, missing Quality Score parts).


Required CSV columns: `url,keyword,ad_headlines,ad_descriptions`. Optional: `html_path,lighthouse_json`. Paths resolve relative to the CSV file. Quote fields containing commas. Multiple RSA headlines can use a ` | ` separator; this tool evaluates their combined text, not Google's exact served combinations. Comments beginning with `#` are ignored. Keep credentials and private customer information out of inputs.

Optional `google_landing_page_experience`, `google_ad_relevance` and `google_quality_score` columns are preserved as supplied diagnostics in JSON. They do not influence internal scores and are not verified by the script. Use them for subsequent calibration and change tracking. Repeated URLs reuse captures and Lighthouse within a batch; `page_evidence_dir` identifies the row folder holding shared browser/technical artifacts.

Live audit:

```bash
.venv/bin/python scripts/audit.py --input my-input.csv --output runs/my-audit --config config.toml
```

The included URLs are illustrative, not live test targets. Use saved sample HTML:

```bash
.venv/bin/python scripts/audit.py --input samples/input.csv --output runs/sample-semantic --config config.toml --offline --skip-lighthouse
```

This executes actual semantic inference but produces partial output because Lighthouse is absent. To inspect the workflow without downloading a model:

```bash
.venv/bin/python scripts/audit.py --input samples/input.csv --output runs/sample-offline --offline --skip-semantic --skip-lighthouse
```

Scores are unscored in that mode. Exit code `0` means every row completed its internal audit; `2` means partial/unscored results; other nonzero exits mean setup/input failures. Read the output before deciding whether to rerun.

To reuse an existing Lighthouse report, add its path to `lighthouse_json`. Supply a genuine mobile JSON report generated for the same requested URL; the engine rejects desktop or mismatched URL reports. Imported evidence is marked for manual freshness checking. The engine accepts one report per row in import mode; it cannot compute repeated-run medians from that single report.

# Outputs

- `audit.json`: component scores, raw model scores, quoted evidence, findings, errors and settings.
- `report.md`: readable automated report.
- `row-NNN/page.json`: captured content and page metadata.
- Live mode: mobile screenshot, rendered HTML and raw Lighthouse JSON files.
- Agent workflow: `recommendations.md` adds verified diagnoses, proposed H1/opening/CTA rewrites and a test plan.

Raw capture files may contain page data; store privately and delete according to your retention rules. Use fresh folders to avoid confusing old screenshots with failed captures.

# Jupyter notebook

The same implementation is importable in a notebook. Set the first line of your notebook code cell to a version comment, define input/output/config values at the top, add the skill's `scripts` directory to the Python path, then import `run_audit` from `audit` and call it with `input_csv`, `output_dir`, and an optional config dictionary. No CLI subprocess is required. Run setup in that notebook's Python environment. The synchronous Playwright live-capture function may conflict with a running notebook event loop; run live capture through the CLI from the notebook when that occurs, or use saved HTML with the direct function. Offline semantic inference works directly.

# Prompt for the installed skill

“Use $landing-page-auditor to evaluate the attached keyword/ad CSV. Run available scoring components, identify promise mismatches, and propose H1, opening paragraph and CTA changes using only supported facts. Include exact page evidence and technical audit IDs. Separate internal scores from Google's actual ratings.”

# Validate locally

```bash
python3 -m unittest discover -s tests -v
```

Tests use an injected scorer and synthetic Lighthouse fixtures to check orchestration and failure handling. They do not establish predictive accuracy. See `VALIDATION.md` at the package root for actual checks performed before delivery.

For a real semantic smoke test after installing dependencies, run `.venv/bin/python scripts/verify_semantic.py`. It loads the actual model and checks whether it ranks the relevant sample above the unrelated one; it does not validate Google rating prediction.

# Google diagnostics and history

For the new Google Ads snapshot collector, CSV export, input preparation, historical comparisons and fixture examples, read [HISTORY.md](HISTORY.md). The collector runs inside Google Ads; the Python comparison functions are Jupyter-compatible. Account execution was not performed during packaging; fixtures validate collector behavior and joins.

# Marketing input upgrade (v1.2.0)

Read [MARKETING.md](MARKETING.md) for the business profile, term/geography/target reports and optional conversion/revenue inputs. The new standard-library Python analysis does not require another model download. Existing page scoring and history functions remain available.
