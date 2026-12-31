"""Tests for stage 1 (data acquisition, validation, cleaning).

The small DataFrames below are test fixtures that exercise the code paths.
They are not results and are never used in the report. The last test runs on
the real downloaded file and is skipped when that file is not present.
"""
import copy
import hashlib
import json

import pandas as pd
import pytest

from src import data_acquisition as da
from src import utils

CFG = utils.load_config()
COLUMNS = CFG["schema"]["columns"]
RAW_PATH = utils.resolve_path(CFG["paths"]["raw_csv"])


def make_raw(overrides):
    """Build a raw-style (all text) DataFrame with all 32 columns from per-row overrides."""
    base = {c: "Other" for c in COLUMNS}
    base.update({"Time": "10:00:00", "Day_of_week": "Monday", "Sex_of_driver": "Male",
                 "Number_of_vehicles_involved": "2", "Number_of_casualties": "1",
                 "Accident_severity": "Slight Injury", "Light_conditions": "Daylight",
                 "Road_surface_conditions": "Dry"})
    rows = [{**base, **o} for o in overrides]
    return pd.DataFrame(rows, columns=COLUMNS, dtype="str")


def messy_frame():
    return make_raw([
        {"Time": "10:00:00", "Area_accident_occured": " Church areas", "Fitness_of_casuality": "NormalNormal",
         "Pedestrian_movement": "Crossing from nearside - masked by parked or statioNot a Pedestrianry vehicle",
         "Type_of_vehicle": "Lorry (41?100Q)", "Defect_of_vehicle": "7", "Age_band_of_casualty": "5",
         "Sex_of_driver": "Unknown", "Educational_level": "", "Casualty_class": "na",
         "Accident_severity": "Fatal injury", "Lanes_or_Medians": "other"},
        {"Time": "11:00:00", "Area_accident_occured": "Rural village areasOffice areas", "Fitness_of_casuality": "Normal",
         "Casualty_severity": "3"},
        {"Time": "12:00:00", "Area_accident_occured": "Church areas", "Fitness_of_casuality": "Normal"},
        {"Time": "13:00:00", "Area_accident_occured": "Office areas", "Fitness_of_casuality": "Normal"},
    ])


# ---------------------------------------------------------------- download
def small_cfg(tmp_path, payload: bytes):
    cfg = copy.deepcopy(CFG)
    cfg["dataset"]["expected_sha256"] = hashlib.sha256(payload).hexdigest()
    return cfg


def test_sha256_helpers_agree(tmp_path):
    f = tmp_path / "x.bin"
    f.write_bytes(b"hello road crashes")
    assert da.sha256_of_file(f) == da.sha256_of_bytes(b"hello road crashes")


def test_download_falls_back_to_mirror_when_official_returns_wrong_content(tmp_path):
    good = b"a,b\n1,2\n"
    cfg = small_cfg(tmp_path, good)

    def fake_fetch(url, timeout=60):
        if url == cfg["dataset"]["official_url"]:
            return 200, b"<html>challenge page</html>", None  # HTTP 200 but not the file
        return 200, good, None

    meta = da.download_raw(cfg, root=tmp_path, fetch=fake_fetch)
    assert meta["url_used"] == "mirror"
    assert meta["sha256_verified"] is True
    assert meta["download_attempts"][0]["outcome"].startswith("rejected")
    assert (tmp_path / cfg["paths"]["raw_csv"]).read_bytes() == good
    assert json.loads((tmp_path / cfg["paths"]["source_metadata"]).read_text())["license"] == "CC BY 4.0"


def test_download_uses_official_url_first_when_it_works(tmp_path):
    good = b"a,b\n1,2\n"
    cfg = small_cfg(tmp_path, good)
    meta = da.download_raw(cfg, root=tmp_path, fetch=lambda url, timeout=60: (200, good, None))
    assert meta["url_used"] == "official"
    assert len(meta["download_attempts"]) == 1


def test_download_raises_and_writes_nothing_when_no_source_matches(tmp_path):
    cfg = small_cfg(tmp_path, b"expected content")
    with pytest.raises(RuntimeError):
        da.download_raw(cfg, root=tmp_path, fetch=lambda url, timeout=60: (403, b"denied", None))
    assert not (tmp_path / cfg["paths"]["raw_csv"]).exists()


