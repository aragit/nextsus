#!/usr/bin/env python3
"""
Tests for MANIFOLD v1.1.2 Controlled Exclusion Release
"""

import hashlib
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

# v1.1.2 candidate directory
CANDIDATE_DIR = ROOT / "deliverables" / "MANIFOLD_V1_1_2_CONTROLLED_EXCLUSION_CANDIDATE"
V1_1_DIR = ROOT / "deliverables" / "drug_dev_interim_v1_1"

EXCLUDED_WS_CODES = {"65755", "65754", "65762"}
EXPECTED_SELECTABLE = 15344 - len(EXCLUDED_WS_CODES)  # 15341
EXPECTED_EXCLUDED = len(EXCLUDED_WS_CODES)  # 3


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture(scope="module")
def candidate_files():
    """Load all candidate release files."""
    files = {}
    for name in [
        "doctor_selectable_catalogue.csv",
        "source_disposition_register.csv",
        "exclusion_register.csv",
        "doctor_search_catalogue_flat.csv",
        "acceptance_results.json",
        "release_manifest.json",
        "release_manifest.sha256",
        "v1_1_linked_views.sql",
        "v1_1_table_link_manifest.csv",
        "release_notes.md",
    ]:
        path = CANDIDATE_DIR / name
        if not path.exists():
            raise FileNotFoundError(f"Missing candidate file: {name}")
        files[name] = path
    return files


def test_required_artifacts_exist(candidate_files):
    """All required artifacts must exist."""
    required = [
        "doctor_selectable_catalogue.csv",
        "source_disposition_register.csv",
        "exclusion_register.csv",
        "doctor_search_catalogue_flat.csv",
        "acceptance_results.json",
        "release_manifest.json",
        "release_manifest.sha256",
        "v1_1_linked_views.sql",
        "v1_1_table_link_manifest.csv",
        "release_notes.md",
    ]
    for name in required:
        assert name in candidate_files, f"Missing required artifact: {name}"


def test_release_manifest_checksums(candidate_files):
    """Verify all file checksums match release manifest."""
    manifest = json.loads(candidate_files["release_manifest.json"].read_text(encoding="utf-8"))
    for name, info in manifest["files"].items():
        path = CANDIDATE_DIR / name
        assert path.stat().st_size == info["bytes"], f"Size mismatch for {name}"
        assert sha256_file(path) == info["sha256"], f"SHA256 mismatch for {name}"

    # Verify detached manifest
    detached = {}
    for line in candidate_files["release_manifest.sha256"].read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        detached[name] = digest
    assert sha256_file(candidate_files["release_manifest.json"]) == detached["release_manifest.json"]


def test_frozen_v1_1_unchanged():
    """Verify frozen v1.1 tables are unchanged from v1.1.1 baseline."""
    # Check key v1.1 files against their v1.1.1 baseline hashes
    v1_1_baseline_hashes = {
        "drug_variants.csv": "2a0034ee989d9aa2f04c8f0b86a345b2d82b477789d3811a5783e970ba20242a",
        "drug_concepts.csv": "69f026bb270cd7cfd02af1b1918f88f943e1d79fadb7ef105e6aff58eed61d4b",
        "drug_concept_ingredients.csv": "d6e89f671031464fa4da830f1b33cfe114a1fe6d9e2c9cc66f696e7d0f8338c5",
        "tamin_code_crosswalk.csv": "b63ead931e6986333a65b027c335108c9c3e44db0157285c6df996d0ea91aca2",
        "concept_id_aliases.csv": "ac3b660612b1c78fbd1c95ccd26e9c63f3a56710f8922aa0531652505a9cb108",
        "deferred_to_hybrid.csv": "a36316f0ac718999eb052cc0563409cdbc44101cfecf34055546e2387a92641c",
    }

    for filename, expected_sha in v1_1_baseline_hashes.items():
        path = V1_1_DIR / filename
        actual_sha = sha256_file(path)
        assert actual_sha == expected_sha, f"Frozen v1.1 file changed: {filename}"


def test_catalogue_counts(candidate_files):
    """Verify catalogue has correct selectable count after exclusions."""
    catalogue = pd.read_csv(candidate_files["doctor_selectable_catalogue.csv"], dtype=str)
    assert len(catalogue) == EXPECTED_SELECTABLE, f"Catalogue has {len(catalogue)} rows, expected {EXPECTED_SELECTABLE}"

    # Verify excluded WS codes are NOT in catalogue
    catalogue_ws = set(catalogue["wsSrvCode"])
    assert EXCLUDED_WS_CODES.isdisjoint(catalogue_ws), "Excluded WS codes found in catalogue"


