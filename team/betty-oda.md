# Stage 1 guide: Data acquisition, validation and cleaning

**Owner:** Betty Oda (ugr/30298/15) | **Day 1, Friday 2027-01-01**
**Code:** `src/data_acquisition.py` | **Tests:** `tests/test_data_acquisition.py`
**Report sections you own:** Section 8 (Dataset Description) and the *cleaning* part of Section 10 (Data Cleaning & Preprocessing)

Every number in this guide came from running the stage on the real dataset. If you re-run the stage and a number differs, trust your new output (`reports/data_quality_report.md`) and tell Amanuel.

---

## 1. What this stage does, in plain words

Think of this stage as the "front door" of the project. Nothing else can start until the data is trustworthy.

1. **Download** the raw file from Mendeley Data and prove it is the right file (SHA-256 checksum).
2. **Validate** it: right number of rows and columns, right names, valid times, valid numbers, valid target labels, duplicates.
3. **Profile** it: where are the blanks, the "Unknown" and "na" values, the stray spaces, the damaged text?
4. **Clean** it with written, justified rules. We fix what is clearly broken and we never invent information.
5. **Save** the cleaned file and the reports that show exactly what was done and how many cells it touched.

What this stage does **not** do: encoding, scaling, imputing numbers, or splitting into train/validation/test. That is Amanuel's stage (Day 2). Mixing these up causes data leakage.

## 2. Inputs and outputs (the "handshake" with the next stages)

| | File | Notes |
|---|---|---|
| Input | `configs/config.yaml` | URLs, expected checksum, schema, cleaning rules |
| Output | `data/raw/RTA_Dataset.csv` | raw file, checksum verified (**not committed**) |
| Output | `data/raw/source_metadata.json` | URLs, which URL worked, access date, license, checksum (committed) |
| Output | `data/interim/rta_clean.csv` | **the file Bethlehem and Amanuel read** (**not committed**) |
| Output | `reports/tables/validation_report.json` | every check with real counts |
| Output | `reports/tables/data_quality_profile.csv` | one row per column |
| Output | `reports/tables/cleaning_log.csv` | every cleaning action with the number of cells changed |
| Output | `reports/tables/cleaning_summary.json` | totals for the report |
| Output | `reports/data_quality_report.md` | readable summary of all of the above |

**The contract with later stages.** `rta_clean.csv` always has the same 32 columns in the same order as `configs/config.yaml`; the target `Accident_severity` has no missing values and only the labels `Slight Injury`, `Serious Injury`, `Fatal Injury`; the two count columns are integers; every other column is text; missing values are empty cells; no `Unknown`/`na`/blank placeholder remains; no stray spaces. The function `check_clean_contract` in `src/utils.py` checks all of this, and Bethlehem's code runs it before doing anything. Always load the file with `load_clean_data()` from `src/utils.py` (not a bare `pd.read_csv`), otherwise a code such as `3` in `Casualty_severity` turns into `3.0`.

## 3. How to run it

From the repository root, in PowerShell:

```powershell
.venv\Scripts\python.exe -m src.data_acquisition          # runs the whole stage
.venv\Scripts\python.exe -m src.data_acquisition --force-download   # download again even if the file exists
.venv\Scripts\python.exe -m pytest tests/test_data_acquisition.py -q  # the stage's tests
```

If the verified raw file already exists, the script does not download again (it re-checks the checksum and reuses `source_metadata.json`). Expected last lines of the output (your access date will differ, and the URL used may be `mirror`):

```
Downloaded from: official | SHA-256 verified: True | access date <date>
Raw validation: 0 errors, 6 warnings
Rows 12316 -> 12316; columns 32; missing cells after cleaning 43313
Target distribution: {'Slight Injury': 10415, 'Serious Injury': 1743, 'Fatal Injury': 158}
Clean-data contract: passed
```

## 4. Decisions and why (this is the heart of your section)

The *rules* below are written as data in `configs/config.yaml` (sections `dataset`, `schema`, `cleaning`); the *code* that applies them is `src/data_acquisition.py`. The config file is already in the repository (it is part of the scaffold) because later stages read the same schema. If you want to change a rule, edit the config, re-run the stage and tell Amanuel in your pull request.