def test_download_reuses_verified_existing_file_without_network(tmp_path):
    good = b"a,b\n1,2\n"
    cfg = small_cfg(tmp_path, good)
    da.download_raw(cfg, root=tmp_path, fetch=lambda url, timeout=60: (200, good, None))

    def must_not_be_called(url, timeout=60):
        raise AssertionError("network used although a verified file exists")

    meta = da.download_raw(cfg, root=tmp_path, fetch=must_not_be_called)
    assert meta["sha256_verified"] is True


# -------------------------------------------------------------- validation
def test_validate_raw_passes_for_matching_schema():
    df = messy_frame()
    cfg = copy.deepcopy(CFG)
    cfg["dataset"]["expected_rows"] = len(df)
    report = da.validate_raw(df, cfg)
    assert report["passed"], report["checks"]
    assert report["n_warnings"] > 0  # the fixture is deliberately messy


def test_validate_raw_fails_on_wrong_row_count():
    df = messy_frame()
    report = da.validate_raw(df, CFG)  # config expects 12,316 rows
    assert not report["passed"]
    assert any(c["name"] == "row_count" and c["status"] == "FAIL" for c in report["checks"])


def test_validate_raw_fails_when_a_column_is_missing():
    df = messy_frame().drop(columns=["Cause_of_accident"])
    report = da.validate_raw(df, CFG)
    assert not report["passed"]
    assert any(c["name"] == "columns" and c["status"] == "FAIL" for c in report["checks"])


def test_validate_raw_flags_unknown_target_label_and_bad_time():
    df = messy_frame()
    df.loc[0, "Accident_severity"] = "Dead"
    df.loc[1, "Time"] = "25:99:00"
    cfg = copy.deepcopy(CFG)
    cfg["dataset"]["expected_rows"] = len(df)
    failed = {c["name"] for c in da.validate_raw(df, cfg)["checks"] if c["status"] == "FAIL"}
    assert {"target_labels", "time_format_HH:MM:SS"} <= failed


def test_detectors_find_known_problems():
    s = pd.Series(["Normal", "NormalNormal", "Rural areas", "Office areas", "Rural areasOffice areas", "Deaf"])
    assert da.find_concatenated_values(s).keys() == {"NormalNormal", "Rural areasOffice areas"}
    assert da.find_numeric_codes(pd.Series(["5", "7", "5", "No defect"])) == {"5": 2, "7": 1}
    assert "other" in da.find_case_variants(pd.Series(["Other", "other", "Other", "Dry"]))
    assert da.find_embedded_corruption(pd.Series(["statioNot a Pedestrianry", "Not a Pedestrian"])) == {
        "statioNot a Pedestrianry": 1}
    assert da.whitespace_cells(pd.Series([" a", "b", "c  d"])) == 2


# ---------------------------------------------------------------- cleaning
def test_clean_applies_every_documented_rule():
    clean, log = da.clean(messy_frame(), CFG)
    assert len(clean) == 4  # nothing dropped
    assert clean.loc[0, "Area_accident_occured"] == "Church areas"  # whitespace
    assert pd.isna(clean.loc[1, "Area_accident_occured"])  # glued categories -> missing
    assert clean.loc[0, "Fitness_of_casuality"] == "Normal"
    assert clean.loc[0, "Pedestrian_movement"] == "Crossing from nearside - masked by parked or stationary vehicle"
    assert clean.loc[0, "Type_of_vehicle"] == "Lorry (41-100Q)"
    assert clean.loc[0, "Defect_of_vehicle"] == "Code 7"
    assert clean.loc[0, "Age_band_of_casualty"] == "Code 5"
    assert clean.loc[0, "Lanes_or_Medians"] == "Other"  # case variant merged
    assert clean.loc[0, "Accident_severity"] == "Fatal Injury"
    for col in ("Sex_of_driver", "Educational_level", "Casualty_class"):
        assert pd.isna(clean.loc[0, col]), col  # 'Unknown', blank and 'na' -> missing
    assert clean.loc[1, "Casualty_severity"] == "3"  # coded column stays text
    assert clean["Number_of_casualties"].dtype.kind == "i"
    assert {e["action"] for e in log} >= {"trim and collapse whitespace", "repair corrupted text",
                                          "label undocumented numeric codes", "placeholder -> missing",
                                          "standardise target labels"}


