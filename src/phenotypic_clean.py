import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

SENTINELS = {"NA", "N/A", "-999", "-999.0", ""}
MOJIBAKE_FIXES = {
    "Medication Na\ufffdve": "Medication Naive",
    "Not Medication Na\ufffdve": "Not Medication Naive",
}
SUBJECT_FLOAT_RE = re.compile(r"^(\d+)\.0+$")

# Tiny fixture mirroring real-world bugs; safe to commit (no real subject data).
SAMPLE_ROWS = [
    {"subject_id": "101", "site": "NYU", "gender": "Female", "age": "9.5", "qc_anatomical_1": "Pass", "dx": "Typically Developing Children", "med_status": "Medication Naive", "team": "team1", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "102", "site": "NYU", "gender": "Male", "age": "11.2", "qc_anatomical_1": "Questionable", "dx": "ADHD-Combined", "med_status": "Medication Na\ufffdve", "team": "team2", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "103", "site": "KKI", "gender": "Male", "age": "10.1", "qc_anatomical_1": "Pass", "dx": "ADHD-Inattentive", "med_status": "Not Medication Naive", "team": "team 3", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "104", "site": "KKI", "gender": "Female", "age": "-999", "qc_anatomical_1": "-999", "dx": "-999", "med_status": "NA", "team": "team4", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "105", "site": "OHSU", "gender": "Female", "age": "12.0", "qc_anatomical_1": "N/A", "dx": "Typically Developing Children", "med_status": "N/A", "team": "team4 ", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "106", "site": "OHSU", "gender": "Male", "age": "NA", "qc_anatomical_1": "Pass", "dx": "ADHD-Combined", "med_status": "Medication Naive", "team": "team5", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "107", "site": "Pek1", "gender": "Female", "age": "8.7", "qc_anatomical_1": "Pass", "dx": "Typically Developing Children", "med_status": "Not Medication Na\ufffdve", "team": "no team", "secondary_dx": "None", "secondary_dx_": "None"},
    {"subject_id": "107", "site": "Pek1", "gender": "Female", "age": "8.7", "qc_anatomical_1": "Pass", "dx": "Typically Developing Children", "med_status": "Not Medication Na\ufffdve", "team": "no team", "secondary_dx": "None", "secondary_dx_": "None"},
]


