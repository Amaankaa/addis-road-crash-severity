"""Scaffold tests: the shared config and helpers must stay consistent.

These tests do not depend on any stage being implemented, so they keep passing
when real stage code replaces the placeholders.
"""
from pathlib import Path

import pandas as pd

from src import utils

ROOT = utils.project_root()


def test_config_loads_and_has_32_unique_columns():
    cfg = utils.load_config()
    columns = cfg["schema"]["columns"]
    assert len(columns) == cfg["dataset"]["expected_columns"] == 32
    assert len(set(columns)) == len(columns)
    assert cfg["schema"]["target"] in columns


def test_feature_groups_partition_all_columns():
    cfg = utils.load_config()
    g = utils.feature_groups(cfg)
    everything = [g["target"], g["time"], *g["numeric"], *g["categorical"]]
    assert sorted(everything) == sorted(cfg["schema"]["columns"])


def test_target_order_matches_raw_labels_ignoring_case():
    cfg = utils.load_config()
    raw = [x.casefold() for x in cfg["schema"]["target_raw_labels"]]
    clean = [x.casefold() for x in cfg["schema"]["target_order"]]
    assert raw == clean


def test_stage_modules_and_folders_exist():
    for name in ["data_acquisition", "eda", "features", "models", "evaluate_deploy", "utils"]:
        assert (ROOT / "src" / f"{name}.py").is_file(), name
    for folder in ["data/raw", "data/interim", "data/processed", "reports/figures",
                   "reports/tables", "models", "app", "tests", "team", "docs", "configs"]:
        assert (ROOT / folder).is_dir(), folder


def test_contract_check_flags_missing_columns():
    cfg = utils.load_config()
    problems = utils.check_clean_contract(pd.DataFrame({"Time": ["10:00:00"]}), cfg)
    assert problems and "columns differ" in problems[0]


def test_config_paths_are_relative():
    cfg = utils.load_config()
    for value in cfg["paths"].values():
        assert not Path(value).is_absolute()
