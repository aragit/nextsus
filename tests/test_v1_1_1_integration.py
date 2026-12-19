import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
for path in (ROOT, ROOT / "src", ROOT / "scripts"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import export_v1_1_1_integration as build
from drug_norm.graph_resolution import WEIGHT_METHODS, W1_GCODE, generate_edges
from drug_norm.v1_1_1_integration import (
    ACCEPTANCE_NAME,
    CATALOGUE_NAME,
    DEFAULT_RELEASE_DIR,
    DEFAULT_V1_1_DIR,
    LINK_MANIFEST_NAME,
    RELEASE_MANIFEST_NAME,
    REGISTER_NAME,
    SQL_VIEWS_NAME,
    V111Release,
    load_linked_tables,
    load_link_manifest,
)

SOURCE_FIELDS = build.SOURCE_FIELDS
FAIL_CLOSED = {
    "B1156": "OUTSIDE_NOT_SELECTABLE",
    "NI1966": "OUTSIDE_NOT_SELECTABLE",
    "91966": "OUTSIDE_NOT_SELECTABLE",
    "93795": "OUTSIDE_NOT_SELECTABLE",
    "01156": "DEFERRED_NOT_SELECTABLE",
    "NI4139": "DEFERRED_NOT_SELECTABLE",
    "53544": "UNKNOWN_WS_SRVC_CODE",
    "NOT_A_SOURCE_CODE": "UNKNOWN_WS_SRVC_CODE",
}


def sha256_file(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


@pytest.fixture(scope="module")
def source_rows():
    return build.read_source_rows(build.WORKBOOK_PATH)


@pytest.fixture(scope="module")
def release():
    return V111Release()


def test_required_artifacts_exist():
    for name in (
        CATALOGUE_NAME,
        REGISTER_NAME,
        LINK_MANIFEST_NAME,
        SQL_VIEWS_NAME,
        "release_notes.md",
        ACCEPTANCE_NAME,
        RELEASE_MANIFEST_NAME,
        "release_manifest.sha256",
    ):
        assert (DEFAULT_RELEASE_DIR / name).is_file()


def test_release_manifest_checksums():
    manifest = json.loads((DEFAULT_RELEASE_DIR / RELEASE_MANIFEST_NAME).read_text(encoding="utf-8"))
    for name, info in manifest["files"].items():
        path = DEFAULT_RELEASE_DIR / name
        assert path.stat().st_size == info["bytes"]
        assert sha256_file(path) == info["sha256"]
    detached = {}
    for line in (DEFAULT_RELEASE_DIR / "release_manifest.sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        detached[name] = digest
    assert sha256_file(DEFAULT_RELEASE_DIR / RELEASE_MANIFEST_NAME) == detached[RELEASE_MANIFEST_NAME]


def test_frozen_v1_1_unchanged():
    workbook_sha = sha256_file(build.WORKBOOK_PATH)
    hashes, counts = build.verify_v1_1(DEFAULT_V1_1_DIR, workbook_sha)
    assert counts["delivery_concepts"] == 3741
    assert counts["retained_variant_rows"] == 15344
    assert counts["ingredient_component_rows"] == 4039
    assert hashes["v1_1/drug_variants.csv"] == "2a0034ee989d9aa2f04c8f0b86a345b2d82b477789d3811a5783e970ba20242a"


def test_counts_and_disposition(source_rows):
    register = build.read_csv(DEFAULT_RELEASE_DIR / REGISTER_NAME)
    catalogue = build.read_csv(DEFAULT_RELEASE_DIR / CATALOGUE_NAME)
    statuses = Counter(row["selection_gate"] for row in register)
    assert len(source_rows) == 59368
    assert len({row["wsSrvCode"] for row in source_rows}) == 59368
    assert len(register) == 59368
    assert len(catalogue) == 15344
    assert statuses["SELECTABLE"] == 15344
    assert statuses["DEFERRED_NOT_SELECTABLE"] == 3625
    assert statuses["OUTSIDE_NOT_SELECTABLE"] == 40399
    assert sum(row["candidate_ws_row"] == "TRUE" for row in register) == 18969
    assert len({row["delivery_concept_id"] for row in catalogue}) == 3741


def test_source_field_parity(source_rows):
    source_by_ws = {row["wsSrvCode"]: row for row in source_rows}
    register = build.read_csv(DEFAULT_RELEASE_DIR / REGISTER_NAME)
    catalogue = build.read_csv(DEFAULT_RELEASE_DIR / CATALOGUE_NAME)
    for rows in (register, catalogue):
        by_ws = {row["wsSrvCode"]: row for row in rows}
        assert all(
            by_ws[ws][field] == source_by_ws[ws][field]
            for ws in by_ws
            for field in SOURCE_FIELDS
        )


def test_exact_ws_identity_matches_frozen_v1_1():
    catalogue = build.read_csv(DEFAULT_RELEASE_DIR / CATALOGUE_NAME)
    variants = pd.read_csv(
        DEFAULT_V1_1_DIR / "drug_variants.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    ).set_index("wsSrvCode")
    crosswalk = pd.read_csv(
        DEFAULT_V1_1_DIR / "tamin_code_crosswalk.csv", dtype=str, keep_default_na=False, encoding="utf-8-sig"
    ).set_index("wsSrvCode")
    assert len({row["wsSrvCode"] for row in catalogue}) == len(catalogue)
    assert len({row["variant_id"] for row in catalogue}) == len(catalogue)
    for row in catalogue:
        ws = row["wsSrvCode"]
        assert row["variant_id"] == f"VAR_{ws}"
        assert row["variant_id"] == variants.at[ws, "variant_id"]
        assert row["delivery_concept_id"] == variants.at[ws, "delivery_concept_id"]
        assert row["variant_id"] == crosswalk.at[ws, "variant_id"]
        assert row["delivery_concept_id"] == crosswalk.at[ws, "delivery_concept_id"]
        assert row["source_link_method"] == "EXACT_WS_SRVC_CODE"


def test_fail_closed_selection(release):
    for code, expected in FAIL_CLOSED.items():
        result = release.select(code)
        assert result["status"] == "REJECTED"
        assert result["reason"] == expected
    assert release.select(None)["reason"] == "INVALID_WS_SRVC_CODE"
    assert release.select("")["reason"] == "INVALID_WS_SRVC_CODE"
    assert release.select(19011)["reason"] == "INVALID_WS_SRVC_CODE"


def test_exact_retained_selection(release):
    row = release.catalogue.iloc[0]
    result = release.select(row["wsSrvCode"])
    assert result["status"] == "ACCEPTED"
    assert result["reason"] == "EXACT_WS_SRVC_CODE_RETAINED"
    assert result["variant_id"] == row["variant_id"]
    assert result["delivery_concept_id"] == row["delivery_concept_id"]
    assert result["source_gSrvCode"] == row["gSrvCode"]
    assert result["srvBimSw"] == row["srvBimSw"]
    assert result["coverage_status"] == row["coverage_status"]


def test_gsrv_code_cannot_drive_selection(release):
    source_by_ws = {row["wsSrvCode"]: row for row in build.read_source_rows(build.WORKBOOK_PATH)}
    register_by_ws = release.register.set_index("wsSrvCode", drop=False).to_dict("index")
    assert release.select("12650")["reason"] == "DEFERRED_NOT_SELECTABLE"
    absent = {
        row["gSrvCode"]
        for _, row in release.catalogue.iterrows()
        if row["gSrvCode"] and row["gSrvCode"] not in source_by_ws
    }
    assert absent
    for code in absent:
        assert code not in register_by_ws
        assert release.select(code)["status"] == "REJECTED"
    grouped = {}
    for _, row in release.catalogue.iterrows():
        if row["gSrvCode"]:
            grouped.setdefault(row["gSrvCode"], []).append(row["wsSrvCode"])
    nonselectable = {
        code for code in grouped if code in register_by_ws and register_by_ws[code]["selection_gate"] != "SELECTABLE"
    }
    assert nonselectable
    for code in nonselectable:
        assert release.select(code)["status"] == "REJECTED"
    shared = {code: values for code, values in grouped.items() if len(values) > 1}
    assert shared
    for code, values in shared.items():
        assert len(set(values)) == len(values)
        for ws in values:
            result = release.select(ws)
            assert result["variant_id"] == f"VAR_{ws}"
            assert result["source_gSrvCode"] == code


def test_graph_does_not_use_gsrv_code_for_identity():
    assert W1_GCODE == 0.0
    assert "W1_gSrvCode" not in WEIGHT_METHODS
    rows = pd.DataFrame([
        {
            "row_id": "A",
            "wsSrvCode": "00001",
            "gSrvCode": "90000",
            "name_raw": "ALPHA 10 mg TABLET ORAL",
            "ingredients": "ALPHA",
            "strength_key": "10mg",
            "form_key": "TABLET",
            "route": "ORAL",
            "pack_key": "",
            "bucket": "A",
            "scope_disposition": "in_scope_drug",
            "l2_concept_id": "",
        },
        {
            "row_id": "B",
            "wsSrvCode": "00002",
            "gSrvCode": "90000",
            "name_raw": "BETA 500 mg CAPSULE ORAL",
            "ingredients": "BETA",
            "strength_key": "500mg",
            "form_key": "CAPSULE",
            "route": "ORAL",
            "pack_key": "",
            "bucket": "A",
            "scope_disposition": "in_scope_drug",
            "l2_concept_id": "",
        },
    ])
    assert generate_edges(rows).empty


def test_linked_tables_are_unique_and_checksummed():
    manifest = load_link_manifest()
    linked = manifest[manifest["role"] == "LINKED_TABLE"]
    assert len(linked) == 8
    assert linked["table_name"].is_unique
    tables = load_linked_tables()
    assert set(tables) == set(linked["table_name"])
    for row in linked.to_dict("records"):
        frame = tables[row["table_name"]]
        assert len(frame) == int(row["row_count"])
        base = ROOT if row["origin"] == "FROZEN_V1_1" else DEFAULT_RELEASE_DIR
        assert sha256_file(base / row["relative_path"]) == row["sha256"]


def test_acceptance_results_all_pass():
    results = json.loads((DEFAULT_RELEASE_DIR / ACCEPTANCE_NAME).read_text(encoding="utf-8"))
    assert results["all_pass"] is True
    assert results["frozen_v1_1_immutable"] is True
    assert results["source_field_parity_register"]["pass"] is True
    assert results["source_field_parity_catalogue"]["pass"] is True
    assert results["exact_ws_variant_one_to_one"]["pass"] is True
    assert results["no_gsrv_selection_shift"]["pass"] is True
    assert all(item["pass"] for item in results["fail_closed"].values())
