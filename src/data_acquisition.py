"""Stage 1 - Data acquisition, validation and cleaning.

Owner : Betty Oda (ugr/30298/15)            Day 1, Fri 2027-01-01

What this stage does
    1. Downloads the raw Mendeley file (official URL first, GitHub mirror as fallback)
       and verifies its SHA-256 checksum.
    2. Validates the schema and the values (row count, columns, types, duplicates,
       unexpected values).
    3. Profiles data quality (blank cells, 'Unknown' / 'na' placeholders, whitespace,
       case variants, corrupted text).
    4. Cleans the data with documented, justified rules. No rows are dropped because a
       feature is missing. No encoding, scaling or splitting happens here (stage 3).
    5. Saves the cleaned dataset and the reports that prove what was done.

Inputs   configs/config.yaml, network access (only if the raw file is not already present)
Outputs  data/raw/RTA_Dataset.csv                 raw file (not committed)
         data/raw/source_metadata.json            provenance record
         data/interim/rta_clean.csv               cleaned dataset (not committed)
         reports/tables/validation_report.json
         reports/tables/data_quality_profile.csv
         reports/tables/cleaning_log.csv
         reports/tables/cleaning_summary.json
         reports/data_quality_report.md

Run      .venv\\Scripts\\python.exe -m src.data_acquisition
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
from pathlib import Path
from typing import Callable

import pandas as pd
import requests

from src.utils import check_clean_contract, feature_groups, load_clean_data, load_config, resolve_path

USER_AGENT = "road-crash-course-project/1.0 (student coursework)"
MAX_DOWNLOAD_BYTES = 50 * 1024 * 1024  # refuse anything larger than 50 MB
NA_TOKENS = {"na", "n/a", "nan", "null"}  # 'na'-style placeholders (blank and 'unknown' are counted separately)
CORRUPTION_PATTERN = r"(?<=\w)Not a Pedestrian|Not a Pedestrian(?=\w)"  # 'Not a Pedestrian' glued inside a word
QUESTION_MARK_RANGE = r"(?<=\d)\?(?=\d)"  # '41?100' - a range dash lost in the source


# ---------------------------------------------------------------------------
# 1. Download and checksum
# ---------------------------------------------------------------------------
def sha256_of_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_of_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def fetch_url(url: str, timeout: int = 60) -> tuple[int | None, bytes | None, str | None]:
    """GET a URL. Returns (http_status, content, error). Content is capped at 50 MB."""
    try:
        with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=timeout, stream=True) as resp:
            chunks, total = [], 0
            for chunk in resp.iter_content(65536):
                total += len(chunk)
                if total > MAX_DOWNLOAD_BYTES:
                    return resp.status_code, None, "response larger than 50 MB"
                chunks.append(chunk)
            return resp.status_code, b"".join(chunks), None
    except requests.RequestException as exc:
        return None, None, type(exc).__name__


def download_raw(cfg: dict, root: Path | None = None, force: bool = False,
                 fetch: Callable = fetch_url) -> dict:
    """Make sure the raw file exists and matches the expected checksum; record its provenance.

    The official URL is tried first. A response only counts if its SHA-256 matches the
    expected value, so a Cloudflare challenge page (HTTP 200 but wrong content) is
    rejected and the mirror is used instead.
    """
    ds = cfg["dataset"]
    raw_path = resolve_path(cfg["paths"]["raw_csv"], root)
    meta_path = resolve_path(cfg["paths"]["source_metadata"], root)
    expected = ds["expected_sha256"]

    if raw_path.exists() and not force and sha256_of_file(raw_path) == expected:
        if meta_path.exists():
            return json.loads(meta_path.read_text(encoding="utf-8"))
        return _write_metadata(cfg, meta_path, raw_path, attempts=[], used="existing local file (checksum verified)")

    attempts: list[dict] = []
    for name, url in (("official", ds["official_url"]), ("mirror", ds["mirror_url"])):
        status, content, error = fetch(url)
        attempt = {"source": name, "url": url, "http_status": status, "bytes_received": len(content or b"")}
        if error:
            attempt["outcome"] = f"error: {error}"
        elif status != 200:
            attempt["outcome"] = f"HTTP {status}"
        else:
            digest = sha256_of_bytes(content)
            if digest == expected:
                attempt["outcome"] = "ok - checksum matches"
            else:
                attempt["outcome"] = "rejected - checksum does not match (not the expected file)"
                attempt["sha256_received"] = digest
        attempts.append(attempt)
        if attempt["outcome"].startswith("ok"):
            raw_path.parent.mkdir(parents=True, exist_ok=True)
            tmp = raw_path.with_suffix(".part")
            tmp.write_bytes(content)
            tmp.replace(raw_path)
            return _write_metadata(cfg, meta_path, raw_path, attempts, used=name)

    raise RuntimeError("Could not download a file with the expected checksum. Attempts: "
                       + json.dumps(attempts, indent=2))


def _write_metadata(cfg: dict, meta_path: Path, raw_path: Path, attempts: list[dict], used: str) -> dict:
    ds = cfg["dataset"]
    actual = sha256_of_file(raw_path)
    meta = {
        "dataset_title": ds["title"],
        "author": ds["author"],
        "publisher": ds["publisher"],
        "doi": ds["doi"],
        "landing_page": ds["landing_page"],
        "license": ds["license"],
        "official_url": ds["official_url"],
        "mirror_url": ds["mirror_url"],
        "url_used": used if used in ("official", "mirror") else used,
        "url_used_address": {"official": ds["official_url"], "mirror": ds["mirror_url"]}.get(used, None),
        "download_attempts": attempts,
        "access_date": dt.date.today().isoformat(),
        "recorded_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        "sha256_expected": ds["expected_sha256"],
        "sha256_actual": actual,
        "sha256_verified": actual == ds["expected_sha256"],
        "size_bytes": raw_path.stat().st_size,
        "local_path": cfg["paths"]["raw_csv"],
    }
    meta_path.parent.mkdir(parents=True, exist_ok=True)
    meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def read_raw(path: Path) -> pd.DataFrame:
    """Read the raw CSV with every cell kept as text (so nothing is silently converted)."""
    return pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False)


# ---------------------------------------------------------------------------
# 2. Small detectors used by validation, profiling and post-clean checks
# ---------------------------------------------------------------------------
def tidy(series: pd.Series) -> pd.Series:
    """Trim and collapse repeated whitespace."""
    return series.str.strip().str.replace(r"\s+", " ", regex=True)


def whitespace_cells(series: pd.Series) -> int:
    return int((series != tidy(series)).sum())


def value_counts_dict(series: pd.Series) -> dict[str, int]:
    """value_counts as a plain {text: int} dict (JSON- and print-friendly)."""
    return {str(k): int(v) for k, v in series.value_counts().items()}


def find_embedded_corruption(series: pd.Series) -> dict[str, int]:
    values = tidy(series)
    bad = values[values.str.contains(CORRUPTION_PATTERN, regex=True, na=False)]
    return {str(k): int(v) for k, v in bad.value_counts().items()}


def find_concatenated_values(series: pd.Series, min_part: int = 3) -> dict[str, dict]:
    """Values that are two other values of the same column written back to back."""
    values = tidy(series).dropna()
    uniques = set(values.unique())
    counts = values.value_counts()
    found = {}
    for value in uniques:
        for i in range(min_part, len(value) - min_part + 1):
            left, right = value[:i], value[i:]
            if left in uniques and right in uniques:
                found[value] = {"parts": [left, right], "count": int(counts[value])}
                break
    return found


def find_case_variants(series: pd.Series) -> dict[str, dict[str, int]]:
    """Groups of spellings that differ only by letter case (after trimming)."""
    counts = tidy(series).dropna().value_counts()
    groups: dict[str, dict[str, int]] = {}
    for value, n in counts.items():
        groups.setdefault(value.casefold(), {})[value] = int(n)
    return {k: v for k, v in groups.items() if len(v) > 1}


def find_numeric_codes(series: pd.Series) -> dict[str, int]:
    values = tidy(series)
    codes = values[values.str.fullmatch(r"\d+", na=False)]
    return {str(k): int(v) for k, v in codes.value_counts().items()}


def count_question_mark_ranges(series: pd.Series) -> int:
    return int(series.str.contains(QUESTION_MARK_RANGE, regex=True, na=False).sum())


# ---------------------------------------------------------------------------
# 3. Validation of the raw file
# ---------------------------------------------------------------------------
def validate_raw(df: pd.DataFrame, cfg: dict, meta: dict | None = None) -> dict:
    """Check the raw file against the expected schema. Returns a report with real counts."""
    ds, schema, cc = cfg["dataset"], cfg["schema"], cfg["cleaning"]
    groups = feature_groups(cfg)
    placeholder = {t.casefold() for t in cc["placeholder_tokens"]}
    checks: list[dict] = []

    def add(name: str, passed: bool, detail: str, severity: str = "error", data=None) -> None:
        item = {"name": name, "status": "pass" if passed else ("FAIL" if severity == "error" else "WARN"),
                "severity": severity, "detail": detail}
        if data is not None:
            item["data"] = data
        checks.append(item)

    if meta is not None:
        add("checksum", bool(meta.get("sha256_verified")),
            f"SHA-256 {meta.get('sha256_actual')} (expected {ds['expected_sha256']}); file size {meta.get('size_bytes')} bytes")
    add("row_count", len(df) == ds["expected_rows"], f"{len(df)} rows (expected {ds['expected_rows']})")
    cols_ok = list(df.columns) == list(schema["columns"])
    add("columns", cols_ok, f"{df.shape[1]} columns; names and order {'match' if cols_ok else 'DO NOT match'} the schema",
        data=None if cols_ok else {"missing": [c for c in schema["columns"] if c not in df.columns],
                                   "unexpected": [c for c in df.columns if c not in schema["columns"]]})
    if not cols_ok:
        return _finish_report(checks, df)

    empty_cols = [c for c in df.columns if not (df[c].str.strip() != "").any()]
    add("no_entirely_empty_columns", not empty_cols, f"{len(empty_cols)} entirely empty columns", data=empty_cols or None)

    times = pd.to_datetime(df[groups["time"]].str.strip(), format="%H:%M:%S", errors="coerce")
    add("time_format_HH:MM:SS", int(times.isna().sum()) == 0,
        f"{int(times.isna().sum())} unparseable Time values; hours range {int(times.dt.hour.min())}-{int(times.dt.hour.max())}")

    for col in groups["numeric"]:
        digits = df[col].str.strip().str.fullmatch(r"\d+")
        lo, hi = schema["numeric_ranges"][col]
        numbers = pd.to_numeric(df[col].where(digits), errors="coerce")
        in_range = numbers.between(lo, hi)
        add(f"numeric_{col}", bool(digits.all() and in_range.all()),
            f"{int((~digits).sum())} non-integer cells; {int((~in_range).sum())} values outside {lo}-{hi}; "
            f"observed min {int(numbers.min())}, max {int(numbers.max())}")

    target_values = df[groups["target"]].str.strip()
    unexpected_labels = sorted(set(target_values) - set(schema["target_raw_labels"]))
    add("target_labels", not unexpected_labels,
        f"target labels: {value_counts_dict(target_values)}; unexpected labels: {unexpected_labels}")

    for col, allowed in schema["expected_values"].items():
        values = tidy(df[col])
        extra = values[~values.isin(allowed) & ~values.str.casefold().isin(placeholder)]
        add(f"expected_values_{col}", extra.empty,
            f"{len(extra)} cells outside the known value set (placeholders excluded)",
            severity="warning", data=value_counts_dict(extra) or None)

    n_dup = int(df.duplicated().sum())
    add("exact_duplicate_rows", n_dup == 0, f"{n_dup} exact duplicate rows", severity="warning")

    text_cols = [c for c in df.columns if c not in groups["numeric"]]
    categorical = groups["categorical"]

    ws = {c: whitespace_cells(df[c]) for c in text_cols if whitespace_cells(df[c])}
    add("whitespace", not ws, f"{sum(ws.values())} cells with leading, trailing or repeated spaces in {len(ws)} columns",
        severity="warning", data=ws or None)

    merged = {c: int(df[c].nunique() - tidy(df[c]).nunique()) for c in text_cols}
    merged = {c: n for c, n in merged.items() if n > 0}
    add("whitespace_variants", not merged,
        f"{sum(merged.values())} categories become identical to another category once spaces are tidied "
        f"({', '.join(merged) or 'none'})", severity="warning", data=merged or None)

    case = {c: find_case_variants(df[c]) for c in categorical + [groups["target"]] if find_case_variants(df[c])}
    add("case_variants", not case, f"{len(case)} columns have spellings that differ only by letter case",
        severity="warning", data=case or None)

    codes = {c: find_numeric_codes(df[c]) for c in categorical
             if c not in cc["coded_categorical_columns"] and find_numeric_codes(df[c])}
    add("numeric_codes_in_text_columns", not codes,
        f"{sum(sum(v.values()) for v in codes.values())} cells hold bare numeric codes inside text columns ({', '.join(codes) or 'none'})",
        severity="warning", data=codes or None)

    corrupt = {c: find_embedded_corruption(df[c]) for c in categorical if find_embedded_corruption(df[c])}
    add("embedded_corruption", not corrupt,
        f"{sum(sum(v.values()) for v in corrupt.values())} cells contain 'Not a Pedestrian' glued inside another word",
        severity="warning", data=corrupt or None)

    glued = {c: find_concatenated_values(df[c]) for c in categorical if find_concatenated_values(df[c])}
    add("concatenated_values", not glued,
        f"{sum(v['count'] for d in glued.values() for v in d.values())} cells are two category names written back to back",
        severity="warning", data=glued or None)

    qm = {c: count_question_mark_ranges(df[c]) for c in categorical if count_question_mark_ranges(df[c])}
    add("question_mark_ranges", not qm, f"{sum(qm.values())} cells contain a '?' between two digits (lost range dash)",
        severity="warning", data=qm or None)

    report = _finish_report(checks, df)
    na_cols = [c for c in text_cols if (df[c].str.strip().str.casefold() == "na").any()]
    if na_cols:
        masks = [df[c].str.strip().str.casefold() == "na" for c in na_cols]
        report["observations"] = {
            "na_columns": na_cols,
            "na_rows_identical_across_columns": bool(all((masks[0] == m).all() for m in masks)),
            "na_rows": int(masks[0].sum()),
        }
    return report


def _finish_report(checks: list[dict], df: pd.DataFrame) -> dict:
    errors = [c for c in checks if c["status"] == "FAIL"]
    warnings = [c for c in checks if c["status"] == "WARN"]
    return {"rows": int(len(df)), "columns": int(df.shape[1]), "passed": not errors,
            "n_errors": len(errors), "n_warnings": len(warnings), "checks": checks}


# ---------------------------------------------------------------------------
# 4. Cleaning
# ---------------------------------------------------------------------------
def clean(raw: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, list[dict]]:
    """Apply the documented cleaning rules. Returns (clean dataframe, cleaning log)."""
    groups = feature_groups(cfg)
    cc = cfg["cleaning"]
    target = groups["target"]
    text_cols = [c for c in raw.columns if c not in groups["numeric"]]
    label_cols = groups["categorical"] + [target]
    df = raw.copy()
    log: list[dict] = []

    def record(step: int, action: str, column: str, cells: int, detail: str, why: str) -> None:
        log.append({"step": step, "action": action, "column": column, "cells_affected": int(cells),
                    "detail": detail, "justification": why})

    # Step 1 - whitespace
    why = "Leading, trailing or repeated spaces create fake categories (' Church areas' vs 'Church areas')."
    for col in text_cols:
        new = tidy(df[col])
        changed = int((new != df[col]).sum())
        if changed:
            record(1, "trim and collapse whitespace", col, changed, "strip ends; repeated spaces -> one space", why)
            df[col] = new

    # Step 2 - explicit text repairs from the config
    for rule in cc["value_repairs"]:
        cols = groups["categorical"] if rule["columns"] == "all_categorical" else rule["columns"]
        for col in cols:
            s = df[col]
            if rule["match"] == "exact":
                mask = s == rule["find"]
            elif rule["match"] == "substring":
                mask = s.str.contains(rule["find"], regex=False, na=False)
            else:
                mask = s.str.contains(rule["find"], regex=True, na=False)
            n = int(mask.sum())
            if not n:
                continue
            if rule["replace"] is None:
                df[col] = s.mask(mask)
                detail = f"'{rule['find']}' -> missing"
            elif rule["match"] == "exact":
                df[col] = s.mask(mask, rule["replace"])
                detail = f"'{rule['find']}' -> '{rule['replace']}'"
            else:
                df[col] = s.str.replace(rule["find"], rule["replace"], regex=rule["match"] == "regex")
                detail = f"'{rule['find']}' -> '{rule['replace']}'"
            record(2, "repair corrupted text", col, n, detail, rule["reason"])

    # Step 3 - bare numeric codes inside text columns
    for col in cc["numeric_code_columns"]:
        mask = df[col].str.fullmatch(r"\d+", na=False)
        n = int(mask.sum())
        if n:
            counts = dict(df.loc[mask, col].value_counts())
            df[col] = df[col].where(~mask, "Code " + df[col])
            record(3, "label undocumented numeric codes", col, n,
                   "; ".join(f"'{k}' -> 'Code {k}' ({v} cells)" for k, v in counts.items()),
                   "A bare digit among text categories has no documented meaning. 'Code N' keeps the "
                   "information without letting it be read as a number.")

    # Step 4 - placeholders become missing values
    tokens = {t.casefold() for t in cc["placeholder_tokens"]}
    why = ("Blank, 'Unknown' and 'na' all mean the information is not available. One representation (missing) is "
           "easier to count and handle later. No row is dropped; the blank/unknown/na split is kept in data_quality_profile.csv.")
    for col in text_cols:
        key = df[col].str.casefold()
        mask = key.isin(tokens)
        n = int(mask.sum())
        if not n:
            continue
        if col == target:
            raise ValueError(f"Target column {target} contains {n} placeholder values; cannot continue.")
        parts = key[mask].map(lambda v: "blank" if v == "" else v).value_counts()
        record(4, "placeholder -> missing", col, n, ", ".join(f"{k}={v}" for k, v in parts.items()), why)
        df[col] = df[col].mask(mask)

    # Step 5 - merge spellings that differ only by letter case
    why = "Spellings that differ only by letter case are the same category."
    for col in label_cols:
        counts = df[col].value_counts()
        by_fold: dict[str, list[tuple[int, str]]] = {}
        for value, n in counts.items():
            by_fold.setdefault(value.casefold(), []).append((int(n), value))
        mapping = {}
        for items in by_fold.values():
            if len(items) > 1:
                canonical = max(items)[1]  # most frequent spelling (ties: alphabetical)
                mapping.update({v: canonical for _, v in items if v != canonical})
        if mapping:
            n = int(df[col].isin(list(mapping)).sum())
            df[col] = df[col].replace(mapping)
            record(5, "merge case variants", col, n, "; ".join(f"'{k}' -> '{v}'" for k, v in mapping.items()), why)

    # Step 6 - consistent target spelling
    mapping = cc["target_label_map"]
    n = int(df[target].isin(list(mapping)).sum())
    if n:
        df[target] = df[target].replace(mapping)
        record(6, "standardise target labels", target, n, "; ".join(f"'{k}' -> '{v}'" for k, v in mapping.items()),
               "Consistent capitalisation of the three class names. The classes themselves are unchanged.")

    # Step 7 - integer counts
    for col in groups["numeric"]:
        df[col] = pd.to_numeric(df[col], errors="raise").astype("int64")
        record(7, "cast to integer", col, len(df), "text -> int64", "These columns are whole-number counts.")

    # Step 8 - exact duplicates
    n_dup = int(df.duplicated().sum())
    if cc["drop_exact_duplicates"]:
        df = df.drop_duplicates().reset_index(drop=True)
    record(8, "drop exact duplicate rows", "(all columns)", n_dup,
           f"{n_dup} exact duplicate rows found and removed" if n_dup else "no exact duplicate rows found; none removed",
           "Identical rows are most likely the same record entered twice.")

    if df[target].isna().any():
        raise ValueError("Cleaning produced missing target values.")
    return df, log


def validate_clean(df: pd.DataFrame, cfg: dict, raw_rows: int, n_duplicates_dropped: int) -> dict:
    """Check the cleaned dataframe against the contract promised to the later stages."""
    groups = feature_groups(cfg)
    problems = check_clean_contract(df, cfg)
    if len(df) != raw_rows - n_duplicates_dropped:
        problems.append(f"row count {len(df)} != raw rows {raw_rows} - duplicates dropped {n_duplicates_dropped}")
    remaining = {}
    for col in groups["categorical"]:
        if col in cfg["cleaning"]["coded_categorical_columns"]:
            continue
        for label, found in (("numeric_codes", find_numeric_codes(df[col].dropna())),
                             ("embedded_corruption", find_embedded_corruption(df[col].dropna())),
                             ("concatenated_values", find_concatenated_values(df[col].dropna())),
                             ("case_variants", find_case_variants(df[col].dropna()))):
            if found:
                remaining.setdefault(col, {})[label] = found
        if count_question_mark_ranges(df[col].dropna()):
            remaining.setdefault(col, {})["question_mark_ranges"] = count_question_mark_ranges(df[col].dropna())
    if remaining:
        problems.append(f"known data problems still present in {sorted(remaining)}")
    return {"passed": not problems, "problems": problems, "remaining_known_problems": remaining,
            "rows": int(len(df)), "columns": int(df.shape[1])}


# ---------------------------------------------------------------------------
# 5. Profiling and reports
# ---------------------------------------------------------------------------
def profile_quality(raw: pd.DataFrame, clean_df: pd.DataFrame, cfg: dict) -> pd.DataFrame:
    """One row per column: what the raw data looked like and what is missing after cleaning."""
    groups = feature_groups(cfg)
    role = {groups["target"]: "target", groups["time"]: "time",
            **{c: "numeric" for c in groups["numeric"]}, **{c: "categorical" for c in groups["categorical"]}}
    rows = []
    for col in raw.columns:
        s = raw[col].str.strip()
        key = s.str.casefold()
        n_blank = int((s == "").sum())
        n_na = int(key.isin(NA_TOKENS).sum())
        n_unknown = int((key == "unknown").sum())
        after = clean_df[col]
        top = after.value_counts().head(1)
        rows.append({
            "column": col,
            "role": role[col],
            "n_unique_raw": int(raw[col].nunique()),
            "n_blank": n_blank,
            "n_na_token": n_na,
            "n_unknown": n_unknown,
            "n_missing_like_raw": n_blank + n_na + n_unknown,
            "pct_missing_like_raw": round(100 * (n_blank + n_na + n_unknown) / len(raw), 2),
            "n_whitespace_cells": whitespace_cells(raw[col]),
            "n_case_variant_groups": len(find_case_variants(raw[col])) if role[col] in ("categorical", "target") else 0,
            "n_numeric_code_cells": sum(find_numeric_codes(raw[col]).values()) if role[col] == "categorical" else 0,
            "n_unique_clean": int(after.nunique()),
            "n_missing_after_cleaning": int(after.isna().sum()),
            "pct_missing_after_cleaning": round(100 * after.isna().mean(), 2),
            "top_value_after_cleaning": str(top.index[0]) if len(top) else "",
            "top_value_pct": round(100 * int(top.iloc[0]) / len(after), 2) if len(top) else 0.0,
        })
    return pd.DataFrame(rows)


def _to_builtin(obj):
    if hasattr(obj, "item"):
        return obj.item()
    return str(obj)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=_to_builtin), encoding="utf-8")


def build_summary(raw: pd.DataFrame, clean_df: pd.DataFrame, profile: pd.DataFrame, log: list[dict], cfg: dict) -> dict:
    target = cfg["schema"]["target"]
    log_df = pd.DataFrame(log)
    return {
        "rows_raw": int(len(raw)),
        "rows_clean": int(len(clean_df)),
        "rows_dropped": int(len(raw) - len(clean_df)),
        "columns": int(clean_df.shape[1]),
        "target": target,
        "target_distribution_clean": {k: int(v) for k, v in clean_df[target].value_counts().items()},
        "missing_like_cells_raw": {
            "blank": int(profile["n_blank"].sum()),
            "na_token": int(profile["n_na_token"].sum()),
            "unknown": int(profile["n_unknown"].sum()),
            "total": int(profile["n_missing_like_raw"].sum()),
        },
        "missing_cells_after_cleaning": int(clean_df.isna().sum().sum()),
        "cells_set_to_missing_by_text_repair": int(clean_df.isna().sum().sum() - profile["n_missing_like_raw"].sum()),
        "columns_with_missing_after_cleaning": int((profile["n_missing_after_cleaning"] > 0).sum()),
        "rows_with_any_missing_after_cleaning": int(clean_df.isna().any(axis=1).sum()),
        "pct_rows_with_any_missing_after_cleaning": round(100 * clean_df.isna().any(axis=1).mean(), 2),
        "cells_changed_by_action": {k: int(v) for k, v in log_df.groupby("action")["cells_affected"].sum().items()
                                    if k not in ("cast to integer",)},
        "n_cleaning_log_entries": int(len(log_df)),
    }


def render_markdown_report(meta: dict, raw_report: dict, clean_report: dict, profile: pd.DataFrame,
                           log: list[dict], summary: dict) -> str:
    log_df = pd.DataFrame(log)[["step", "action", "column", "cells_affected", "detail"]]
    checks = pd.DataFrame([{"check": c["name"], "status": c["status"], "result": c["detail"]}
                           for c in raw_report["checks"]])
    top_missing = profile.sort_values("pct_missing_after_cleaning", ascending=False)
    top_missing = top_missing[top_missing["n_missing_after_cleaning"] > 0][
        ["column", "n_blank", "n_na_token", "n_unknown", "n_missing_after_cleaning", "pct_missing_after_cleaning"]]
    used = meta.get("url_used")
    lines = [
        "# Data quality report (stage 1)",
        "",
        "Generated by `src/data_acquisition.py`. Every number below was computed from the real file.",
        "",
        "## 1. Source and provenance",
        "",
        f"- Dataset: {meta['dataset_title']} ({meta['author']}), {meta['publisher']}",
        f"- DOI: {meta['doi']}  |  Landing page: {meta['landing_page']}",
        f"- License: {meta['license']}",
        f"- Access date: {meta['access_date']}",
        f"- Downloaded from: **{used}** ({meta.get('url_used_address')})",
        f"- SHA-256: `{meta['sha256_actual']}` (matches expected: {meta['sha256_verified']}); size {meta['size_bytes']:,} bytes",
        "- Download attempts: " + ("; ".join(f"{a['source']} -> {a['outcome']} (HTTP {a['http_status']}, {a['bytes_received']:,} bytes)"
                                           for a in meta.get("download_attempts", [])) or "none (existing verified file reused)"),
        "",
        "## 2. Validation of the raw file",
        "",
        f"{raw_report['rows']:,} rows x {raw_report['columns']} columns. "
        f"Errors: {raw_report['n_errors']}, warnings: {raw_report['n_warnings']}.",
        "",
        checks.to_markdown(index=False),
        "",
    ]
    obs = raw_report.get("observations")
    if obs:
        lines += [f"Observation: the columns {', '.join(obs['na_columns'])} contain the token 'na' in "
                  f"{obs['na_rows']:,} rows; the rows are identical across these columns: "
                  f"{obs['na_rows_identical_across_columns']}.", ""]
    lines += [
        "## 3. Missing values and placeholders",
        "",
        f"Before cleaning, {summary['missing_like_cells_raw']['total']:,} cells were blank "
        f"({summary['missing_like_cells_raw']['blank']:,}), 'na' ({summary['missing_like_cells_raw']['na_token']:,}) "
        f"or 'Unknown' ({summary['missing_like_cells_raw']['unknown']:,}). After cleaning they are all stored as missing: "
        f"{summary['missing_cells_after_cleaning']:,} cells in {summary['columns_with_missing_after_cleaning']} columns"
        + (f" (including {summary['cells_set_to_missing_by_text_repair']:,} cells whose corrupted text could not be recovered)"
           if summary["cells_set_to_missing_by_text_repair"] else "")
        + f". {summary['rows_with_any_missing_after_cleaning']:,} of {summary['rows_clean']:,} rows "
        f"({summary['pct_rows_with_any_missing_after_cleaning']}%) have at least one missing value, so dropping rows "
        "with missing values would throw away almost the whole dataset. That is why no row is dropped for a missing feature.",
        "",
        top_missing.to_markdown(index=False),
        "",
        "## 4. Cleaning log",
        "",
        log_df.to_markdown(index=False),
        "",
        "## 5. Result",
        "",
        f"- Rows: {summary['rows_raw']:,} raw -> {summary['rows_clean']:,} clean ({summary['rows_dropped']} dropped).",
        f"- Target `{summary['target']}`: " + ", ".join(f"{k} {v:,}" for k, v in summary["target_distribution_clean"].items()),
        f"- Contract check for later stages: {'passed' if clean_report['passed'] else 'FAILED - ' + '; '.join(clean_report['problems'])}",
        "",
        "## 6. Decisions worth remembering",
        "",
        "- Original column names are kept (including the source's spelling mistakes such as `Road_allignment`) so each column can be traced to the Mendeley file.",
        "- No row was dropped for missing features. Missing values are left for the preprocessing stage (stage 3), where imputation or a 'Missing' category is fitted on the training split only.",
        "- `Casualty_severity` holds codes 1, 2, 3 whose meaning is not documented in the dataset; they stay as text categories.",
        "- The casualty-related columns are only known after a crash; stage 3 must decide whether they are allowed as predictors.",
        "",
    ]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 6. Orchestration
# ---------------------------------------------------------------------------
def run(cfg: dict | None = None, root: Path | None = None, force_download: bool = False,
        fetch: Callable = fetch_url) -> dict:
    cfg = cfg or load_config()
    tables = resolve_path(cfg["paths"]["tables_dir"], root)
    reports = resolve_path(cfg["paths"]["reports_dir"], root)
    clean_path = resolve_path(cfg["paths"]["clean_csv"], root)

    meta = download_raw(cfg, root, force=force_download, fetch=fetch)
    raw = read_raw(resolve_path(cfg["paths"]["raw_csv"], root))
    raw_report = validate_raw(raw, cfg, meta)
    if not raw_report["passed"]:
        write_json(tables / "validation_report.json", {"raw_validation": raw_report})
        raise SystemExit("Raw validation failed; see reports/tables/validation_report.json")

    clean_df, log = clean(raw, cfg)
    n_dup = next(e["cells_affected"] for e in log if e["action"] == "drop exact duplicate rows")
    clean_report = validate_clean(clean_df, cfg, len(raw), n_dup if cfg["cleaning"]["drop_exact_duplicates"] else 0)

    clean_path.parent.mkdir(parents=True, exist_ok=True)
    clean_df.to_csv(clean_path, index=False, encoding="utf-8")
    reloaded = load_clean_data(cfg, clean_path)
    try:
        pd.testing.assert_frame_equal(clean_df, reloaded, check_dtype=False)
        round_trip_ok = True
    except AssertionError:
        round_trip_ok = False
    clean_report["round_trip_csv_ok"] = round_trip_ok
    if not round_trip_ok:
        clean_report["passed"] = False
        clean_report["problems"].append("cleaned CSV does not reload to the same dataframe")

    profile = profile_quality(raw, clean_df, cfg)
    summary = build_summary(raw, clean_df, profile, log, cfg)

    tables.mkdir(parents=True, exist_ok=True)
    write_json(tables / "validation_report.json", {"raw_validation": raw_report, "clean_validation": clean_report})
    profile.to_csv(tables / "data_quality_profile.csv", index=False)
    pd.DataFrame(log).to_csv(tables / "cleaning_log.csv", index=False)
    write_json(tables / "cleaning_summary.json", summary)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "data_quality_report.md").write_text(
        render_markdown_report(meta, raw_report, clean_report, profile, log, summary), encoding="utf-8")

    if not clean_report["passed"]:
        raise SystemExit("Clean-data contract failed: " + "; ".join(clean_report["problems"]))
    return {"meta": meta, "raw_report": raw_report, "clean_report": clean_report, "summary": summary}


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Stage 1: download, validate, profile and clean the RTA dataset.")
    parser.add_argument("--force-download", action="store_true", help="download again even if a verified raw file exists")
    args = parser.parse_args(argv)
    result = run(force_download=args.force_download)
    s, m = result["summary"], result["meta"]
    print(f"Downloaded from: {m['url_used']} | SHA-256 verified: {m['sha256_verified']} | access date {m['access_date']}")
    print(f"Raw validation: {result['raw_report']['n_errors']} errors, {result['raw_report']['n_warnings']} warnings")
    print(f"Rows {s['rows_raw']} -> {s['rows_clean']}; columns {s['columns']}; "
          f"missing cells after cleaning {s['missing_cells_after_cleaning']}")
    print(f"Target distribution: {s['target_distribution_clean']}")
    print("Clean-data contract:", "passed" if result["clean_report"]["passed"] else "FAILED")


if __name__ == "__main__":
    main()
