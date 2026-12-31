"""Stage 4 - Baseline and intermediate models, with experiment tracking.   (PLACEHOLDER)

Owner : Siham Kassim (ugr/31228/15)         Planned: Day 2, Sat 2027-01-02

Inputs
    data/processed/train.csv, val.csv          splits from stage 3
    src.features.build_preprocessor()          unfitted preprocessing from stage 3
    configs/config.yaml                        seed and primary metric

Outputs
    models/<model_name>.joblib                 each fitted candidate pipeline (large ones are not committed)
    reports/tables/model_comparison.csv        validation metrics for every model
    reports/tables/experiment_log.csv          one row per run: parameters, metrics, time
    mlruns/                                    MLflow tracking data (not committed)

Rules for this stage
    * Train and compare on the training and validation splits only. The test split is
      reserved for stage 5.
    * One simple baseline (for example majority class or logistic regression) and at least
      two intermediate models.

Run
    .venv\\Scripts\\python.exe -m src.models

This file is a placeholder. Nothing is implemented here.
"""


def main() -> None:
    raise NotImplementedError("Stage 4 (models) is not implemented yet. Owner: Siham Kassim.")


if __name__ == "__main__":
    main()
