import csv
import sys
from pathlib import Path

SENTINELS = {"NA", "N/A", "-999", ""}

# Tiny fixture mirroring real-world bugs seen in multi-site neuroimaging CSVs
# (e.g., ADHD-200 phenotypic tables) — safe to commit, contains no real data.
SAMPLE_ROWS = [
    {"subject_id": "101", "site": "NYU",  "age": "9.5",  "qc_anatomical_1": "Pass",         "med_status": "Medication Naive",          "team": "team1",   "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "102", "site": "NYU",  "age": "11.2", "qc_anatomical_1": "Questionable", "med_status": "Medication Na\ufffdve",     "team": "team2",   "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "103", "site": "KKI",  "age": "10.1", "qc_anatomical_1": "Pass",         "med_status": "Not Medication Naive",      "team": "team 3",  "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "104", "site": "KKI",  "age": "-999", "qc_anatomical_1": "-999",         "med_status": "NA",                        "team": "team4",   "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "105", "site": "OHSU", "age": "12.0", "qc_anatomical_1": "N/A",          "med_status": "N/A",                       "team": "team4 ",  "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "106", "site": "OHSU", "age": "NA",   "qc_anatomical_1": "Pass",         "med_status": "Medication Naive",          "team": "team5",   "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "107", "site": "Pek1", "age": "8.7",  "qc_anatomical_1": "Pass",         "med_status": "Not Medication Na\ufffdve", "team": "no team", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "107", "site": "Pek1", "age": "8.7",  "qc_anatomical_1": "Pass",         "med_status": "Not Medication Na\ufffdve", "team": "no team", "secondary_dx": "None", "secondary_dx_": "None"},
]


def load_rows(csv_path: Path | None) -> list[dict[str, str]]:
    if csv_path is None:
        return SAMPLE_ROWS
    with csv_path.open(encoding="utf-8", errors="replace", newline="") as f:
        return list(csv.DictReader(f))


def profile_metadata(rows: list[dict[str, str]], id_col: str = "subject_id", qc_col: str = "qc_anatomical_1") -> dict:
    cols = list(rows[0].keys()) if rows else []

    if id_col not in cols and "subject" in cols:
        id_col = "subject"

    seen, duplicate_ids = set(), 0
    for row in rows:
        sid = row.get(id_col, "").strip()
        if sid in seen:
            duplicate_ids += 1
        seen.add(sid)

    sentinels = {}
    mojibake = {}
    whitespace = {}
    for col in cols:
        s_count = sum(1 for r in rows if (r.get(col) or "").strip() in SENTINELS)
        m_count = sum(1 for r in rows if "\ufffd" in (r.get(col) or ""))
        w_count = sum(1 for r in rows if (r.get(col) or "") != (r.get(col) or "").strip())
        if s_count:
            sentinels[col] = s_count
        if m_count:
            mojibake[col] = m_count
        if w_count:
            whitespace[col] = w_count

    duplicate_like_cols = [
        (a, b)
        for i, a in enumerate(cols)
        for b in cols[i + 1 :]
        if a.rstrip("_") == b.rstrip("_")
    ]

    non_pass_qc = (
        sum(1 for r in rows if (r.get(qc_col) or "").strip() != "Pass")
        if qc_col in cols
        else None
    )

    return {
        "total_rows": len(rows),
        "id_column": id_col,
        "duplicate_ids": duplicate_ids,
        "sentinels": sentinels,
        "mojibake": mojibake,
        "whitespace": whitespace,
        "duplicate_like_cols": duplicate_like_cols,
        "non_pass_qc": non_pass_qc,
    }


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    report = profile_metadata(load_rows(path))
    source = str(path) if path else "built-in sample fixture"

    print(f"Source: {source}")
    print("Total rows:", report["total_rows"])
    print(f"Duplicate {report['id_column']} rows:", report["duplicate_ids"])
    print("Sentinel missing values:", report["sentinels"])
    print("Encoding corruption (\\ufffd):", report["mojibake"])
    print("Leading/trailing whitespace:", report["whitespace"])
    print("Duplicate-like columns:", report["duplicate_like_cols"])
    print("Non-Pass qc_anatomical_1 rows:", report["non_pass_qc"])