"""Shared helpers used by every stage.

This module is part of the scaffold (owner: Amanuel Merara, integrator).
It holds the pieces that make the stages fit together: reading the config,
resolving paths, and loading / checking the cleaned dataset that stage 1
hands to the later stages.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import yaml


def project_root() -> Path:
    """Repository root = the folder that contains src/ and configs/."""
    return Path(__file__).resolve().parents[1]


def load_config(path: str | Path | None = None) -> dict:
    """Read configs/config.yaml (or another YAML file) into a dict."""
    cfg_path = Path(path) if path else project_root() / "configs" / "config.yaml"
    with open(cfg_path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def resolve_path(relative: str | Path, root: str | Path | None = None) -> Path:
    """Turn a repo-relative path from the config into an absolute path."""
    base = Path(root) if root else project_root()
    return base / relative


def feature_groups(cfg: dict) -> dict:
    """Split the schema into target, numeric, time and categorical columns."""
    schema = cfg["schema"]
    target = schema["target"]
    numeric = list(schema["numeric_columns"])
    time_col = schema["time_column"]
    categorical = [c for c in schema["columns"] if c not in numeric + [time_col, target]]
    return {
        "target": target,
        "numeric": numeric,
        "time": time_col,
        "categorical": categorical,
        "casualty": list(schema.get("casualty_columns", [])),
    }


def load_clean_data(cfg: dict | None = None, path: str | Path | None = None) -> pd.DataFrame:
    """Load the cleaned dataset written by stage 1 with the correct column types.

    Empty cells are read as missing values. Every non-numeric column is read as
    text, so coded columns such as Casualty_severity stay '1', '2', '3' and do
    not turn into floats (3.0) when some values are missing.
    """
    cfg = cfg or load_config()
    csv_path = Path(path) if path else resolve_path(cfg["paths"]["clean_csv"])
    groups = feature_groups(cfg)
    dtypes = {c: "int64" for c in groups["numeric"]}
    for col in cfg["schema"]["columns"]:
        dtypes.setdefault(col, "str")
    return pd.read_csv(csv_path, dtype=dtypes, keep_default_na=False, na_values=[""])


def check_clean_contract(df: pd.DataFrame, cfg: dict | None = None) -> list[str]:
    """Check that a dataframe matches what stage 1 promises to hand over.

    Returns a list of problems (an empty list means the contract holds).
    """
    cfg = cfg or load_config()
    schema = cfg["schema"]
    groups = feature_groups(cfg)
    problems: list[str] = []

    if list(df.columns) != list(schema["columns"]):
        missing = [c for c in schema["columns"] if c not in df.columns]
        extra = [c for c in df.columns if c not in schema["columns"]]
        problems.append(f"columns differ from the schema (missing={missing}, unexpected={extra})")
        return problems

    target = groups["target"]
    if df[target].isna().any():
        problems.append(f"target {target} contains missing values")
    bad_labels = sorted(set(df[target].dropna()) - set(schema["target_order"]))
    if bad_labels:
        problems.append(f"target has labels outside target_order: {bad_labels}")

    for col in groups["numeric"]:
        if not pd.api.types.is_integer_dtype(df[col]):
            problems.append(f"{col} should be an integer column but is {df[col].dtype}")
        elif df[col].isna().any():
            problems.append(f"{col} contains missing values")

    tokens = {t.casefold() for t in cfg["cleaning"]["placeholder_tokens"] if t}
    for col in groups["categorical"] + [groups["time"], target]:
        if not pd.api.types.is_string_dtype(df[col]):
            problems.append(f"{col} should be a text column but is {df[col].dtype}")
            continue
        values = df[col].dropna()
        if values.str.casefold().isin(tokens).any():
            problems.append(f"{col} still contains placeholder tokens such as 'Unknown' or 'na'")
        if (values != values.str.strip()).any():
            problems.append(f"{col} has values with leading or trailing whitespace")
    return problems