| # | Decision | Why |
|---|---|---|
| 1 | Try the official Mendeley URL first, then a GitHub mirror, and accept a file **only if its SHA-256 matches** | The official download is sometimes blocked: on Dec 31 one scripted request got HTTP 200 but only 1,181 bytes (not the CSV); a later request got the full file. A status code of 200 is not proof. The checksum is. The mirror was verified byte-for-byte identical (same SHA-256). |
| 2 | Record both URLs, the one used, the access date, the license and the checksum in `source_metadata.json` | Reproducibility and proper attribution (CC BY 4.0). |
| 3 | Read every column as text first | Prevents pandas from silently turning codes into numbers or `NA`-like strings into missing values before we have looked. |
| 4 | **Keep the original column names**, even the misspelt ones (`Road_allignment`, `Area_accident_occured`, `Work_of_casuality`) | Every column stays traceable to the Mendeley file. Renaming adds risk and no value. |
| 5 | Trim and collapse whitespace (2,376 cells in 2 columns) | `' Church areas'` and `'Church areas'` would be two categories. It also merged `'  Recreational areas'` (327) with `'Recreational areas'` (1) into one category of 328. |
| 6 | Repair `statioNot a Pedestrianry` to `stationary` (468 cells) | Someone ran a find-and-replace of `na` with `Not a Pedestrian` over the whole file and damaged the word "stationary". The fix reverses exactly that. |
| 7 | Repair `NormalNormal` to `Normal` (19 cells) | The same label written twice with no separator. |
| 8 | Set `Rural village areasOffice areas` to **missing** (20 cells) | Two different categories glued together. We cannot know which one was meant, so we do not guess. |
| 9 | Replace `?` between two digits with `-` (3,259 cells, e.g. `Lorry (41?100Q)` to `Lorry (41-100Q)`) | The file contains only plain ASCII characters, so a range dash was lost before publication. Only a `?` between two digits is touched. |
| 10 | Standardise `other` to `Other` in `Lanes_or_Medians` (1,660 cells) | Every other column writes it `Other`. Capitalisation only. |
| 11 | Turn bare numeric codes in text columns into `Code 5` / `Code 7` (356 cells: `Defect_of_vehicle` 112, `Age_band_of_casualty` 244) | Their meaning is not documented. Labelling them keeps the information without letting anyone treat them as numbers. We do not invent a meaning. |
| 12 | Turn blank, `Unknown` and `na` into one **missing** value (43,293 cells) | They all mean "no information". One representation is easier to count and handle. The blank/unknown/na split is preserved in `data_quality_profile.csv`. |
| 13 | **Drop no rows for missing features** | 11,388 of 12,316 rows (92.47%) have at least one missing value. Dropping them would delete almost the whole dataset. Imputation is fitted later, on the training split only. |
| 14 | `Casualty_severity` codes 1, 2, 3 stay as text | Their meaning is not documented (see Bethlehem's finding: they do not line up with the accident classes). |
| 15 | Standardise `Fatal injury` to `Fatal Injury` (158 cells) | Consistent capitalisation of the three class names. The classes themselves do not change. |
| 16 | Remove exact duplicate rows (**0 found**) | Identical rows are most likely the same record entered twice. None exist, even after normalising case and spaces. |
| 17 | Stop with an error if the target is ever missing or a placeholder | A silently dropped label would corrupt every later result. |

## 5. Real dataset facts (verified by the run)

* **Source:** Road Traffic Accident Dataset of Addis Ababa City, Tarikwa Tesfa Bedane, Mendeley Data, version 2 (published 2024-03-12), DOI 10.17632/xytv86278f.2, license **CC BY 4.0**. Police records from Addis Ababa sub-cities, 2017-2020, with sensitive information removed (as stated on the Mendeley page).
* **File:** `RTA Dataset.csv`, 4,302,433 bytes, SHA-256 `975716a9e7014e5f49eaca3cf7ba282f3fa7a36db3a30fca79d7cb42e06df053`, plain ASCII, CRLF line endings.
* **Size:** 12,316 rows, 32 columns. No exact duplicate rows.
* **Column types:** 1 target, 1 time (`Time`, `HH:MM:SS`, 1,074 distinct values, hours 0-23, 0 unparseable), 2 counts (`Number_of_vehicles_involved` 1-7, `Number_of_casualties` 1-8), 28 categorical columns (2 to 19 categories each after cleaning; 4 columns have 10 or more). There is **no date column**, only `Day_of_week`.
* **Target `Accident_severity`:** Slight Injury 10,415 (84.56%), Serious Injury 1,743 (14.15%), Fatal Injury 158 (1.28%).
* **Missing-like cells before cleaning:** 43,293 = 20,057 blank + 17,772 `na` + 5,464 `Unknown`. After cleaning: 43,313 missing cells (the extra 20 are the glued values in decision 8), in 24 of 32 columns.
* **Biggest gaps:** `Service_year_of_vehicle` 55.30%; `Casualty_class`, `Sex_of_casualty`, `Age_band_of_casualty`, `Casualty_severity` 36.08% each (4,443 rows); `Defect_of_vehicle` 35.95%; `Work_of_casuality` 26.12%; `Fitness_of_casuality` 21.39%; `Age_band_of_driver` 12.57%.
* **A pattern worth noticing:** the four casualty columns above are `na` in *exactly the same* 4,443 rows (checked in code). It looks like "no casualty record", not four separate gaps.
* **Validation result:** 0 errors, 6 warnings. Every warning was a problem that the cleaning fixes: whitespace (2,376 cells), whitespace variants (1 category), numeric codes (356), damaged text (468), glued categories (39 = 19 + 20), `?` ranges (3,259). After cleaning, the post-clean check finds none of them, and the cleaned CSV reloads to an identical table.

## 6. Draft notes for your report sections

### Section 8: Dataset Description (use as a skeleton, put it in your own words)

* **Source and collection:** Mendeley Data, DOI above. Records come from Addis Ababa sub-city police files for 2017-2020; sensitive information was removed before publication. We access the file by script, verify its SHA-256 checksum, and record the access date and the URL used.
* **Format and size:** one CSV file, 4.3 MB, 12,316 rows x 32 columns.
* **Schema:** group the 32 columns in a table:

| Group | Columns |
|---|---|
| Time | `Time`, `Day_of_week` |
| Driver | `Age_band_of_driver`, `Sex_of_driver`, `Educational_level`, `Vehicle_driver_relation`, `Driving_experience` |
| Vehicle | `Type_of_vehicle`, `Owner_of_vehicle`, `Service_year_of_vehicle`, `Defect_of_vehicle`, `Vehicle_movement` |
| Road and environment | `Area_accident_occured`, `Lanes_or_Medians`, `Road_allignment`, `Types_of_Junction`, `Road_surface_type`, `Road_surface_conditions`, `Light_conditions`, `Weather_conditions` |
| Crash | `Type_of_collision`, `Number_of_vehicles_involved`, `Number_of_casualties`, `Cause_of_accident` |
| Casualty | `Casualty_class`, `Sex_of_casualty`, `Age_band_of_casualty`, `Casualty_severity`, `Work_of_casuality`, `Fitness_of_casuality`, `Pedestrian_movement` |
| Target | `Accident_severity` |

* **Target definition:** `Accident_severity` has three ordered classes (Slight, Serious, Fatal). Give the class distribution above and say that it is strongly imbalanced (the largest class is 65.9 times the smallest).
* **Licensing:** CC BY 4.0, so reuse is allowed with attribution. We still do not commit the data files; the script downloads them.
* **Privacy and ethics:** the dataset contains no names or identifiers (the publisher removed sensitive information), but it describes real people (drivers' age band and sex, casualties' sex, age band and occupation). Results must not be used to judge individuals; discuss fairness if sex or age are used as predictors.
* **Known limitations:** police-reported crashes only (unreported crashes are missing, so there is reporting bias); only 2017-2020 and only Addis Ababa; no date column; heavy missingness; undocumented codes (`Casualty_severity` 1/2/3, `Defect_of_vehicle` 5/7, casualty age band `5`); the file shows traces of past manual editing (the damaged "stationary", the glued categories); strong class imbalance; misspelt column names.

### Section 10: the cleaning part

Use the table in section 4 of this guide (it is already phrased as decision plus reason), the numbers in section 5, and state the leakage rule: *cleaning uses only fixed text rules, nothing learned from labels, and no statistic is carried into the models; imputation, encoding and scaling are fitted on the training split only in stage 3.* One honest detail: the "merge case variants" step uses the most frequent spelling in a column, which is a statistic over all rows; on this dataset it changed 0 cells, so it has no effect.

Useful figure/table sources: `reports/tables/cleaning_log.csv` (Table: cleaning actions), `reports/tables/data_quality_profile.csv` (Table: missingness before and after).

## 7. Questions an instructor might ask (with answers)

1. **Why did you not just use the `cleaned.csv` that comes with the dataset?** We have not verified how that file was produced. Our script gives a reproducible, logged cleaning process that we can defend line by line.
2. **Why is a checksum needed? You already have HTTP 200.** On Dec 31 the official server answered HTTP 200 with a 1,181-byte page that was not the CSV. Only the checksum proves we have the right file.
3. **Why did you convert `Unknown` to missing? Is "unknown" not information?** It means the value was not recorded. Treating all "not recorded" forms alike avoids splitting one idea into three categories. The original counts are kept in the profile table, and stage 3 can still add a "was missing" indicator if it helps the model.
4. **Why did you not delete rows with missing values?** 92.47% of rows have at least one. We would lose almost everything, and rows with missing fields are not random (for example, `Age_band_of_driver` is missing in 13.15% of slight crashes but only 3.80% of fatal ones; see `reports/tables/eda_missingness_vs_severity.csv` from Bethlehem's stage).
5. **Why label `5` as `Code 5` instead of guessing?** We do not know what it means. Guessing would add false information; labelling it as a code keeps it honest.
6. **How do you know your cleaning does not leak information from the test set?** The rules are fixed text repairs and standard missing-value markers, applied identically to every row, independent of the target. The only data-dependent step (case merge) changed nothing. Splitting happens after cleaning but all learned preprocessing is fitted on training data only (stage 3).
7. **What if the official URL is down?** The script falls back to the mirror and still checks the checksum. If neither gives the expected file, it stops with an error and writes nothing.
8. **Warnings in validation: is the data bad?** Warnings describe known, fixable problems; errors (wrong size, wrong columns, invalid target) would stop the pipeline. There were 0 errors.
9. **Why are some column names misspelt?** They are the original names. Renaming would break traceability to the source.
10. **Can we publish this data in a public repository?** The license (CC BY 4.0) allows it with attribution, but we commit only the script and provenance file, which keeps the repository small and the process reproducible.

## 8. Checklist for repeating this stage on the next project

- [ ] Find the dataset's official landing page, license and citation; copy them into the config.
- [ ] Download by script. Record URL, access date, size and **checksum**. Keep a fallback source if one exists.
- [ ] Read everything as text first. Never let the reader guess types.
- [ ] Check shape, column names and order, types, ranges, valid category sets, duplicates, and the target's labels.
- [ ] Profile missing values *and* placeholders (`blank`, `na`, `Unknown`, `?`, `-999`...) per column.
- [ ] Look for whitespace, case variants, doubled or glued strings, odd codes, and encoding damage (`?` or strange characters).
- [ ] Write each cleaning rule as data (config) with a reason; log how many cells each rule changed.
- [ ] Do **not** encode, scale, impute with statistics, or split here.
- [ ] Never drop rows without a justification and a count; check how many rows a "drop missing" rule would remove first.
- [ ] Save a clean file plus a contract check that the next stage runs on load; test the save/reload round trip.
- [ ] Write tests: checksum and fallback logic, each cleaning rule on a tiny table, and one test on the real file.
- [ ] Generate the report tables from the code, never by hand.
