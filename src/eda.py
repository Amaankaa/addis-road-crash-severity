"""Stage 2 - Exploratory data analysis and visualization.

Owner : Bethlehem Derbie (ugr/30293/15)     Day 1, Fri 2027-01-01

What this stage does
    Reads the cleaned dataset from stage 1 and describes it: class balance of
    Accident_severity, distributions, missingness patterns, severity rates by
    category, and associations (Cramer's V) between the categorical variables.
    Every figure has a table with the numbers behind it, and the findings file
    is generated from those same numbers, so text, tables and charts agree.

Inputs   data/interim/rta_clean.csv        (stage 1; checked against the shared contract)
         configs/config.yaml
Outputs  reports/figures/eda_01 ... eda_12 *.png
         reports/tables/eda_*.csv
         reports/eda_findings.md

Run      .venv\\Scripts\\python.exe -m src.eda

Notes
    * Missing values are treated as their own category "Missing" for the association
      and severity-rate tables, so no row is dropped.
    * Cramer's V is bias-corrected (Bergsma 2013) because many tables are sparse.
    * Hour_of_day is derived from Time inside this stage for analysis only; it is not
      written back to the dataset (feature engineering belongs to stage 3).
"""
from __future__ import annotations

import argparse
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")  # draw to files only, no window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from scipy.stats import chi2_contingency

from src.utils import check_clean_contract, feature_groups, load_clean_data, load_config, resolve_path

# ---- chart style: validated blue ordinal ramp for severity, categorical slots 1-2 for groups ----
INK, INK_SECONDARY, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE, ORANGE = "#257de0", "#f47230"
SEVERITY_COLORS = {"Slight Injury": "#84b9f3", "Serious Injury": "#257de0", "Fatal Injury": "#0f4a96"}
SEQUENTIAL = LinearSegmentedColormap.from_list("seq_blue", ["#cce3fd", "#84b9f3", "#257de0", "#1757ac", "#0e3d7e"])
DIVERGING = LinearSegmentedColormap.from_list("div_blue_red", ["#1757ac", "#efefef", "#ec4647"])

MIN_CATEGORY_N = 30  # categories with fewer crashes are listed in tables but not drawn as bars
HOUR = "Hour_of_day"
DAY_ORDER = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]


def set_style() -> None:
    plt.rcParams.update({
        "figure.facecolor": "white", "axes.facecolor": "white", "savefig.facecolor": "white",
        "axes.edgecolor": AXIS, "axes.labelcolor": INK_SECONDARY, "axes.titlecolor": INK,
        "xtick.color": INK_SECONDARY, "ytick.color": INK_SECONDARY, "text.color": INK,
        "axes.spines.top": False, "axes.spines.right": False, "axes.grid": False,
        "axes.titlesize": 12, "axes.titleweight": "bold", "axes.titlelocation": "left",
        "axes.labelsize": 9.5, "xtick.labelsize": 9, "ytick.labelsize": 9, "legend.frameon": False,
        "font.size": 10,
    })


def _grid(ax, axis: str) -> None:
    ax.grid(axis=axis, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=150, bbox_inches="tight")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Data preparation
# ---------------------------------------------------------------------------
def load_data(cfg: dict, path: Path | None = None) -> pd.DataFrame:
    """Load the cleaned dataset and stop early if it does not match the stage-1 contract."""
    df = load_clean_data(cfg, path)
    problems = check_clean_contract(df, cfg)
    if problems:
        raise ValueError("Cleaned data does not match the stage-1 contract: " + "; ".join(problems))
    return df


def add_hour(df: pd.DataFrame, time_col: str) -> pd.Series:
    return pd.to_datetime(df[time_col], format="%H:%M:%S").dt.hour.rename(HOUR)


