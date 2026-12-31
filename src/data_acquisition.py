"""Stage 1 - Data acquisition, validation and cleaning.   (PLACEHOLDER)

Owner : Betty Oda (ugr/30298/15)            Planned: Day 1, Fri 2027-01-01

Inputs
    configs/config.yaml        dataset URLs, expected checksum, schema, cleaning rules
    (network access)           official Mendeley URL first, GitHub mirror as fallback

Outputs
    data/raw/RTA_Dataset.csv                 raw file, SHA-256 verified (not committed)
    data/raw/source_metadata.json            URLs, URL used, access date, license, checksum
    data/interim/rta_clean.csv               cleaned dataset (not committed)
    reports/tables/validation_report.json    schema / value checks with real counts
    reports/tables/data_quality_profile.csv  per-column quality profile
    reports/tables/cleaning_log.csv          every cleaning action with rows affected
    reports/data_quality_report.md           human-readable summary

Run
    .venv\\Scripts\\python.exe -m src.data_acquisition

This file is a placeholder. It is replaced by Betty's implementation when her
pull request is merged. Nothing is implemented here.
"""


def main() -> None:
    raise NotImplementedError("Stage 1 (data_acquisition) is not implemented yet. Owner: Betty Oda.")


if __name__ == "__main__":
    main()