def test_case_variants_in_one_column_are_merged_to_the_most_common_spelling():
    raw = make_raw([{"Time": "01:00:00", "Weather_conditions": "Raining"},
                    {"Time": "02:00:00", "Weather_conditions": "raining"},
                    {"Time": "03:00:00", "Weather_conditions": "Raining"}])
    clean, log = da.clean(raw, CFG)
    assert clean["Weather_conditions"].tolist() == ["Raining"] * 3
    entry = next(e for e in log if e["action"] == "merge case variants")
    assert entry["column"] == "Weather_conditions" and entry["cells_affected"] == 1


def test_cleaned_frame_satisfies_the_contract_for_later_stages():
    clean, _ = da.clean(messy_frame(), CFG)
    assert utils.check_clean_contract(clean, CFG) == []


def test_exact_duplicates_are_removed_and_logged():
    raw = make_raw([{}, {}, {"Time": "11:00:00"}])
    clean, log = da.clean(raw, CFG)
    assert len(clean) == 2
    entry = next(e for e in log if e["action"] == "drop exact duplicate rows")
    assert entry["cells_affected"] == 1


def test_no_row_is_dropped_for_missing_features():
    raw = make_raw([{"Time": f"0{i}:00:00", "Educational_level": "", "Service_year_of_vehicle": "Unknown"} for i in range(5)])
    clean, _ = da.clean(raw, CFG)
    assert len(clean) == 5
    assert clean["Educational_level"].isna().all()


def test_target_placeholder_is_an_error_not_a_silent_drop():
    raw = make_raw([{"Accident_severity": "Unknown"}])
    with pytest.raises(ValueError):
        da.clean(raw, CFG)


def test_validate_clean_reports_problems_when_corruption_remains():
    clean, _ = da.clean(messy_frame(), CFG)
    clean.loc[0, "Fitness_of_casuality"] = "statioNot a Pedestrianry"
    report = da.validate_clean(clean, CFG, raw_rows=4, n_duplicates_dropped=0)
    assert not report["passed"]


# --------------------------------------------------------- whole stage run
def test_run_end_to_end_on_a_tiny_fixture(tmp_path):
    raw = messy_frame()
    payload = raw.to_csv(index=False, lineterminator="\r\n").encode("ascii")
    cfg = copy.deepcopy(CFG)
    cfg["dataset"]["expected_sha256"] = hashlib.sha256(payload).hexdigest()
    cfg["dataset"]["expected_rows"] = len(raw)
    result = da.run(cfg, root=tmp_path, fetch=lambda url, timeout=60: (200, payload, None))
    assert result["clean_report"]["passed"]
    for rel in ("data/interim/rta_clean.csv", "data/raw/source_metadata.json", "reports/tables/validation_report.json",
                "reports/tables/data_quality_profile.csv", "reports/tables/cleaning_log.csv",
                "reports/tables/cleaning_summary.json", "reports/data_quality_report.md"):
        assert (tmp_path / rel).is_file(), rel
    reloaded = utils.load_clean_data(cfg, tmp_path / "data/interim/rta_clean.csv")
    assert utils.check_clean_contract(reloaded, cfg) == []
    severity_codes = reloaded["Casualty_severity"].dropna().tolist()
    assert "3" in severity_codes and "3.0" not in severity_codes  # the code stays text, not a float


# ------------------------------------------------------------- real data
@pytest.mark.skipif(not RAW_PATH.exists(), reason="raw dataset not downloaded yet")
def test_real_raw_file_validates_and_cleans():
    raw = da.read_raw(RAW_PATH)
    report = da.validate_raw(raw, CFG)
    assert report["passed"], [c for c in report["checks"] if c["status"] == "FAIL"]
    assert raw.shape == (CFG["dataset"]["expected_rows"], CFG["dataset"]["expected_columns"])
    clean, _ = da.clean(raw, CFG)
    assert len(clean) == len(raw)
    assert utils.check_clean_contract(clean, CFG) == []
    assert da.validate_clean(clean, CFG, len(raw), 0)["passed"]
