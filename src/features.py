"""Stage 3 - Feature engineering, preprocessing and the train/validation/test split.   (PLACEHOLDER)

Owner : Amanuel Merara (ugr/30138/15)       Planned: Day 2, Sat 2027-01-02

Inputs
    data/interim/rta_clean.csv     cleaned dataset from stage 1
    reports/eda_findings.md        findings from stage 2 (to guide feature decisions)
    configs/config.yaml            split settings and seed

Outputs
    data/processed/train.csv, val.csv, test.csv   stratified split of the cleaned columns plus
                                                  any engineered columns (not committed)
    reports/tables/split_summary.csv              class counts per split
    reports/tables/feature_decisions.csv          which columns are kept, dropped or engineered, and why
    src.features.build_preprocessor()             returns an UNFITTED scikit-learn ColumnTransformer
    src.features.load_splits()                    returns X_train, y_train, X_val, y_val, X_test, y_test

Rules for this stage
    * Fit every encoder / scaler / imputer on the training split only, inside a Pipeline.
    * Decide, and justify in feature_decisions.csv, whether casualty-related columns may be
      used as predictors (leakage review).

Run
    .venv\\Scripts\\python.exe -m src.features

This file is a placeholder. Nothing is implemented here.
"""


def main() -> None:
    raise NotImplementedError("Stage 3 (features) is not implemented yet. Owner: Amanuel Merara.")


if __name__ == "__main__":
    main()
