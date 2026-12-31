# Stage 2 guide: Exploratory data analysis and visualization

**Owner:** Bethlehem Derbie (ugr/30293/15) | **Day 1, Friday 2027-01-01**
**Code:** `src/eda.py` | **Tests:** `tests/test_eda.py`
**Report section you own:** Section 9 (Exploratory Data Analysis)

Every number below came from running the stage on the real, cleaned dataset (12,316 rows). Your own run regenerates all of them; if something differs, trust your output files and tell Amanuel.

---

## 1. What this stage does, in plain words

EDA answers the question "what does this data look like, and what should the modelling stages be careful about?" before any model is built. Our code:

1. Loads Betty's cleaned file and **refuses to continue** if it does not match the agreed contract (`check_clean_contract`).
2. Describes the **target** (class balance), the **count features**, **time** (hour and weekday), and **missing values** (how much, where, and which columns are missing together).
3. Shows how the **serious-or-fatal rate** changes across categories of each feature.
4. Measures **association** between categorical variables (Cramér's V), with the target and with each other.
5. Writes every chart as a PNG, every number behind it as a CSV, and a findings file generated from those same CSV numbers, so text, tables and charts cannot disagree.

It does **not** modify the data. The only derived column is `Hour_of_day`, built from `Time` inside this stage for analysis only. Feature engineering belongs to Amanuel's stage.

## 2. Inputs and outputs

| | File |
|---|---|
| Input | `data/interim/rta_clean.csv` (made by Betty's stage; **not committed**) and `configs/config.yaml` |
| Output figures | `reports/figures/eda_01_class_balance.png` ... `eda_12_casualty_severity_vs_target.png` (12 files, 1.4 MB in total) |
| Output tables | `reports/tables/eda_*.csv` (10 files, listed below) |
| Output text | `reports/eda_findings.md` |

Tables: `eda_class_balance`, `eda_missingness_summary`, `eda_missingness_cooccurrence`, `eda_missingness_vs_severity`, `eda_numeric_summary`, `eda_severity_rates_by_category` (all 245 categories with their n), `eda_association_with_target`, `eda_cramers_v_matrix`, `eda_hour_of_day`, `eda_casualty_severity_crosstab`.

## 3. How to run it

You need Betty's cleaned file first (see `PUSH_STEPS.md`, step 6, for the three ways to get it). Then, from the repository root:

```powershell
.venv\Scripts\python.exe -m src.eda                    # about 15 seconds
.venv\Scripts\python.exe -m pytest tests/test_eda.py -q
```

Expected last line: `EDA done on 12,316 rows: 12 figures, findings at ...eda_findings.md`.

## 4. The figures: what each one shows (paths are relative to the repository)

| File | What it shows | Real result |
|---|---|---|
| `reports/figures/eda_01_class_balance.png` | Number and share of each severity class | Slight 10,415 (84.6%), Serious 1,743 (14.2%), Fatal 158 (1.3%) |
| `reports/figures/eda_02_missingness_by_column.png` | % of rows missing, per column | 24 of 32 columns have missing values; `Service_year_of_vehicle` 55.3%, the four casualty columns 36.1% each |
| `reports/figures/eda_03_missingness_cooccurrence.png` | Which columns are missing together (correlation of "is missing" flags) | The four casualty columns are missing together (r = 1.00); `Educational_level`, `Vehicle_driver_relation` and `Driving_experience` move together (r = 0.65-0.69); `Work_of_casuality` and `Fitness_of_casuality` (r = 0.81) |
| `reports/figures/eda_04_count_features.png` | Crashes and serious-or-fatal rate by number of vehicles and of casualties | Most crashes involve 2 vehicles (8,340) and 1 casualty (8,397); small groups (n < 30) are drawn as open markers and not joined by the line |
| `reports/figures/eda_05_hour_of_day.png` | Crashes and serious-or-fatal rate for each hour | Busiest hour 17:00-17:59 (1,228 crashes); the fewest crashes occur at hour 05 (76) |
| `reports/figures/eda_06_day_of_week.png` | Same for each weekday | Friday has the most crashes (2,041); the rate ranges from 12.8% (Monday) to 16.9% (Saturday) |
| `reports/figures/eda_07_severity_rate_by_cause.png` | Serious-or-fatal rate for each cause of accident | Highest: Overspeed 26.2% (n=61), Overloading 20.3% (n=59), Driving to the left 20.1% (n=284); lowest: Turnover 10.3% (n=78). 3 causes with n < 30 are not drawn |
| `reports/figures/eda_08_severity_rate_collision_vehicle.png` | Rate by collision type and by vehicle type | Collision with pedestrians 18.2% (n=896) vs vehicle-with-vehicle 14.9% (n=8,774); Special vehicle 21.4% (n=84), Lorry (11-40Q) 19.6% (n=541) |
| `reports/figures/eda_09_severity_rate_driver_road_conditions.png` | Rate by area, weather, driving experience, driver age, light and road surface | Darkness with no lighting 28.1% (n=192) vs daylight 14.9% (n=8,798); drivers under 18 21.9% (n=825); snow on the road 5.7% (n=70) |
| `reports/figures/eda_10_association_with_target.png` | Strength of association of every feature with `Accident_severity` | Highest V: `Number_of_casualties` 0.118, `Number_of_vehicles_involved` 0.112, `Hour_of_day` 0.073 |
| `reports/figures/eda_11_cramers_v_matrix.png` | Association between all pairs of variables | Strongest pairs are inside the casualty block (`Sex_of_casualty` x `Casualty_class` 0.751) and `Weather_conditions` x `Road_surface_conditions` 0.526 |
| `reports/figures/eda_12_casualty_severity_vs_target.png` | Casualty_severity code against accident class | The codes 1, 2, 3 do **not** line up with the accident classes (see section 6) |

The overall serious-or-fatal rate (Serious + Fatal out of all crashes) is 15.4% (1,901 of 12,316). It is drawn as the dashed line in the rate charts.

## 5. Decisions and why

| # | Decision | Why |
|---|---|---|
| 1 | Load with `load_clean_data()` and run `check_clean_contract()` first | A wrong file (or a stage-1 change) fails immediately with a clear message instead of producing wrong charts. |
| 2 | Treat missing values as their own category `Missing` in association and rate tables | We drop no rows; missingness itself can carry information (for example `Age_band_of_driver` is missing in 13.15% of slight crashes but 3.80% of fatal ones). |
| 3 | Describe severity by the **serious-or-fatal rate** | One simple number per category that is easy to read; the full per-class counts are in `eda_severity_rates_by_category.csv`. |
| 4 | Categories with fewer than 30 crashes are listed in the tables but **not drawn**; each chart says how many were left out | Rates from tiny groups jump around (0 of 7 is 0%, but means almost nothing). 23 of 245 categories are below 30. |
| 5 | **Cramér's V** for association, bias-corrected (Bergsma 2013) | Pearson correlation needs numbers; our variables are categories. Plain V is inflated for tables with many sparse cells, which is common here. |
| 6 | Report V (effect size) and not only p-values | With 12,316 rows even tiny effects get small p-values. |
| 7 | Derive `Hour_of_day` from `Time` for analysis only | `Time` has 1,074 distinct values, which is unreadable; the hour is a natural summary. It is not saved back into the data. |
| 8 | Mark the casualty-related columns (list in `configs/config.yaml`) in orange in Figure 10 | They describe injured people and are only known after a crash, so they may leak the outcome. Whether to use them is Amanuel's decision in stage 3. |
| 9 | One-hue blue ramp for the three ordered classes; no dual axes; direct value labels; open markers for small groups | Readable for colour-blind readers (the palette was checked with a validation script) and honest about uncertainty. |
| 10 | Generate the findings text from the tables | The numbers in the findings can never drift from the charts and tables. |

## 6. Draft notes for Section 9 (Exploratory Data Analysis)

Suggested subsections. Put the numbers in your own words and keep the figure paths for the report builder.

**9.1 Class balance (Figure 9.1 = `eda_01`).** Three ordered classes: Slight 10,415 (84.56%), Serious 1,743 (14.15%), Fatal 158 (1.28%). The largest class is 65.9 times the smallest. A model that always predicts "Slight Injury" would be right 84.6% of the time, so **accuracy is not a suitable main metric**; use macro-F1 and per-class recall. With the proposed 15%/15% split, the validation and test sets would each hold only about 24 fatal crashes, so fatal-class scores will be noisy.

**9.2 Missing values (Figures `eda_02`, `eda_03`).** 24 of 32 columns have missing values (43,313 missing cells; 11,388 of 12,316 rows, i.e. 92.5%, have at least one). Four casualty columns are missing together in the same 4,443 rows (36.08%), which looks like "no casualty record" and not four independent gaps. Educational level, driver relation and driving experience tend to be missing together (r = 0.65-0.69). Missingness is slightly related to severity: the clearest case is `Age_band_of_driver` (missing in 13.15% of slight, 9.87% of serious and 3.80% of fatal crashes), so a "was missing" indicator may help models.

**9.3 Count features and time (Figures `eda_04`, `eda_05`, `eda_06`).** Typical crash: 2 vehicles (8,340 of 12,316) and 1 casualty (8,397). The serious-or-fatal rate for single-vehicle crashes is 28.2% (n=1,996) against 12.8% for two-vehicle crashes (n=8,340). By hour, the rate is highest at hour 03 (33.3%, n=84) and lowest at hour 10 (10.4%, n=500); among the late-evening hours, 20:00 (20.0%, n=604), 22:00 (20.9%, n=402) and 23:00 (25.4%, n=209) are above average while 21:00 is close to it (15.5%, n=401). By weekday the rate runs from 12.8% (Monday) to 16.9% (Saturday). Say clearly that hourly groups are small at night, so those peaks are uncertain.

**9.4 Severity rate by category (Figures `eda_07`, `eda_08`, `eda_09`).** Describe the highest and lowest groups with their n (see the table in section 4 above) and the overall rate of 15.4%. Examples with decent sample sizes: darkness with no lighting 28.1% (n=192); drivers under 18 21.9% (n=825); collisions with pedestrians 18.2% (n=896); Lorry (11-40Q) 19.6% (n=541). Remind the reader that these are descriptive rates, not causes.

**9.5 Associations (Figures `eda_10`, `eda_11`, `eda_12`).** The association with the target is weak for every feature: the maximum bias-corrected Cramér's V is 0.118; only 2 of the 31 features reach 0.1; 11 features have V = 0 (not distinguishable from chance); only 10 of 31 have a chi-square p-value below 0.05. **This is the most important finding: we should expect modest model performance and should say so honestly.** The strongest feature, `Number_of_casualties`, is a casualty-related field known only after a crash. Among features themselves, the strongest links are inside the casualty block (V up to 0.751) and between weather and road surface (0.526). `Casualty_severity` codes 1/2/3 show 88.5%/86.0%/84.1% slight crashes (n = 26/771/7,076), so they do not mirror the accident class and their meaning stays undocumented. For 11 of 31 features, more than 20% of cells in the chi-square table have an expected count below 5, so those tests are only approximate.

**9.6 Implications for later stages** (state as "recommendations"): handle imbalance (class weights or resampling inside training folds); fit imputation or a `Missing` category on training data only; decide on the casualty-related columns (leakage review); derive hour of day from `Time`; high-cardinality columns need careful encoding (counting `Missing` as a category: `Cause_of_accident` 20, `Type_of_vehicle` 18, `Vehicle_movement` 13, `Area_accident_occured` 12, `Type_of_collision` 10, `Road_allignment` 10).

Suggested captions: *Figure 9.1 Class balance of Accident_severity. Figure 9.2 Percentage of missing values by column. Figure 9.3 Co-occurrence of missing values. Figure 9.4 Distribution of count features and severity rate. Figure 9.5 Crashes and severity rate by hour of day. ... Table 9.1 Class distribution. Table 9.2 Columns with the most missing values. Table 9.3 Features ranked by association with the target.* Tables can be built from `reports/tables/eda_class_balance.csv`, `eda_missingness_summary.csv` and `eda_association_with_target.csv`.

## 7. Questions an instructor might ask (with answers)

1. **Why Cramér's V and not correlation?** Pearson correlation is for numeric variables. Almost all of ours are categories, and Cramér's V (0 = no association, 1 = perfect) works on any two categorical variables.
2. **What does V = 0.118 mean?** A weak association. No single feature separates the three classes well; a model has to combine many weak signals.
3. **Why "bias-corrected"?** Ordinary V is pushed upward when tables have many categories and few observations per cell, as in many of our columns. The correction removes that inflation; values that would be pure noise become 0.
4. **Why is accuracy a bad metric here?** The majority class is 84.6% of the data, so a useless model that always says "Slight Injury" already scores 84.6%.
5. **Is the 33% serious-or-fatal rate at 3 a.m. a real effect?** We cannot be sure: that hour has only 84 crashes. We did not compute confidence intervals, so we only describe it and point out the small n.
6. **Do the charts show what causes severe crashes?** No. They are descriptive. For example, darkness with no lighting also differs in road type, speed and traffic.
7. **Why do some features have V = 0?** The bias correction clips negative estimates at zero; it means "not distinguishable from chance", not "proven independent".
8. **Why did you not drop the rows with missing data?** 92.5% of rows have at least one missing value, and missingness itself relates to severity for some columns.
9. **Why is `Number_of_casualties` flagged?** It is the strongest feature but is only known after the crash, so it may not be allowed as a predictor in a real early-warning use. That decision is in stage 3.
10. **How do you know your charts are accurate?** Every chart is drawn from a saved CSV; the tests check the statistics on tiny tables with known answers; and the findings text is generated from the same tables.

## 8. Checklist for repeating this stage on the next project

- [ ] Load the cleaned data through the shared loader and check the data contract first.
- [ ] Start with the **target**: counts, percentages, imbalance ratio, and the accuracy of a "predict the majority" model.
- [ ] Missing values: per column, co-occurrence between columns, and relation to the target.
- [ ] Distributions of every numeric feature; category counts of every categorical feature.
- [ ] Time features: derive hour, weekday or month and look at both counts and target rates.
- [ ] Target rate by category, with sample sizes shown and tiny groups flagged.
- [ ] Association with the target and between features (correlation for numeric pairs, Cramér's V for categories).
- [ ] Flag possible leakage columns (known only after the outcome).
- [ ] Save each chart together with the table behind it; generate the findings from the tables.
- [ ] Look at every figure yourself (overlaps, unreadable labels, misleading lines).
- [ ] Write tests on small tables with known answers, and one test on the real file.
- [ ] End with a short list of recommendations for the feature and modelling stages.
