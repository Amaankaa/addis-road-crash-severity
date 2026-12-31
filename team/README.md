# Team guide

Project: **Addis Ababa Road-Crash Severity Predictor** (SEng5305, Introduction to Machine Learning). Deadline: **Wednesday 2027-01-06, 12:00 noon**.

Each of the five members owns one stage of the pipeline: the code, the tests, a guide in this folder, and the matching sections of the report. Everyone pushes their own work through a pull request from their own GitHub account. Amanuel reviews, merges and integrates.

## Responsibility table

| # | Member | Student ID | Stage | Code | Tests | Guide (this folder) | Day |
|---|---|---|---|---|---|---|---|
| 1 | Betty Oda | ugr/30298/15 | Data acquisition, validation and cleaning | `src/data_acquisition.py` | `tests/test_data_acquisition.py` | `betty-oda.md` | Day 1, Fri 2027-01-01 |
| 2 | Bethlehem Derbie | ugr/30293/15 | Exploratory data analysis and visualization | `src/eda.py` | `tests/test_eda.py` | `bethlehem-derbie.md` | Day 1, Fri 2027-01-01 |
| 3 | Amanuel Merara | ugr/30138/15 | Feature engineering, preprocessing, train/validation/test split (also repository owner and integrator) | `src/features.py` | `tests/test_features.py` | `amanuel-merara.md` | Day 2, Sat 2027-01-02 |
| 4 | Siham Kassim | ugr/31228/15 | Baseline and intermediate models, experiment tracking | `src/models.py` | `tests/test_models.py` | `siham-kassim.md` | Day 2, Sat 2027-01-02 |
| 5 | Biruh Alemayehu | ugr/36185/16 | Tuning, final test evaluation, error analysis, deployment demo | `src/evaluate_deploy.py`, `app/` | `tests/test_evaluate_deploy.py` | `biruh-alemayehu.md` | Day 3, Sun 2027-01-03 |

Shared files (config, helpers, runner, documents) are in the scaffold and belong to Amanuel: `configs/config.yaml`, `src/utils.py`, `run_pipeline.py`, `docs/stage_contracts.md`.

## Schedule

| Date | Day | What happens |
|---|---|---|
| Fri 2027-01-01 | Day 1 | Betty (stage 1) and Bethlehem (stage 2) run their stages and open pull requests |
| Sat 2027-01-02 | Day 2 | Amanuel (stage 3) and Siham (stage 4) build, test and push their stages |
| Sun 2027-01-03 | Day 3 | Biruh (stage 5). Final integration, the report draft and the full pipeline run |
| Mon 2027-01-04 and Tue 2027-01-05 | Review | Everyone reviews the report and repository, fixes problems, checks every number against the saved files |
| Wed 2027-01-06, 12:00 | Deadline | Submit the report (`.docx` and `.pdf`) and the repository link |

## Handoffs: who gives what to whom

```
Betty ──► data/interim/rta_clean.csv + data-quality reports ──► Bethlehem  (needs the cleaned file)
Betty ──► data/interim/rta_clean.csv ───────────────────────► Amanuel    (needs the cleaned file)
Bethlehem ──► reports/eda_findings.md + EDA tables ─────────► Amanuel    (guides feature and leakage decisions)
Amanuel ──► train/val/test splits + build_preprocessor() ───► Siham      (trains models on train, compares on val)
Amanuel ──► all three splits + build_preprocessor() ────────► Biruh      (tunes, then tests once)
Siham ──► models/*.joblib + model_comparison.csv ───────────► Biruh      (chooses and tunes the final model)
Biruh ──► final pipeline, test metrics, demo ───────────────► Amanuel    (final integration and report)
```

The exact files, formats and commands for each handoff are in [`../docs/stage_contracts.md`](../docs/stage_contracts.md).

## Run order

1. `.venv\Scripts\python.exe -m src.data_acquisition` (stage 1)
2. `.venv\Scripts\python.exe -m src.eda` (stage 2)
3. `.venv\Scripts\python.exe -m src.features` (stage 3)
4. `.venv\Scripts\python.exe -m src.models` (stage 4)
5. `.venv\Scripts\python.exe -m src.evaluate_deploy` (stage 5)

Or all at once: `.venv\Scripts\python.exe run_pipeline.py`. Stage 2 needs stage 1's output; stage 3 needs stage 1's output (and should read stage 2's findings); stage 4 needs stage 3; stage 5 needs stages 3 and 4.

## What each stage contains (so the effort is shared fairly)

| Stage | Main pieces of work |
|---|---|
| 1. Betty | download with checksum and fallback; schema and value validation; quality profile; 17 documented cleaning decisions with a log; tests; report sections 8 and the cleaning part of 10 |
| 2. Bethlehem | 12 figures and 10 tables; missingness analysis; Cramér's V associations; findings file; tests; report section 9 |
| 3. Amanuel | feature engineering (for example hour of day, missing-value indicators); leakage review of casualty-related columns; stratified split with a fixed seed; unfitted preprocessing pipeline; tests; report section 10 (features, encoding, scaling, split) |
| 4. Siham | baseline plus at least two intermediate models; class-imbalance handling; experiment tracking with MLflow and a results table; tests; report section 11 (baseline and intermediate parts) |
| 5. Biruh | hyper-parameter tuning with cross-validation; one evaluation on the test set; confusion matrices, failure cases and feature importance; overfitting check; FastAPI demo with a real sample prediction; tests; report sections 12 and 13 |

Stage 5 is the largest. Amanuel and Siham finish their stages on Day 2, so the team could agree that they help Biruh on Day 3 (for example with the error analysis and the demo tests).

## Proposed ownership of the report sections (Day 3, to be confirmed by the team)

The report outline is fixed (14 numbered sections). Betty's and Bethlehem's sections below are decided; the rest is a proposal that Amanuel may change.

| Section | Proposed writer |
|---|---|
| 1 Title and Metadata | Amanuel |
| 2 Introduction | Bethlehem |
| 3 Background | Betty |
| 4 Statement of the Problem | Bethlehem |
| 5 Objectives | Amanuel |
| 6 Proposed Solution | Amanuel (deployment paragraph: Biruh) |
| 7 Tools and Technologies | Siham |
| 8 Dataset Description | **Betty** |
| 9 Exploratory Data Analysis | **Bethlehem** |
| 10 Data Cleaning and Preprocessing | cleaning part: **Betty**; features, encoding, scaling, leakage, split: Amanuel |
| 11 Modeling | Siham (final tuned model: Biruh) |
| 12 Results and Error Analysis | Biruh |
| 13 Conclusion and Future Work | Biruh |
| 14 References | Betty (only real sources that we used and checked) |

Every member should be able to explain their own stage in the oral discussion: each guide in this folder lists likely questions with answers.

## Working agreements

* One branch per person per day, named after yourself (`betty-oda-day1`). Never push straight to `main`.
* Commit only your own stage's files. Do not commit data files, `.venv`, `mlruns` or secrets.
* Commit from your own account under your own name; nobody commits for someone else.
* Every number or chart in the report must be produced by code in this repository. If a result is disappointing, report it honestly.
* If you change a shared file (`config.yaml`, `utils.py`, a contract), say so in your pull request.

See [`../CONTRIBUTING.md`](../CONTRIBUTING.md) for the step-by-step Git workflow.
