"""Stage 5 - Tuning, final test evaluation, error analysis and deployment demo.   (PLACEHOLDER)

Owner : Biruh Alemayehu (ugr/36185/16)      Planned: Day 3, Sun 2027-01-03

Inputs
    data/processed/train.csv, val.csv, test.csv   splits from stage 3
    reports/tables/model_comparison.csv           candidate models from stage 4
    models/*.joblib                               fitted candidate pipelines from stage 4

Outputs
    models/final_pipeline.joblib                  the tuned final pipeline (preprocessing + model)
    reports/tables/test_metrics.json              the single evaluation on the held-out test set
    reports/tables/error_analysis.csv             concrete failure cases
    reports/figures/final_*.png                   confusion matrix, per-class metrics, feature importance
    app/main.py                                   small FastAPI (or Streamlit) demo
    reports/tables/sample_prediction.json         one real example request and response

Rules for this stage
    * Tune with cross-validation or the validation split only.
    * Evaluate on the test split once, at the end.

Run
    .venv\\Scripts\\python.exe -m src.evaluate_deploy

This file is a placeholder. Nothing is implemented here.
"""


def main() -> None:
    raise NotImplementedError("Stage 5 (evaluate_deploy) is not implemented yet. Owner: Biruh Alemayehu.")


if __name__ == "__main__":
    main()