def category_frame(df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """Everything as text, missing values as the category 'Missing', Time replaced by Hour_of_day."""
    g = feature_groups(cfg)
    out = df.drop(columns=[g["time"]]).copy()
    out[HOUR] = add_hour(df, g["time"])
    for col in out.columns:
        out[col] = out[col].astype("str") if col in g["numeric"] + [HOUR] else out[col].fillna("Missing")
    return out


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def class_balance(df: pd.DataFrame, target: str, order: list[str]) -> pd.DataFrame:
    counts = df[target].value_counts().reindex(order, fill_value=0)
    out = pd.DataFrame({"class": order, "n": counts.values.astype(int)})
    out["pct"] = (100 * out["n"] / out["n"].sum()).round(2)
    out["ratio_to_smallest_class"] = (out["n"] / out["n"].min()).round(1)
    return out


def missingness_summary(df: pd.DataFrame) -> pd.DataFrame:
    out = pd.DataFrame({"column": df.columns, "n_missing": df.isna().sum().values.astype(int)})
    out["pct_missing"] = (100 * out["n_missing"] / len(df)).round(2)
    return out.sort_values(["n_missing", "column"], ascending=[False, True]).reset_index(drop=True)


def missingness_cooccurrence(df: pd.DataFrame) -> pd.DataFrame:
    """Correlation between the 'is missing' indicators of the columns that have any missing value."""
    cols = [c for c in df.columns if df[c].isna().any()]
    return df[cols].isna().astype(int).corr().round(3)


def identical_missing_groups(df: pd.DataFrame) -> list[dict]:
    """Groups of columns (2 or more) whose missing values sit in exactly the same rows."""
    groups: dict[bytes, list[str]] = {}
    for col in df.columns:
        if df[col].isna().any():
            groups.setdefault(df[col].isna().to_numpy().tobytes(), []).append(col)
    found = [{"columns": cols, "n_rows": int(df[cols[0]].isna().sum())} for cols in groups.values() if len(cols) > 1]
    return sorted(found, key=lambda g: -len(g["columns"]))


def missingness_vs_target(df: pd.DataFrame, target: str, order: list[str], min_pct: float = 1.0) -> pd.DataFrame:
    """Percentage of missing cells inside each severity class, for columns missing in at least min_pct % of rows."""
    rows = []
    for col in df.columns:
        if col == target or 100 * df[col].isna().mean() < min_pct:
            continue
        row = {"column": col, "overall_pct_missing": round(100 * df[col].isna().mean(), 2)}
        for label in order:
            row[f"pct_missing_in_{label}"] = round(100 * df.loc[df[target] == label, col].isna().mean(), 2)
        rows.append(row)
    out = pd.DataFrame(rows)
    pct_cols = [f"pct_missing_in_{label}" for label in order]
    out["max_minus_min_pct_points"] = (out[pct_cols].max(axis=1) - out[pct_cols].min(axis=1)).round(2)
    return out.sort_values("max_minus_min_pct_points", ascending=False).reset_index(drop=True)


def numeric_summary(df: pd.DataFrame, numeric_cols: list[str]) -> pd.DataFrame:
    out = df[numeric_cols].describe().T
    out["n_unique"] = [df[c].nunique() for c in numeric_cols]
    return out.round(3).reset_index().rename(columns={"index": "column"})


def severity_rate_table(frame: pd.DataFrame, target: str, order: list[str], features: list[str]) -> pd.DataFrame:
    """For every category of every feature: crash counts per severity class and the serious-or-fatal rate.

    'Serious or fatal' means every class except the first (least severe) one in `order`.
    """
    short = {label: label.split()[0].lower() for label in order}
    rows = []
    for feature in features:
        ct = pd.crosstab(frame[feature], frame[target]).reindex(columns=order, fill_value=0)
        for category, counts in ct.iterrows():
            n = int(counts.sum())
            severe = int(counts[order[1:]].sum())
            row = {"feature": feature, "category": str(category), "n": n}
            row.update({f"n_{short[label]}": int(counts[label]) for label in order})
            row["pct_serious_or_fatal"] = round(100 * severe / n, 2)
            row["pct_fatal"] = round(100 * counts[order[-1]] / n, 2)
            row["n_at_least_min"] = n >= MIN_CATEGORY_N
            rows.append(row)
    return pd.DataFrame(rows)


def association_stats(x: pd.Series, y: pd.Series) -> dict:
    """Chi-square test and bias-corrected Cramer's V between two categorical variables."""
    table = pd.crosstab(x, y)
    r, k = table.shape
    if r < 2 or k < 2:
        return {"cramers_v": 0.0, "cramers_v_uncorrected": 0.0, "chi2": 0.0, "dof": 0, "p_value": 1.0,
                "pct_cells_expected_below_5": 0.0}
    chi2, p, dof, expected = chi2_contingency(table.values, correction=False)
    n = table.values.sum()
    phi2 = chi2 / n
    raw_v = float(np.sqrt(phi2 / min(r - 1, k - 1)))
    phi2_corr = max(0.0, phi2 - (k - 1) * (r - 1) / (n - 1))
    r_corr = r - (r - 1) ** 2 / (n - 1)
    k_corr = k - (k - 1) ** 2 / (n - 1)
    denom = min(k_corr - 1, r_corr - 1)
    v = float(np.sqrt(phi2_corr / denom)) if denom > 0 else 0.0
    return {"cramers_v": round(v, 4), "cramers_v_uncorrected": round(raw_v, 4), "chi2": round(float(chi2), 2),
            "dof": int(dof), "p_value": float(p), "pct_cells_expected_below_5": round(100 * float((expected < 5).mean()), 1)}


def cramers_v(x: pd.Series, y: pd.Series) -> float:
    return association_stats(x, y)["cramers_v"]


def association_with_target(frame: pd.DataFrame, target: str, features: list[str], casualty: list[str]) -> pd.DataFrame:
    rows = []
    for feature in features:
        stats = association_stats(frame[feature], frame[target])
        rows.append({"feature": feature,
                     "group": "casualty-related" if feature in casualty else "other",
                     "n_categories": int(frame[feature].nunique()), **stats})
    return pd.DataFrame(rows).sort_values("cramers_v", ascending=False).reset_index(drop=True)


def cramers_v_matrix(frame: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    matrix = pd.DataFrame(np.eye(len(columns)), index=columns, columns=columns)
    for i, a in enumerate(columns):
        for b in columns[i + 1:]:
            matrix.loc[a, b] = matrix.loc[b, a] = cramers_v(frame[a], frame[b])
    return matrix.round(3)


# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------
def _rate_rows(table: pd.DataFrame) -> pd.DataFrame:
    """Categories that are large enough to draw, sorted so the highest rate ends up on top."""
    return table[table["n"] >= MIN_CATEGORY_N].sort_values("pct_serious_or_fatal")


def _rate_barh(ax, table: pd.DataFrame, overall_rate: float, title: str | None, rows_max: int, wrap: int = 34) -> None:
    t = _rate_rows(table)
    y = np.arange(len(t))
    ax.barh(y, t["pct_serious_or_fatal"], color=BLUE, height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels([textwrap.fill(c, wrap) for c in t["category"]], fontsize=8)
    top = max(t["pct_serious_or_fatal"].max(), overall_rate)
    for yi, rate, n in zip(y, t["pct_serious_or_fatal"], t["n"]):  # labels in one column, clear of the dashed line
        ax.text(top * 1.03, yi, f"{rate:.1f}%  (n={n:,})", va="center", fontsize=7.5, color=INK_SECONDARY)
    ax.axvline(overall_rate, color=INK_SECONDARY, linestyle="--", linewidth=1)
    ax.set_xlim(0, top * 1.5)
    ax.set_ylim(len(t) - rows_max - 0.6, len(t) - 0.4)  # same bar thickness in every panel
    ax.set_xlabel("% of crashes that were serious or fatal (dashed line = all crashes)")
    omitted = int((table["n"] < MIN_CATEGORY_N).sum())
    if omitted:
        ax.annotate(f"{omitted} categor{'y' if omitted == 1 else 'ies'} with fewer than {MIN_CATEGORY_N} crashes "
                    "not drawn (see table)", xy=(1, 0), xycoords="axes fraction", xytext=(0, -40),
                    textcoords="offset points", ha="right", va="top", fontsize=7.5, color=INK_SECONDARY)
    if title:
        ax.set_title(title)
    _grid(ax, "x")


def plot_class_balance(balance: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(7.5, 3.0))
    y = np.arange(len(balance))[::-1]
    ax.barh(y, balance["n"], color=[SEVERITY_COLORS[c] for c in balance["class"]], height=0.55)
    ax.set_yticks(y)
    ax.set_yticklabels(balance["class"])
    for yi, n, pct in zip(y, balance["n"], balance["pct"]):
        ax.text(n + balance["n"].max() * 0.015, yi, f"{n:,}  ({pct:.1f}%)", va="center", fontsize=10)
    ax.set_xlim(0, balance["n"].max() * 1.3)
    ax.set_xlabel("Number of crashes")
    ax.set_title(f"Class balance of Accident_severity (n = {int(balance['n'].sum()):,})")
    _grid(ax, "x")
    return _save(fig, path)


def plot_missingness(summary: pd.DataFrame, path: Path) -> Path:
    t = summary[summary["n_missing"] > 0].sort_values("pct_missing")
    fig, ax = plt.subplots(figsize=(8, 0.34 * len(t) + 1.4))
    y = np.arange(len(t))
    ax.barh(y, t["pct_missing"], color=BLUE, height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(t["column"], fontsize=8.5)
    for yi, pct, n in zip(y, t["pct_missing"], t["n_missing"]):
        ax.text(pct + 0.8, yi, f"{pct:.1f}%  ({n:,})", va="center", fontsize=8, color=INK_SECONDARY)
    ax.set_xlim(0, t["pct_missing"].max() * 1.25)
    ax.set_xlabel("% of rows with a missing value")
    ax.set_title(f"Missing values by column ({len(t)} of {len(summary)} columns have some)")
    _grid(ax, "x")
    return _save(fig, path)


def _heatmap(ax, matrix: pd.DataFrame, cmap, vmin: float, vmax: float, label_size: float):
    im = ax.imshow(matrix.values, cmap=cmap, vmin=vmin, vmax=vmax, aspect="auto")
    ax.set_xticks(range(matrix.shape[1]))
    ax.set_xticklabels(matrix.columns, rotation=90, fontsize=label_size)
    ax.set_yticks(range(matrix.shape[0]))
    ax.set_yticklabels(matrix.index, fontsize=label_size)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    return im


def plot_missing_cooccurrence(corr: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(8.5, 7.2))
    im = _heatmap(ax, corr, DIVERGING, -1, 1, 8)
    for i in range(corr.shape[0]):
        for j in range(corr.shape[1]):
            v = corr.values[i, j]
            if i != j and abs(v) >= 0.3:
                ax.text(j, i, f"{v:.2f}", ha="center", va="center", fontsize=6.5,
                        color="white" if abs(v) > 0.7 else INK)
    fig.colorbar(im, ax=ax, shrink=0.8, label="correlation of 'is missing' indicators")
    ax.set_title("Which columns are missing together? (values shown when |r| >= 0.3)")
    return _save(fig, path)


def _count_and_rate_axes(ax_counts, ax_rate, counts: pd.DataFrame, rate: pd.Series, n: pd.Series,
                         overall: float, xlabel: str, order: list[str], tick_labels: list[str] | None = None) -> None:
    x = np.arange(len(counts))
    bottom = np.zeros(len(counts))
    for label in order:
        ax_counts.bar(x, counts[label], bottom=bottom, color=SEVERITY_COLORS[label], label=label,
                      width=0.75, edgecolor="white", linewidth=0.6)
        bottom += counts[label].values
    ax_counts.set_ylabel("Crashes")
    ax_counts.set_ylim(0, bottom.max() * 1.22)  # headroom so the legend never covers a bar
    ax_counts.legend(ncol=3, fontsize=8, loc="upper left")
    _grid(ax_counts, "y")
    reliable = (n >= MIN_CATEGORY_N).values
    ax_rate.plot(x, rate.where(n >= MIN_CATEGORY_N).values, color=BLUE, linewidth=1.6, zorder=2)  # no line through tiny groups
    ax_rate.scatter(x[reliable], rate.values[reliable], s=28, color=BLUE, zorder=3)
    ax_rate.scatter(x[~reliable], rate.values[~reliable], s=28, facecolors="white", edgecolors=BLUE, zorder=3)
    ax_rate.axhline(overall, color=INK_SECONDARY, linestyle="--", linewidth=1)
    ax_rate.set_ylabel("% serious or fatal")
    ax_rate.set_xlabel(xlabel)
    ax_rate.set_ylim(0, max(rate.max(), overall) * 1.25)
    if not reliable.all():
        ax_rate.text(0.99, 0.97, "open marker = fewer than 30 crashes", transform=ax_rate.transAxes,
                     ha="right", va="top", fontsize=8, color=INK_SECONDARY)
    _grid(ax_rate, "y")
    for ax in (ax_counts, ax_rate):
        ax.set_xticks(x)
        ax.set_xticklabels(tick_labels or [str(i) for i in counts.index], fontsize=8)


def _counts_by(frame: pd.DataFrame, by: pd.Series, target: str, order: list[str], index) -> tuple:
    ct = pd.crosstab(by, frame[target]).reindex(index=index, columns=order, fill_value=0)
    n = ct.sum(axis=1)
    rate = 100 * ct[order[1:]].sum(axis=1) / n.where(n > 0)
    return ct, rate, n


def plot_hour_of_day(frame: pd.DataFrame, target: str, order: list[str], overall: float, path: Path) -> Path:
    ct, rate, n = _counts_by(frame, frame[HOUR].astype(int), target, order, range(24))
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(9.5, 6.4), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
    _count_and_rate_axes(a1, a2, ct, rate.fillna(0), n, overall, "Hour of day (from Time)", order)
    a1.set_title("Crashes and serious-or-fatal rate by hour of day")
    return _save(fig, path)


def plot_day_of_week(frame: pd.DataFrame, target: str, order: list[str], overall: float, path: Path) -> Path:
    ct, rate, n = _counts_by(frame, frame["Day_of_week"], target, order, DAY_ORDER)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(8, 6), sharex=True, gridspec_kw={"height_ratios": [1.3, 1]})
    _count_and_rate_axes(a1, a2, ct, rate.fillna(0), n, overall, "Day of week", order, tick_labels=[d[:3] for d in DAY_ORDER])
    a1.set_title("Crashes and serious-or-fatal rate by day of week")
    return _save(fig, path)


def plot_numeric_features(frame: pd.DataFrame, target: str, order: list[str], overall: float,
                          numeric_cols: list[str], path: Path) -> Path:
    fig, axes = plt.subplots(2, len(numeric_cols), figsize=(5.2 * len(numeric_cols), 6.2))
    for j, col in enumerate(numeric_cols):
        values = sorted(frame[col].astype(int).unique())
        ct, rate, n = _counts_by(frame, frame[col].astype(int), target, order, values)
        _count_and_rate_axes(axes[0, j], axes[1, j], ct, rate.fillna(0), n, overall,
                             f"{col}\n(number under each value = crashes)", order,
                             tick_labels=[f"{v}\n{k:,}" for v, k in zip(values, n)])
        axes[0, j].set_title(col)
    fig.suptitle("Count features: crashes and serious-or-fatal rate",
                 x=0.01, ha="left", fontsize=12, fontweight="bold")
    fig.tight_layout()
    return _save(fig, path)


def plot_rate_panels(rates: pd.DataFrame, features: list[str], overall: float, path: Path,
                     ncols: int, title: str, panel_width: float, uniform_rows: bool = True) -> Path:
    """Grid of horizontal bar panels. With uniform_rows, panels in the same grid row share one bar thickness
    (so put features with a similar number of categories in the same row); each grid row gets its own height."""
    nrows = int(np.ceil(len(features) / ncols))
    n_drawn = {f: len(_rate_rows(rates[rates["feature"] == f])) for f in features}
    row_max = [max(n_drawn[f] for f in features[i * ncols:(i + 1) * ncols]) for i in range(nrows)]
    heights = [0.32 * m + 1.9 for m in row_max]
    fig, axes = plt.subplots(nrows, ncols, figsize=(panel_width * ncols, sum(heights)), squeeze=False,
                             gridspec_kw={"height_ratios": heights})
    for idx, (ax, feature) in enumerate(zip(axes.flat, features)):
        rows_max = row_max[idx // ncols] if uniform_rows else n_drawn[feature]
        _rate_barh(ax, rates[rates["feature"] == feature], overall, feature if len(features) > 1 else None, rows_max)
    for ax in list(axes.flat)[len(features):]:
        ax.axis("off")
    fig.suptitle(title, x=0.01, ha="left", fontsize=12.5, fontweight="bold", y=1.0)
    fig.tight_layout()
    return _save(fig, path)


def plot_association_with_target(assoc: pd.DataFrame, path: Path) -> Path:
    t = assoc.sort_values("cramers_v")
    fig, ax = plt.subplots(figsize=(8.5, 0.3 * len(t) + 1.6))
    colors = [ORANGE if g == "casualty-related" else BLUE for g in t["group"]]
    y = np.arange(len(t))
    ax.barh(y, t["cramers_v"], color=colors, height=0.6)
    ax.set_yticks(y)
    ax.set_yticklabels(t["feature"], fontsize=8.5)
    for yi, v in zip(y, t["cramers_v"]):
        ax.text(v + 0.002, yi, f"{v:.3f}", va="center", fontsize=8, color=INK_SECONDARY)
    ax.set_xlim(0, t["cramers_v"].max() * 1.15)
    ax.set_xlabel("Bias-corrected Cramer's V with Accident_severity (1 = perfect association)\n"
                  "0.000 means no more association than chance would produce (the correction clips at zero)")
    ax.set_title("Strength of association with the target")
    handles = [plt.Rectangle((0, 0), 1, 1, color=BLUE), plt.Rectangle((0, 0), 1, 1, color=ORANGE)]
    ax.legend(handles, ["Other features", "Casualty-related (known only after a crash)"], loc="lower right", fontsize=8.5)
    _grid(ax, "x")
    return _save(fig, path)


def plot_cramers_matrix(matrix: pd.DataFrame, path: Path) -> Path:
    fig, ax = plt.subplots(figsize=(12, 10.5))
    im = _heatmap(ax, matrix, SEQUENTIAL, 0, 1, 7.5)
    fig.colorbar(im, ax=ax, shrink=0.75, label="bias-corrected Cramer's V")
    ax.set_title("Association between categorical variables (ordered by association with the target)")
    return _save(fig, path)


def plot_casualty_severity_crosstab(ct: pd.DataFrame, path: Path) -> Path:
    pct = 100 * ct.div(ct.sum(axis=1), axis=0)
    fig, ax = plt.subplots(figsize=(7.2, 4.2))
    im = ax.imshow(pct.values, cmap=SEQUENTIAL, vmin=0, vmax=100, aspect="auto")
    ax.set_xticks(range(pct.shape[1]))
    ax.set_xticklabels(pct.columns)
    ax.set_yticks(range(pct.shape[0]))
    ax.set_yticklabels([f"{i} (n={int(ct.loc[i].sum()):,})" for i in pct.index])
    for i in range(pct.shape[0]):
        for j in range(pct.shape[1]):
            ax.text(j, i, f"{pct.values[i, j]:.1f}%\n({int(ct.values[i, j]):,})", ha="center", va="center",
                    fontsize=9, color="white" if pct.values[i, j] > 55 else INK)
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    ax.set_xlabel("Accident_severity")
    ax.set_ylabel("Casualty_severity code")
    ax.set_title("Casualty_severity code vs Accident_severity (row percentages)")
    fig.colorbar(im, ax=ax, label="% of the row")
    return _save(fig, path)


# ---------------------------------------------------------------------------
# Findings text (every number comes from the tables computed above)
# ---------------------------------------------------------------------------
def build_findings(ctx: dict) -> str:
    bal, miss, rates, assoc = ctx["balance"], ctx["missing"], ctx["rates"], ctx["assoc"]
    mvt, num, order, target = ctx["missing_vs_target"], ctx["numeric_summary"], ctx["order"], ctx["target"]
    n_rows, overall = ctx["n_rows"], ctx["overall_rate"]
    lines = ["# EDA findings (stage 2)", "",
             "Generated by `src/eda.py` from `data/interim/rta_clean.csv`. Every number comes from the tables in "
             "`reports/tables/eda_*.csv`; the charts are in `reports/figures/eda_*.png`. "
             "These are descriptive findings, not causal claims.", ""]

    lines += ["## 1. Class balance", ""]
    lines.append(bal.to_markdown(index=False))
    majority = bal.iloc[bal["n"].idxmax()]
    lines += ["",
              f"- A model that always predicts `{majority['class']}` would be right {majority['pct']:.1f}% of the time, "
              "so accuracy alone is not a useful metric here; per-class recall and macro-F1 are needed.",
              f"- The largest class is {bal['n'].max() / bal['n'].min():.1f} times the size of the smallest "
              f"(`{bal.iloc[bal['n'].idxmin()]['class']}`, {int(bal['n'].min())} crashes). With the proposed split in "
              f"`configs/config.yaml` ({ctx['split']['val_size']:.0%} validation, {ctx['split']['test_size']:.0%} test) a stratified split "
              f"would put about {round(bal['n'].min() * ctx['split']['val_size'])} of them in the validation set and "
              f"{round(bal['n'].min() * ctx['split']['test_size'])} in the test set, so per-class metrics on the rare class will be noisy.", ""]

    lines += ["## 2. Missing values", ""]
    with_missing = miss[miss["n_missing"] > 0]
    lines.append(f"- {len(with_missing)} of {len(miss)} columns contain missing values "
                 f"({int(miss['n_missing'].sum()):,} missing cells in total; {ctx['rows_with_missing']:,} of {n_rows:,} rows "
                 f"({100 * ctx['rows_with_missing'] / n_rows:.1f}%) have at least one).")
    top = with_missing.head(6)
    lines.append("- Highest missingness: " + "; ".join(f"`{r.column}` {r.pct_missing:.1f}%" for r in top.itertuples()) + ".")
    for grp in ctx["identical_missing_groups"]:
        lines.append(f"- The {len(grp['columns'])} columns {', '.join('`' + c + '`' for c in grp['columns'])} are missing in exactly the "
                     f"same {grp['n_rows']:,} rows, so they behave like one block of missing information, not independent gaps.")
    biggest = mvt.head(3)
    lines.append("- Largest differences in missingness between severity classes (percentage points, max - min): "
                 + "; ".join(f"`{r.column}` {r.max_minus_min_pct_points:.1f}" for r in biggest.itertuples()) + ".")
    lines.append("")
    lines.append(mvt.head(8).to_markdown(index=False))
    lines.append("")

    lines += ["## 3. Count features", ""]
    lines.append(num[["column", "count", "mean", "std", "min", "50%", "max", "n_unique"]].to_markdown(index=False))
    for col in ctx["numeric_cols"]:
        t = rates[(rates["feature"] == col) & rates["n_at_least_min"]].copy()
        t["v"] = t["category"].astype(int)
        t = t.sort_values("v")
        lines.append("")
        lines.append(f"- Serious-or-fatal rate by `{col}` (values with n >= {MIN_CATEGORY_N}): "
                     + ", ".join(f"{r.category}: {r.pct_serious_or_fatal:.1f}% (n={r.n:,})" for r in t.itertuples()) + ".")
    lines.append("")

    lines += ["## 4. Time", ""]
    hour = ctx["hour_table"]
    day = ctx["day_table"]
    busiest = hour.loc[hour["n"].idxmax()]
    reliable_h = hour[hour["n"] >= MIN_CATEGORY_N]
    lines.append(f"- Busiest hour: {int(busiest['hour']):02d}:00-{int(busiest['hour']):02d}:59 with {int(busiest['n']):,} crashes.")
    if reliable_h.empty:
        lines.append(f"- No hour has at least {MIN_CATEGORY_N} crashes, so hourly rates are not compared.")
    else:
        hi = reliable_h.loc[reliable_h["pct_serious_or_fatal"].idxmax()]
        lo = reliable_h.loc[reliable_h["pct_serious_or_fatal"].idxmin()]
        lines.append(f"- Highest serious-or-fatal rate among hours with n >= {MIN_CATEGORY_N}: hour {int(hi['hour']):02d} "
                     f"({hi['pct_serious_or_fatal']:.1f}%, n={int(hi['n']):,}); lowest: hour {int(lo['hour']):02d} "
                     f"({lo['pct_serious_or_fatal']:.1f}%, n={int(lo['n']):,}); all crashes: {overall:.1f}%.")
    d_hi, d_lo = day.loc[day["pct_serious_or_fatal"].idxmax()], day.loc[day["pct_serious_or_fatal"].idxmin()]
    lines.append(f"- By day of week the serious-or-fatal rate ranges from {d_lo['pct_serious_or_fatal']:.1f}% ({d_lo['category']}) "
                 f"to {d_hi['pct_serious_or_fatal']:.1f}% ({d_hi['category']}); the most crashes were on "
                 f"{day.loc[day['n'].idxmax()]['category']} ({int(day['n'].max()):,}).")
    lines.append("")

    lines += ["## 5. Categories with the highest serious-or-fatal rate", ""]
    cand = rates[(rates["n"] >= 100) & (~rates["feature"].isin(ctx["numeric_cols"]))
                 & (rates["category"] != "Missing")].sort_values("pct_serious_or_fatal", ascending=False)
    lines.append(f"Among categories with at least 100 crashes (all crashes: {overall:.1f}% serious or fatal):")
    lines.append("")
    lines.append(cand.head(10)[["feature", "category", "n", "pct_serious_or_fatal", "pct_fatal"]].to_markdown(index=False))
    lines.append("")
    lines.append("Lowest rates:")
    lines.append("")
    lines.append(cand.tail(5).iloc[::-1][["feature", "category", "n", "pct_serious_or_fatal", "pct_fatal"]].to_markdown(index=False))
    lines += ["", "Rates for small categories are noisy; see `eda_severity_rates_by_category.csv` for every category with its n.", ""]

    lines += ["## 6. Association with the target (Cramer's V)", ""]
    lines.append(assoc[["feature", "group", "n_categories", "cramers_v", "p_value", "pct_cells_expected_below_5"]]
                 .head(12).to_markdown(index=False, floatfmt=".4g"))
    lines += ["",
              f"- The strongest association is `{assoc.iloc[0]['feature']}` (V = {assoc.iloc[0]['cramers_v']:.3f}); "
              f"the weakest is `{assoc.iloc[-1]['feature']}` (V = {assoc.iloc[-1]['cramers_v']:.3f}).",
              f"- Only {int((assoc['cramers_v'] >= 0.1).sum())} of {len(assoc)} features have V >= 0.1, so no single feature separates the classes strongly.",
              f"- Chi-square p-values are very small for many features because n = {n_rows:,}; use V (effect size) to compare features. "
              f"For {int((assoc['pct_cells_expected_below_5'] > 20).sum())} of {len(assoc)} features more than 20% of table cells have an expected count below 5, "
              "so their chi-square test is only approximate.", ""]

    lines += ["## 7. Casualty_severity versus Accident_severity", ""]
    lines.append(ctx["casualty_crosstab_pct"].to_markdown(floatfmt=".1f"))
    lines += ["", "Row percentages. The codes 1, 2 and 3 do not line up one-to-one with the three accident classes, "
              "and their meaning is not documented in the dataset.", ""]

    lines += ["## 8. Points for the next stage (feature engineering)", "",
              "- The casualty-related columns (" + ", ".join(f"`{c}`" for c in ctx["casualty_cols"]) + ") describe injured people and are "
              "only known after a crash; the leakage decision belongs to stage 3.",
              "- `Time` has " + f"{ctx['n_time_unique']:,} distinct values; an hour-of-day feature is the obvious derived feature.",
              "- High-cardinality columns: " + ", ".join(f"`{r.feature}` ({r.n_categories})" for r in ctx["high_card"].itertuples()) + ".",
              "- Missing values are frequent, so imputation or a 'Missing' category must be fitted on the training split only.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def run_eda(df: pd.DataFrame, cfg: dict, fig_dir: Path, table_dir: Path, findings_path: Path) -> dict:
    """Compute every table, draw every figure and write the findings. Returns what was produced."""
    set_style()
    g = feature_groups(cfg)
    target, order = g["target"], cfg["schema"]["target_order"]
    frame = category_frame(df, cfg)
    features = [c for c in frame.columns if c != target]
    overall = float(100 * (df[target] != order[0]).mean())
    table_dir.mkdir(parents=True, exist_ok=True)

    def save_table(name: str, table: pd.DataFrame, index: bool = False) -> None:
        table.to_csv(table_dir / name, index=index)

    balance = class_balance(df, target, order)
    miss = missingness_summary(df)
    cooc = missingness_cooccurrence(df)
    mvt = missingness_vs_target(df, target, order)
    num = numeric_summary(df, g["numeric"])
    rates = severity_rate_table(frame, target, order, features)
    assoc = association_with_target(frame, target, features, g["casualty"])
    ranked = [target] + assoc["feature"].tolist()
    matrix = cramers_v_matrix(frame, ranked)
    hour_table = rates[rates["feature"] == HOUR].assign(hour=lambda t: t["category"].astype(int)).sort_values("hour")
    day_table = rates[rates["feature"] == "Day_of_week"].set_index("category").loc[DAY_ORDER].reset_index()
    cas = (pd.crosstab(frame["Casualty_severity"], frame[target]).reindex(columns=order, fill_value=0)
           if "Casualty_severity" in frame else pd.DataFrame())
    cas_pct = (100 * cas.div(cas.sum(axis=1), axis=0)).round(1)

    save_table("eda_class_balance.csv", balance)
    save_table("eda_missingness_summary.csv", miss)
    save_table("eda_missingness_cooccurrence.csv", cooc, index=True)
    save_table("eda_missingness_vs_severity.csv", mvt)
    save_table("eda_numeric_summary.csv", num)
    save_table("eda_severity_rates_by_category.csv", rates)
    save_table("eda_association_with_target.csv", assoc)
    save_table("eda_cramers_v_matrix.csv", matrix, index=True)
    save_table("eda_hour_of_day.csv", hour_table.drop(columns=["feature"]))
    save_table("eda_casualty_severity_crosstab.csv", cas, index=True)

    figures = [
        plot_class_balance(balance, fig_dir / "eda_01_class_balance.png"),
        plot_missingness(miss, fig_dir / "eda_02_missingness_by_column.png"),
        plot_missing_cooccurrence(cooc, fig_dir / "eda_03_missingness_cooccurrence.png"),
        plot_numeric_features(frame, target, order, overall, g["numeric"], fig_dir / "eda_04_count_features.png"),
        plot_hour_of_day(frame, target, order, overall, fig_dir / "eda_05_hour_of_day.png"),
        plot_day_of_week(frame, target, order, overall, fig_dir / "eda_06_day_of_week.png"),
        plot_rate_panels(rates, ["Cause_of_accident"], overall, fig_dir / "eda_07_severity_rate_by_cause.png", 1,
                         "Serious-or-fatal rate by cause of accident", 9.5),
        plot_rate_panels(rates, ["Type_of_collision", "Type_of_vehicle"], overall,
                         fig_dir / "eda_08_severity_rate_collision_vehicle.png", 2,
                         "Serious-or-fatal rate by collision type and vehicle type", 8.2, uniform_rows=False),
        plot_rate_panels(rates, ["Area_accident_occured", "Weather_conditions", "Driving_experience",
                                 "Age_band_of_driver", "Light_conditions", "Road_surface_conditions"], overall,
                         fig_dir / "eda_09_severity_rate_driver_road_conditions.png", 3,
                         "Serious-or-fatal rate by area, weather, driver and road conditions", 7.2),
        plot_association_with_target(assoc, fig_dir / "eda_10_association_with_target.png"),
        plot_cramers_matrix(matrix, fig_dir / "eda_11_cramers_v_matrix.png"),
        plot_casualty_severity_crosstab(cas, fig_dir / "eda_12_casualty_severity_vs_target.png"),
    ]

    ctx = {
        "balance": balance, "missing": miss, "missing_vs_target": mvt, "numeric_summary": num, "rates": rates,
        "assoc": assoc, "order": order, "target": target, "n_rows": len(df), "overall_rate": overall,
        "split": cfg["split"],
        "rows_with_missing": int(df.isna().any(axis=1).sum()), "numeric_cols": g["numeric"],
        "identical_missing_groups": identical_missing_groups(df),
        "hour_table": hour_table, "day_table": day_table, "casualty_crosstab_pct": cas_pct,
        "casualty_cols": g["casualty"], "n_time_unique": int(df[g["time"]].nunique()),
        "high_card": assoc[(assoc["n_categories"] >= 10) & (assoc["feature"] != HOUR)]
        .sort_values("n_categories", ascending=False).head(6),
    }
    findings_path.parent.mkdir(parents=True, exist_ok=True)
    findings_path.write_text(build_findings(ctx), encoding="utf-8")
    return {"figures": figures, "tables_dir": table_dir, "findings": findings_path, "context": ctx}


def main(argv: list[str] | None = None) -> None:
    argparse.ArgumentParser(description="Stage 2: exploratory data analysis.").parse_args(argv)
    cfg = load_config()
    df = load_data(cfg)
    result = run_eda(df, cfg, resolve_path(cfg["paths"]["figures_dir"]), resolve_path(cfg["paths"]["tables_dir"]),
                     resolve_path(cfg["paths"]["reports_dir"]) / "eda_findings.md")
    print(f"EDA done on {len(df):,} rows: {len(result['figures'])} figures, findings at {result['findings']}")
    for fig in result["figures"]:
        print("  ", fig.name)


if __name__ == "__main__":
    main()