def test_flat_catalogue_counts(candidate_files):
    """Verify flat catalogue matches selectable catalogue."""
    flat = pd.read_csv(candidate_files["doctor_search_catalogue_flat.csv"], dtype=str)
    assert len(flat) == EXPECTED_SELECTABLE, f"Flat catalogue has {len(flat)} rows, expected {EXPECTED_SELECTABLE}"

    flat_ws = set(flat["wsSrvCode"])
    assert EXCLUDED_WS_CODES.isdisjoint(flat_ws), "Excluded WS codes found in flat catalogue"


def test_source_disposition_register_counts(candidate_files):
    """Verify source disposition register has all 59368 rows with correct gates."""
    register = pd.read_csv(candidate_files["source_disposition_register.csv"], dtype=str)
    assert len(register) == 59368, f"Register has {len(register)} rows, expected 59368"

    gate_counts = register["selection_gate"].value_counts().to_dict()
    assert gate_counts.get("SELECTABLE", 0) == EXPECTED_SELECTABLE
    assert gate_counts.get("EXCLUDED_STRENGTH_SHARED_DENOMINATOR_REVIEW", 0) == EXPECTED_EXCLUDED
    assert gate_counts.get("DEFERRED_NOT_SELECTABLE", 0) == 3625
    assert gate_counts.get("OUTSIDE_NOT_SELECTABLE", 0) == 40399

    # Verify selectable flag
    selectable_true = (register["selectable"] == "TRUE").sum()
    selectable_false = (register["selectable"] == "FALSE").sum()
    assert selectable_true == EXPECTED_SELECTABLE
    assert selectable_false == 59368 - EXPECTED_SELECTABLE


def test_exclusion_register(candidate_files):
    """Verify exclusion register has correct entries."""
    exclusion = pd.read_csv(candidate_files["exclusion_register.csv"], dtype=str)
    assert len(exclusion) == EXPECTED_EXCLUDED

    exclusion_ws = set(exclusion["wsSrvCode"])
    assert exclusion_ws == EXCLUDED_WS_CODES

    for _, row in exclusion.iterrows():
        assert row["exclusion_reason"] == "STRENGTH_SHARED_DENOMINATOR_REVIEW"
        assert row["selection_status"] == "EXCLUDED_STRENGTH_SHARED_DENOMINATOR_REVIEW"
        assert row["release_version"] == "v1.1.2"
        assert row["evidence_reference"] == "baseline_quality_audit.md#three-approved-exclusions-evidence-summary"


def test_register_contains_excluded_records(candidate_files):
    """Verify excluded records are in register with correct gate."""
    register = pd.read_csv(candidate_files["source_disposition_register.csv"], dtype=str, keep_default_na=False)
    excluded_rows = register[register["wsSrvCode"].isin(EXCLUDED_WS_CODES)]
    assert len(excluded_rows) == EXPECTED_EXCLUDED

    for _, row in excluded_rows.iterrows():
        assert row["selection_gate"] == "EXCLUDED_STRENGTH_SHARED_DENOMINATOR_REVIEW"
        assert row["selectable"] == "FALSE"
        assert row["release_disposition"] == "RETAINED_IN_V1_1"
        assert row["candidate_ws_row"] == "TRUE"
        assert row["deferral_reason"] == ""  # Not deferred, just excluded


def test_upstream_tables_intact(candidate_files):
    """Verify upstream v1.1 tables still contain all records including excluded."""
    # The v1.1 tables should be unchanged
    variants = pd.read_csv(V1_1_DIR / "drug_variants.csv", dtype=str)
    concepts = pd.read_csv(V1_1_DIR / "drug_concepts.csv", dtype=str)
    crosswalk = pd.read_csv(V1_1_DIR / "tamin_code_crosswalk.csv", dtype=str)

    assert len(variants) == 15344, "Variants should have 15344 rows"
    assert len(concepts) == 3741, "Concepts should have 3741 rows"
    assert len(crosswalk) == 15344, "Crosswalk should have 15344 rows"

    # Excluded WS codes should still be in v1.1 tables
    for ws in EXCLUDED_WS_CODES:
        assert ws in set(variants["wsSrvCode"]), f"Excluded WS {ws} missing from v1.1 variants"
        assert ws in set(crosswalk["wsSrvCode"]), f"Excluded WS {ws} missing from v1.1 crosswalk"

    # Concepts for excluded records should exist
    excluded_concepts = {"DIDC_V1_827593114B5DC0DF", "DIDC_V1_C905E88F5CCC0602", "DIDC_V1_96DFC08619A354CE"}
    for cid in excluded_concepts:
        assert cid in set(concepts["delivery_concept_id"]), f"Excluded concept {cid} missing"


