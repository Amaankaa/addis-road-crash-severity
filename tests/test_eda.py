"""Tests for stage 2 (EDA).

The small DataFrames are test fixtures that exercise the code. They are not
results and never appear in the report. The last test uses the real cleaned
file and is skipped when stage 1 has not been run yet.
"""
import numpy as np
import pandas as pd
import pytest

from src import eda, utils

CFG = utils.load_config()
G = utils.feature_groups(CFG)
ORDER = CFG["schema"]["target_order"]
CLEAN_PATH = utils.resolve_path(CFG["paths"]["clean_csv"])


def synthetic_clean(n=3000, seed=0):
    """A frame that satisfies the stage-1 contract (random content, fixed seed)."""
    rng = np.random.default_rng(seed)
    data = {}
    for col in CFG["schema"]["columns"]:
        if col in G["numeric"]:
            data[col] = rng.integers(1, 5, n)
        elif col == G["time"]:
            data[col] = [f"{h:02d}:{m:02d}:00" for h, m in zip(rng.integers(0, 24, n), rng.integers(0, 60, n))]
        elif col == G["target"]:
            data[col] = rng.choice(ORDER, n, p=[0.8, 0.15, 0.05])
        elif col == "Day_of_week":
            data[col] = rng.choice(eda.DAY_ORDER, n)
        elif col == "Casualty_severity":
            data[col] = rng.choice(["1", "2", "3"], n)
        else:
            data[col] = rng.choice(["A", "B", "C"], n)
    df = pd.DataFrame(data)
    for col in ("Educational_level", "Casualty_class", "Sex_of_casualty"):  # same rows missing in the last two
        df[col] = df[col].astype("str")
    gaps = rng.random(n) < 0.1
    df.loc[gaps, ["Casualty_class", "Sex_of_casualty"]] = np.nan
    df.loc[rng.random(n) < 0.05, "Educational_level"] = np.nan
    return df


# ------------------------------------------------------------ statistics
def test_cramers_v_is_one_for_identical_variables_and_zero_for_independent_ones():
    x = pd.Series(["a", "b"] * 200)
    assert eda.cramers_v(x, x) > 0.99
    independent_x = pd.Series(["a", "a", "b", "b"] * 100)
    independent_y = pd.Series(["u", "v", "u", "v"] * 100)
    assert eda.cramers_v(independent_x, independent_y) == pytest.approx(0.0, abs=1e-9)


def test_cramers_v_is_symmetric_and_zero_for_a_constant_column():
    rng = np.random.default_rng(1)
    x = pd.Series(rng.choice(list("abc"), 300))
    y = pd.Series(rng.choice(list("uvw"), 300))
    assert eda.cramers_v(x, y) == pytest.approx(eda.cramers_v(y, x))
    assert eda.cramers_v(pd.Series(["same"] * 300), y) == 0.0


def test_association_stats_reports_sparse_tables():
    x = pd.Series(["a"] * 5 + ["b"] * 5)
    y = pd.Series(["u", "v", "u", "v", "u", "u", "v", "u", "v", "u"])
    assert eda.association_stats(x, y)["pct_cells_expected_below_5"] == 100.0


# ---------------------------------------------------------------- tables
def test_class_balance_counts_and_percentages():
    df = pd.DataFrame({"Accident_severity": ["Slight Injury"] * 8 + ["Serious Injury"] * 3 + ["Fatal Injury"]})
    out = eda.class_balance(df, "Accident_severity", ORDER)
    assert out["n"].tolist() == [8, 3, 1]
    assert out["pct"].sum() == pytest.approx(100, abs=0.05)
    assert out["ratio_to_smallest_class"].tolist() == [8.0, 3.0, 1.0]


def test_missingness_summary_and_cooccurrence():
    df = pd.DataFrame({"a": [1, None, 3, None], "b": [1, None, 3, None], "c": [None, 2, 3, 4], "d": [1, 2, 3, 4]})
    summary = eda.missingness_summary(df)
    assert dict(zip(summary["column"], summary["n_missing"])) == {"a": 2, "b": 2, "c": 1, "d": 0}
    corr = eda.missingness_cooccurrence(df)
    assert "d" not in corr.columns  # no missing values -> not included
    assert corr.loc["a", "b"] == 1.0 and corr.loc["a", "c"] < 0
    groups = eda.identical_missing_groups(df)
    assert groups == [{"columns": ["a", "b"], "n_rows": 2}]