def load_rows(csv_path):
    if csv_path is None:
        return [dict(r) for r in SAMPLE_ROWS], list(SAMPLE_ROWS[0].keys())
    with csv_path.open(encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        rows = [dict(r) for r in reader]
    return rows, fieldnames


def is_valid_age(value):
    if value == "":
        return False
    try:
        float(value)
        return True
    except ValueError:
        return False


def clean_rows(rows, fieldnames):
    sentinel_counts = Counter()
    whitespace_counts = Counter()
    mojibake_counts = Counter()
    mojibake_replacements = Counter()
    unresolved_mojibake = Counter()
    subject_normalized = 0

    id_col = "subject" if "subject" in fieldnames else "subject_id" if "subject_id" in fieldnames else None

    for row in rows:
        for col in fieldnames:
            val = row.get(col)
            if val is None:
                val = ""
            stripped = val.strip()
            if stripped != val:
                whitespace_counts[col] += 1
            val = stripped
            if val in SENTINELS:
                sentinel_counts[col] += 1
                val = ""
            if val in MOJIBAKE_FIXES:
                mojibake_counts[col] += 1
                mojibake_replacements[f"{col}:{val}->{MOJIBAKE_FIXES[val]}"] += 1
                val = MOJIBAKE_FIXES[val]
            elif "\ufffd" in val:
                unresolved_mojibake[col] += 1
            row[col] = val
        if id_col:
            sid = row.get(id_col, "")
            m = SUBJECT_FLOAT_RE.match(sid)
            if m:
                row[id_col] = m.group(1)
                subject_normalized += 1

    return {
        "id_col": id_col,
        "sentinel_counts": dict(sentinel_counts),
        "whitespace_counts": dict(whitespace_counts),
        "mojibake_counts": dict(mojibake_counts),
        "mojibake_replacements": dict(mojibake_replacements),
        "unresolved_mojibake": dict(unresolved_mojibake),
        "subject_normalized": subject_normalized,
    }


def analyze_duplicate_like(rows, fieldnames):
    pairs = []
    for i, a in enumerate(fieldnames):
        for b in fieldnames[i + 1:]:
            if a.rstrip("_") == b.rstrip("_"):
                pairs.append((a, b))

    reports = []
    rename_map = {}
    resolved_cols = []

    for a, b in pairs:
        alt = f"{a}_alt" if b == a + "_" else f"{b}_alt"
        existing = set(fieldnames)
        base_alt = alt
        k = 2
        while alt in existing or alt in rename_map.values():
            alt = f"{base_alt}_{k}"
            k += 1
        rename_map[b] = alt

        rn = f"{a}_resolved"
        existing_resolved = {x[2] for x in resolved_cols}
        while rn in existing or rn in existing_resolved:
            rn = f"{rn}_2"
        resolved_cols.append((a, b, rn))

        stats = {
            "a": a, "b": b, "renamed_b": alt, "resolved_col": rn,
            "both_present": 0, "both_different": 0,
            "only_a": 0, "only_b": 0, "both_missing": 0,
        }
        for row in rows:
            va = row.get(a, "")
            vb = row.get(b, "")
            if va and vb:
                stats["both_present"] += 1
                if va != vb:
                    stats["both_different"] += 1
            elif va:
                stats["only_a"] += 1
            elif vb:
                stats["only_b"] += 1
            else:
                stats["both_missing"] += 1
        reports.append(stats)

    return {
        "pairs": pairs,
        "reports": reports,
        "rename_map": rename_map,
        "resolved_cols": resolved_cols,
    }


def dedup_and_cohort(rows, fieldnames, id_col, site_col, qc_col="qc_anatomical_1"):
    exact_seen = set()
    key_seen = set()
    exact_dup = 0
    key_dup = 0
    stage_counts = Counter()
    cross_site = defaultdict(set)

    for row in rows:
        site = row.get(site_col, "") if site_col else ""
        sid = row.get(id_col, "") if id_col else ""
        if site and sid:
            cross_site[sid].add(site)

        exact_key = tuple(row.get(c, "") for c in fieldnames)
        key = (site, sid) if site_col else (sid,)

        if exact_key in exact_seen:
            exact_dup += 1
            row["_exclusion_stage"] = "exact_duplicate"
            stage_counts["exact_duplicate"] += 1
            continue
        exact_seen.add(exact_key)

        if key in key_seen:
            key_dup += 1
            row["_exclusion_stage"] = "duplicate_site_subject"
            stage_counts["duplicate_site_subject"] += 1
            continue
        key_seen.add(key)

        stage = ""
        if id_col and row.get(id_col, "") == "":
            stage = "missing_subject"
        elif qc_col in row and row.get(qc_col, "") != "Pass":
            stage = "qc_not_pass"
        elif "dx" in row and row.get("dx", "") == "":
            stage = "missing_dx"
        elif "gender" in row and row.get("gender", "") == "":
            stage = "missing_gender"
        elif "age" in row and not is_valid_age(row.get("age", "")):
            stage = "invalid_age"

        row["_exclusion_stage"] = stage
        stage_counts[stage] += 1

    cross_site_count = sum(1 for _, sites in cross_site.items() if len(sites) > 1)

    return {
        "exact_dup": exact_dup,
        "key_dup": key_dup,
        "cross_site_subject_collisions": cross_site_count,
        "stage_counts": dict(stage_counts),
    }


def summarize_handedness(rows):
    if not rows or "handedness" not in rows[0]:
        return None
    cat = Counter()
    numeric = 0
    for row in rows:
        v = row.get("handedness", "")
        if v == "":
            continue
        try:
            float(v)
            numeric += 1
        except ValueError:
            cat[v] += 1
    return {
        "numeric_values": numeric,
        "categorical_counts": dict(cat),
        "mixed_type": numeric > 0 and sum(cat.values()) > 0,
    }


def per_site_counts(rows, site_col):
    raw = Counter()
    ready = Counter()
    dx_ready = Counter()
    for r in rows:
        site = r.get(site_col, "") if site_col else ""
        if not site:
            site = "UNKNOWN"
        raw[site] += 1
        if r.get("_exclusion_stage", "") == "":
            ready[site] += 1
            dx_ready[r.get("dx", "")] += 1
    return dict(raw), dict(ready), dict(dx_ready)


def write_outputs(rows, fieldnames, dup_info, out_dir=Path("outputs")):
    out_dir.mkdir(parents=True, exist_ok=True)
    rename_map = dup_info["rename_map"]
    resolved_cols = dup_info["resolved_cols"]

    base_fields = [rename_map.get(c, c) for c in fieldnames]
    resolved_names = [rn for _, _, rn in resolved_cols]
    analysis_fields = base_fields + resolved_names
    audit_fields = analysis_fields + ["_exclusion_stage", "_in_analysis_cohort"]

    def make_out_row(row, include_stage=False):
        out = {}
        for c in fieldnames:
            out[rename_map.get(c, c)] = row.get(c, "")
        for a, b, rn in resolved_cols:
            va = row.get(a, "")
            vb = row.get(b, "")
            out[rn] = va if va else vb
        if include_stage:
            st = row.get("_exclusion_stage", "")
            out["_exclusion_stage"] = st
            out["_in_analysis_cohort"] = "True" if st == "" else "False"
        return out

    with (out_dir / "phenotypic_cleaned_audit.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=audit_fields)
        w.writeheader()
        for row in rows:
            w.writerow(make_out_row(row, include_stage=True))

    with (out_dir / "phenotypic_cleaned.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=analysis_fields)
        w.writeheader()
        for row in rows:
            if row.get("_exclusion_stage", "") == "":
                w.writerow(make_out_row(row, include_stage=False))


if __name__ == "__main__":
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    rows, fieldnames = load_rows(path)

    clean_info = clean_rows(rows, fieldnames)
    id_col = clean_info["id_col"]
    site_col = "Inst" if "Inst" in fieldnames else "site" if "site" in fieldnames else None
    qc_col = "qc_anatomical_1"

    dup_info = analyze_duplicate_like(rows, fieldnames)
    dedup_info = dedup_and_cohort(rows, fieldnames, id_col, site_col, qc_col)

    raw = len(rows)
    exact_dup = dedup_info["exact_dup"]
    key_dup = dedup_info["key_dup"]

    remaining = Counter()
    for row in rows:
        st = row.get("_exclusion_stage", "")
        if st not in ("exact_duplicate", "duplicate_site_subject"):
            remaining[st] += 1

    after_exact = raw - exact_dup
    after_key = after_exact - key_dup
    after_missing_subject = after_key - remaining.get("missing_subject", 0)
    after_qc = after_missing_subject - remaining.get("qc_not_pass", 0)
    after_dx = after_qc - remaining.get("missing_dx", 0)
    after_gender = after_dx - remaining.get("missing_gender", 0)
    after_age = after_gender - remaining.get("invalid_age", 0)
    analysis_ready = remaining.get("", 0)

    funnel = {
        "raw": raw,
        "after_exact_dedup": after_exact,
        "after_key_dedup": after_key,
        "after_missing_subject": after_missing_subject,
        "after_qc_pass": after_qc,
        "after_valid_dx": after_dx,
        "after_valid_gender": after_gender,
        "after_valid_age": after_age,
        "analysis_ready": analysis_ready,
    }

    handedness = summarize_handedness(rows)
    per_site_raw, per_site_ready, dx_ready = per_site_counts(rows, site_col)

    source = str(path) if path else "built-in sample fixture"
    print(f"Source: {source}")
    print("Raw rows:", raw)
    print("Columns:", len(fieldnames))
    print("Subject IDs normalized (float .0 stripped):", clean_info["subject_normalized"])
    print("Whitespace stripped:", clean_info["whitespace_counts"])
    print("Mojibake fixed:", clean_info["mojibake_counts"])
    print("Unresolved mojibake:", clean_info["unresolved_mojibake"])
    print("Sentinel values normalized:", clean_info["sentinel_counts"])
    print("Duplicate-like columns:", dup_info["pairs"])
    for rep in dup_info["reports"]:
        print(
            f"  {rep['a']} vs {rep['b']}: both_present={rep['both_present']}, "
            f"both_different={rep['both_different']}, only_a={rep['only_a']}, "
            f"only_b={rep['only_b']}, both_missing={rep['both_missing']} "
            f"-> renamed {rep['b']} to {rep['renamed_b']}; resolved col {rep['resolved_col']}"
        )
    print("Exact duplicate rows dropped:", exact_dup)
    print("(site, subject) duplicate rows dropped:", key_dup)
    print("Cross-site subject collisions (same subject in >1 site):", dedup_info["cross_site_subject_collisions"])
    print("Funnel:")
    for k, v in funnel.items():
        print(f"  {k}: {v}")
    print("Excluded by stage:", {k: v for k, v in dedup_info["stage_counts"].items() if k != ""})
    print("Per-site raw:", per_site_raw)
    print("Per-site analysis-ready:", per_site_ready)
    if handedness is not None:
        print("Handedness mixed-type check:", handedness)
    print("Outputs: outputs/phenotypic_cleaned.csv, outputs/phenotypic_cleaned_audit.csv, outputs/cleaning_report.json")

    write_outputs(rows, fieldnames, dup_info)

    report = {
        "source": source,
        "raw_rows": raw,
        "columns": len(fieldnames),
        "subject_ids_normalized": clean_info["subject_normalized"],
        "whitespace_stripped": clean_info["whitespace_counts"],
        "mojibake_fixed": clean_info["mojibake_counts"],
        "mojibake_replacements": clean_info["mojibake_replacements"],
        "unresolved_mojibake": clean_info["unresolved_mojibake"],
        "sentinel_values_normalized": clean_info["sentinel_counts"],
        "duplicate_like_columns": dup_info["pairs"],
        "duplicate_like_reports": dup_info["reports"],
        "duplicates": {
            "exact_duplicate_rows_dropped": exact_dup,
            "key": [site_col, id_col] if site_col else [id_col],
            "key_duplicate_rows_dropped": key_dup,
            "cross_site_subject_collisions": dedup_info["cross_site_subject_collisions"],
        },
        "funnel": funnel,
        "excluded_by_stage": {k: v for k, v in dedup_info["stage_counts"].items() if k != ""},
        "per_site_raw": per_site_raw,
        "per_site_analysis_ready": per_site_ready,
        "dx_counts_analysis_ready": dx_ready,
        "handedness_mixed_type_check": handedness,
    }
    with open("outputs/cleaning_report.json", "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2, ensure_ascii=False)