def test_sql_views_exclude_records():
    """Verify SQL views correctly exclude the three records."""
    import sqlite3

    db_path = CANDIDATE_DIR / "manifold_v1_1_2_candidate.db"
    assert db_path.exists(), "Candidate database not found"

    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()

    # Check selectable view excludes the three records
    cursor.execute('SELECT COUNT(*) FROM v1_1_2_doctor_selectable_view')
    selectable_count = cursor.fetchone()[0]
    assert selectable_count == EXPECTED_SELECTABLE

    cursor.execute('SELECT wsSrvCode FROM v1_1_2_doctor_selectable_view WHERE wsSrvCode IN (?, ?, ?)', 
                   tuple(EXCLUDED_WS_CODES))
    excluded_in_selectable = cursor.fetchall()
    assert len(excluded_in_selectable) == 0, "Excluded records found in selectable view"

    # Check search view excludes the three records
    cursor.execute('SELECT COUNT(*) FROM v1_1_2_doctor_search_view')
    search_count = cursor.fetchone()[0]
    assert search_count == EXPECTED_SELECTABLE

    # Check exclusion register view has the three records
    cursor.execute('SELECT wsSrvCode FROM v1_1_2_exclusion_register_view')
    excluded_in_view = {row[0] for row in cursor.fetchall()}
    assert excluded_in_view == EXCLUDED_WS_CODES

    # Check source disposition view has all records
    cursor.execute('SELECT COUNT(*) FROM v1_1_2_source_disposition_view')
    disposition_count = cursor.fetchone()[0]
    assert disposition_count == 59368

    conn.close()


def test_acceptance_results_all_pass(candidate_files):
    """Verify all acceptance tests pass."""
    acceptance = json.loads(candidate_files["acceptance_results.json"].read_text(encoding="utf-8"))
    assert acceptance["all_pass"] is True
    assert acceptance["frozen_v1_1_immutable"] is True
    assert acceptance["disposition_counts"]["pass"] is True
    assert acceptance["exclusion_register"]["pass"] is True
    assert acceptance["candidate_ws_rows"]["pass"] is True
    assert acceptance["no_gsrv_selection_shift"]["pass"] is True


def test_manifest_counts_match(candidate_files):
    """Verify release manifest counts match actual files."""
    manifest = json.loads(candidate_files["release_manifest.json"].read_text(encoding="utf-8"))
    counts = manifest["counts"]

    assert counts["doctor_selectable_rows"] == EXPECTED_SELECTABLE
    assert counts["excluded_strength_shared_denominator"] == EXPECTED_EXCLUDED
    assert counts["retained_rows"] == 15344  # Upstream retained unchanged
    assert counts["deferred_rows"] == 3625
    assert counts["outside_rows"] == 40399
    assert counts["source_disposition_rows"] == 59368
    assert counts["source_rows"] == 59368
    assert counts["source_unique_wsSrvCode"] == 59368


def test_policy_preserved(candidate_files):
    """Verify selection policy is preserved."""
    manifest = json.loads(candidate_files["release_manifest.json"].read_text(encoding="utf-8"))
    policy = manifest["policy"]

    assert policy["selection_key"] == "exact wsSrvCode only"
    assert policy["gSrvCode_role"] == "source/reference only"
    assert policy["frozen_v1_1_modified"] is False
    assert policy["approved_exclusions"]["count"] == EXPECTED_EXCLUDED
    assert policy["approved_exclusions"]["reason"] == "STRENGTH_SHARED_DENOMINATOR_REVIEW"
    assert set(policy["approved_exclusions"]["ws_codes"]) == EXCLUDED_WS_CODES


def test_v1_1_table_link_manifest(candidate_files):
    """Verify link manifest includes both frozen and derived tables."""
    link_manifest = pd.read_csv(candidate_files["v1_1_table_link_manifest.csv"], dtype=str)
    assert len(link_manifest) == 10  # 6 frozen + 2 derived + 2 source inputs

    frozen_tables = link_manifest[link_manifest["origin"] == "FROZEN_V1_1"]
    derived_tables = link_manifest[link_manifest["origin"] == "DERIVED_V1_1_2"]
    source_inputs = link_manifest[link_manifest["origin"] == "AUTHORITATIVE_INPUT"]

    assert len(frozen_tables) == 6
    assert len(derived_tables) == 2
    assert len(source_inputs) == 2

    # Verify frozen tables have correct origin
    for _, row in frozen_tables.iterrows():
        assert row["role"] == "LINKED_TABLE"

    # Verify derived tables
    derived_names = set(derived_tables["table_name"])
    assert "v1_1_2_doctor_selectable_catalogue" in derived_names
    assert "v1_1_2_source_disposition_register" in derived_names