def test_severity_rate_table_counts():
    frame = pd.DataFrame({"f": ["x"] * 4 + ["y"] * 4,
                          "Accident_severity": ["Slight Injury", "Slight Injury", "Serious Injury", "Fatal Injury",
                                                "Slight Injury", "Slight Injury", "Slight Injury", "Slight Injury"]})
    t = eda.severity_rate_table(frame, "Accident_severity", ORDER, ["f"]).set_index("category")
    assert t.loc["x", "n"] == 4 and t.loc["x", "n_serious"] == 1 and t.loc["x", "n_fatal"] == 1
    assert t.loc["x", "pct_serious_or_fatal"] == 50.0 and t.loc["x", "pct_fatal"] == 25.0
    assert t.loc["y", "pct_serious_or_fatal"] == 0.0
    assert not t["n_at_least_min"].any()  # both groups are smaller than the minimum size for drawing


def test_missingness_vs_target_flags_the_column_that_differs_by_class():
    n = 200
    target = ["Slight Injury"] * 100 + ["Fatal Injury"] * 100
    col = [None] * 50 + ["v"] * 50 + ["v"] * 100
    df = pd.DataFrame({"Accident_severity": target, "x": col})
    out = eda.missingness_vs_target(df, "Accident_severity", ORDER)
    assert out.loc[0, "pct_missing_in_Slight Injury"] == 50.0
    assert out.loc[0, "pct_missing_in_Fatal Injury"] == 0.0


def test_add_hour_reads_the_time_column():
    df = pd.DataFrame({"Time": ["00:05:00", "17:30:10", "23:59:59"]})
    assert eda.add_hour(df, "Time").tolist() == [0, 17, 23]


# ------------------------------------------------------------- contract
def test_load_data_rejects_a_file_that_breaks_the_stage_1_contract(tmp_path):
    bad = tmp_path / "bad.csv"
    pd.DataFrame({"Time": ["10:00:00"], "Accident_severity": ["Slight Injury"]}).to_csv(bad, index=False)
    with pytest.raises(ValueError, match="contract"):
        eda.load_data(CFG, bad)


# ------------------------------------------------------------- whole stage
def test_run_eda_writes_every_figure_table_and_findings(tmp_path):
    df = synthetic_clean()
    assert utils.check_clean_contract(df, CFG) == []
    result = eda.run_eda(df, CFG, tmp_path / "fig", tmp_path / "tab", tmp_path / "eda_findings.md")
    figures = sorted(p.name for p in (tmp_path / "fig").glob("*.png"))
    assert len(figures) == 12 and figures[0].startswith("eda_01") and figures[-1].startswith("eda_12")
    assert all(p.stat().st_size > 5_000 for p in (tmp_path / "fig").glob("*.png"))
    for name in ("eda_class_balance.csv", "eda_missingness_summary.csv", "eda_severity_rates_by_category.csv",
                 "eda_association_with_target.csv", "eda_cramers_v_matrix.csv"):
        assert (tmp_path / "tab" / name).is_file(), name
    text = (tmp_path / "eda_findings.md").read_text(encoding="utf-8")
    counts = df["Accident_severity"].value_counts()
    assert str(int(counts["Slight Injury"])) in text and str(int(counts["Fatal Injury"])) in text
    assert "## 6. Association with the target" in text
    assert len(result["figures"]) == 12


# ----------------------------------------------------------------- real data
@pytest.mark.skipif(not CLEAN_PATH.exists(), reason="stage 1 has not produced the cleaned file yet")
def test_real_cleaned_file_passes_the_contract_and_the_numbers_add_up():
    df = eda.load_data(CFG)
    balance = eda.class_balance(df, G["target"], ORDER)
    assert int(balance["n"].sum()) == len(df)
    frame = eda.category_frame(df, CFG)
    assoc = eda.association_with_target(frame, G["target"], [c for c in frame.columns if c != G["target"]], G["casualty"])
    assert assoc["cramers_v"].between(0, 1).all()
    # 32 columns - Time - target + derived Hour_of_day = 31 features
    assert len(assoc) == len(CFG["schema"]["columns"]) - 1