def test_before_after_reconciliation(candidate_files):
    """Verify before/after counts match expectations."""
    # Load v1.1.1 baseline
    v1_1_1_catalogue = pd.read_csv(
        ROOT / "deliverables" / "MANIFOLD_V1_1_1_COMPLETE_DEVELOPER_HANDOFF" / "doctor_selectable_catalogue.csv",
        dtype=str
    )
    v1_1_1_register = pd.read_csv(
        ROOT / "deliverables" / "MANIFOLD_V1_1_1_COMPLETE_DEVELOPER_HANDOFF" / "source_disposition_register.csv",
        dtype=str
    )

    catalogue = pd.read_csv(candidate_files["doctor_selectable_catalogue.csv"], dtype=str)
    register = pd.read_csv(candidate_files["source_disposition_register.csv"], dtype=str)

    # Catalogue reduced by 3
    assert len(v1_1_1_catalogue) == 15344
    assert len(catalogue) == 15341
    assert len(catalogue) == len(v1_1_1_catalogue) - 3

    # Register still 59368 but gate counts changed
    assert len(register) == 59368
    assert len(register) == len(v1_1_1_register)

    v1_1_1_gates = v1_1_1_register["selection_gate"].value_counts().to_dict()
    v1_1_2_gates = register["selection_gate"].value_counts().to_dict()

    assert v1_1_1_gates.get("SELECTABLE", 0) == 15344
    assert v1_1_2_gates.get("SELECTABLE", 0) == 15341
    assert v1_1_2_gates.get("EXCLUDED_STRENGTH_SHARED_DENOMINATOR_REVIEW", 0) == 3
    assert v1_1_2_gates.get("DEFERRED_NOT_SELECTABLE", 0) == 3625
    assert v1_1_2_gates.get("OUTSIDE_NOT_SELECTABLE", 0) == 40399


def test_source_field_parity(candidate_files):
    """Verify source field parity maintained."""
    register = pd.read_csv(candidate_files["source_disposition_register.csv"], dtype=str, keep_default_na=False)
    catalogue = pd.read_csv(candidate_files["doctor_selectable_catalogue.csv"], dtype=str, keep_default_na=False)

    # Load source workbook
    import openpyxl
    wb = openpyxl.load_workbook(ROOT / "Tamin-drugs.xlsx", read_only=True, data_only=True)
    sheet = wb["داروهای تأمین"]
    source_rows = {}
    for excel_row, values in enumerate(sheet.iter_rows(min_row=2, values_only=True), start=2):
        if all(v is None for v in values):
            continue
        ws = str(values[0]) if values[0] is not None else ""
        source_rows[ws] = {
            "wsSrvCode": ws,
            "gSrvCode": str(values[1]) if values[1] is not None else "",
            "original_product_name": str(values[2]) if values[2] is not None else "",
            "srvBimSw": str(values[3]) if values[3] is not None else "",
            "coverage_status": str(values[4]) if values[4] is not None else "",
        }
    wb.close()

    source_fields = ("wsSrvCode", "gSrvCode", "original_product_name", "srvBimSw", "coverage_status")

    # Check register parity
    register_by_ws = register.set_index("wsSrvCode", drop=False).to_dict("index")
    for ws, src_row in source_rows.items():
        reg_row = register_by_ws.get(ws)
        if reg_row:
            for field in source_fields:
                reg_val = reg_row[field] if reg_row[field] != "nan" else ""
                src_val = src_row[field] if src_row[field] != "nan" else ""
                assert reg_val == src_val, f"Register parity failed for {ws}.{field}: reg='{reg_val}' vs src='{src_val}'"

    # Check catalogue parity (only for selectable)
    catalogue_by_ws = catalogue.set_index("wsSrvCode", drop=False).to_dict("index")
    for ws, src_row in source_rows.items():
        if ws in catalogue_by_ws:
            cat_row = catalogue_by_ws[ws]
            for field in source_fields:
                cat_val = cat_row[field] if cat_row[field] != "nan" else ""
                src_val = src_row[field] if src_row[field] != "nan" else ""
                assert cat_val == src_val, f"Catalogue parity failed for {ws}.{field}: cat='{cat_val}' vs src='{src_val}'"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])