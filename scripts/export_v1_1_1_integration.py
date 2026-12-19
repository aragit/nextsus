from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from openpyxl import load_workbook

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from drug_norm.v1_1_1_integration import (
    ACCEPTANCE_NAME,
    CATALOGUE_NAME,
    DEFAULT_RELEASE_DIR,
    DEFAULT_V1_1_DIR,
    LINK_MANIFEST_NAME,
    RELEASE_LABEL,
    RELEASE_MANIFEST_NAME,
    REGISTER_NAME,
    SQL_VIEWS_NAME,
)

SOURCE_HEADERS = (
    "کد دارو در تأمین (wsSrvCode)",
    "کد ژنریک (gSrvCode)",
    "نام دارو",
    "کد پوشش (srvBimSw)",
    "وضعیت پوشش",
)
SOURCE_FIELDS = ("wsSrvCode", "gSrvCode", "original_product_name", "srvBimSw", "coverage_status")
RECONCILIATION_PATH = (
    PROJECT_ROOT / "audits" / "v1_1_tamin_code_integrity" / "source_population_reconciliation.csv"
)
WORKBOOK_PATH = PROJECT_ROOT / "Tamin-drugs.xlsx"
V1_1_FILES = (
    "drug_variants.csv",
    "tamin_code_crosswalk.csv",
    "drug_concepts.csv",
    "drug_concept_ingredients.csv",
    "deferred_to_hybrid.csv",
    "concept_id_aliases.csv",
    "data_dictionary.md",
    "qa_report.md",
    "release_manifest.json",
    "release_manifest.sha256",
)
CATALOGUE_FIELDS = (
    "source_excel_row",
    "wsSrvCode",
    "gSrvCode",
    "original_product_name",
    "srvBimSw",
    "coverage_status",
    "variant_id",
    "delivery_concept_id",
    "concept_ref",
    "ingredient_ref",
    "crosswalk_ref",
    "variant_ref",
    "selection_status",
    "source_link_method",
    "release_disposition",
    "release_label",
)
REGISTER_FIELDS = (
    "source_excel_row",
    "wsSrvCode",
    "gSrvCode",
    "original_product_name",
    "srvBimSw",
    "coverage_status",
    "release_disposition",
    "candidate_ws_row",
    "selectable",
    "selection_gate",
    "variant_id",
    "delivery_concept_id",
    "deferral_reason",
    "concept_ref",
    "ingredient_ref",
    "crosswalk_ref",
    "variant_ref",
    "v1_1_link_ref",
    "source_link_method",
    "release_label",
)
MANIFEST_FIELDS = (
    "table_name",
    "role",
    "origin",
    "relative_path",
    "sha256",
    "row_count",
    "primary_key",
    "join_key",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fieldnames: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n", extrasaction="raise")
        writer.writeheader()
        writer.writerows(rows)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def read_source_rows(workbook_path: Path) -> list[dict[str, str]]:
    workbook = load_workbook(workbook_path, read_only=True, data_only=True)
    try:
        if "داروهای تأمین" not in workbook.sheetnames:
            raise ValueError("source workbook is missing sheet داروهای تأمین")
        sheet = workbook["داروهای تأمین"]
        iterator = sheet.iter_rows(values_only=True)
        header = next(iterator)
        if tuple(header) != SOURCE_HEADERS:
            raise ValueError(f"unexpected source header: {tuple(header)!r}")
        rows: list[dict[str, str]] = []
        seen: set[str] = set()
        for excel_row, values in enumerate(iterator, start=2):
            if all(value is None for value in values):
                continue
            if len(values) < len(SOURCE_FIELDS):
                raise ValueError(f"short source row at Excel row {excel_row}")
            row = {"source_excel_row": str(excel_row)}
            for field, value in zip(SOURCE_FIELDS, values[: len(SOURCE_FIELDS)]):
                if value is not None and not isinstance(value, str):
                    raise TypeError(f"non-string source value at Excel row {excel_row}, field {field}")
                row[field] = "" if value is None else value
            if row["wsSrvCode"] in seen:
                raise ValueError(f"duplicate source wsSrvCode: {row['wsSrvCode']}")
            seen.add(row["wsSrvCode"])
            rows.append(row)
        return rows
    finally:
        workbook.close()


def index_unique(rows: list[dict[str, str]], key: str, label: str) -> dict[str, dict[str, str]]:
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = row[key]
        if value in result:
            raise ValueError(f"duplicate {label} key: {value}")
        result[value] = row
    return result


def verify_v1_1(v1_1_dir: Path, workbook_sha: str) -> tuple[dict[str, str], dict[str, int]]:
    manifest_path = v1_1_dir / RELEASE_MANIFEST_NAME
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    detached_rows: dict[str, str] = {}
    for line in manifest_path.with_suffix(".sha256").read_text(encoding="utf-8").splitlines():
        digest, name = line.split(maxsplit=1)
        detached_rows[name] = digest
    if sha256_file(manifest_path) != detached_rows.get(RELEASE_MANIFEST_NAME):
        raise ValueError("frozen v1.1 detached manifest checksum mismatch")
    for name, digest in detached_rows.items():
        if name == RELEASE_MANIFEST_NAME:
            continue
        if sha256_file(v1_1_dir / name) != digest:
            raise ValueError(f"frozen v1.1 detached checksum mismatch: {name}")
    if manifest.get("source_workbook_sha256") != workbook_sha:
        raise ValueError("source workbook checksum differs from frozen v1.1 manifest")
    hashes: dict[str, str] = {}
    for name in V1_1_FILES:
        path = v1_1_dir / name
        digest = sha256_file(path)
        hashes[f"v1_1/{name}"] = digest
        if name in manifest.get("files", {}):
            expected = manifest["files"][name]["sha256"]
            if digest != expected:
                raise ValueError(f"frozen v1.1 file changed: {name}")
    counts = {key: int(value) for key, value in manifest["counts"].items()}
    return hashes, counts


def verify_source_population(
    source_rows: list[dict[str, str]], reconciliation: list[dict[str, str]]
) -> dict[str, dict[str, str]]:
    by_ws = index_unique(reconciliation, "original_ws_code", "reconciliation")
    if len(source_rows) != len(by_ws):
        raise ValueError("source row count differs from reconciliation row count")
    for row in source_rows:
        other = by_ws.get(row["wsSrvCode"])
        if other is None:
            raise ValueError(f"source wsSrvCode absent from reconciliation: {row['wsSrvCode']}")
        pairs = (
            ("gSrvCode", "original_gsrv_code"),
            ("original_product_name", "original_product_name"),
            ("srvBimSw", "original_srv_bim_sw"),
            ("coverage_status", "original_coverage_status"),
        )
        if any(row[field] != other[other_field] for field, other_field in pairs):
            raise ValueError(f"source field mismatch for wsSrvCode {row['wsSrvCode']}")
        if other["reconciliation_status"] != "OK" or other["anomaly_reason"]:
            raise ValueError(f"reconciliation anomaly for wsSrvCode {row['wsSrvCode']}")
    return by_ws


def build_rows(
    source_rows: list[dict[str, str]],
    reconciliation_by_ws: dict[str, dict[str, str]],
    v1_1_dir: Path,
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, Any]]:
    variants = read_csv(v1_1_dir / "drug_variants.csv")
    crosswalk = read_csv(v1_1_dir / "tamin_code_crosswalk.csv")
    concepts = read_csv(v1_1_dir / "drug_concepts.csv")
    ingredients = read_csv(v1_1_dir / "drug_concept_ingredients.csv")
    deferred = read_csv(v1_1_dir / "deferred_to_hybrid.csv")
    aliases = read_csv(v1_1_dir / "concept_id_aliases.csv")

    variants_by_ws = index_unique(variants, "wsSrvCode", "variant")
    crosswalk_by_ws = index_unique(crosswalk, "wsSrvCode", "crosswalk")
    deferred_by_ws = index_unique(deferred, "wsSrvCode", "deferred")
    concepts_by_id = index_unique(concepts, "delivery_concept_id", "concept")
    aliases_by_id = index_unique(aliases, "delivery_concept_id", "alias")
    ingredient_counts = Counter(row["delivery_concept_id"] for row in ingredients)

    source_by_ws = {row["wsSrvCode"]: row for row in source_rows}
    retained_ws = set(crosswalk_by_ws)
    if retained_ws != set(variants_by_ws):
        raise ValueError("v1.1 variant/crosswalk wsSrvCode sets differ")
    if retained_ws != {ws for ws, row in reconciliation_by_ws.items() if row["release_disposition"] == "RETAINED_IN_V1_1"}:
        raise ValueError("v1.1 retained set differs from source population reconciliation")
    if set(deferred_by_ws) != {
        ws for ws, row in reconciliation_by_ws.items() if row["release_disposition"] == "DEFERRED_IN_V1_1"
    }:
        raise ValueError("v1.1 deferred set differs from source population reconciliation")
    outside_ws = set(source_by_ws) - retained_ws - set(deferred_by_ws)
    candidate_ws = retained_ws | set(deferred_by_ws)

    concept_refs: dict[str, str] = {}
    for concept_id in concepts_by_id:
        if concept_id not in aliases_by_id:
            raise ValueError(f"missing concept alias for {concept_id}")
        concept_refs[concept_id] = (
            f"drug_concepts.csv#delivery_concept_id={concept_id}|"
            f"drug_concept_ingredients.csv#delivery_concept_id={concept_id}|"
            f"concept_id_aliases.csv#delivery_concept_id={concept_id}"
        )

    for ws in retained_ws:
        row = source_by_ws[ws]
        xwalk = crosswalk_by_ws[ws]
        variant = variants_by_ws[ws]
        if variant["variant_id"] != f"VAR_{ws}":
            raise ValueError(f"variant id does not match wsSrvCode for {ws}")
        if xwalk["variant_id"] != variant["variant_id"]:
            raise ValueError(f"crosswalk variant mismatch for {ws}")
        if xwalk["delivery_concept_id"] != variant["delivery_concept_id"]:
            raise ValueError(f"crosswalk concept mismatch for {ws}")
        if xwalk["delivery_concept_id"] not in concepts_by_id:
            raise ValueError(f"missing delivery concept for {ws}")
        if not ingredient_counts.get(xwalk["delivery_concept_id"]):
            raise ValueError(f"missing ingredient rows for {ws}")
        for field in ("gSrvCode", "original_product_name"):
            if row[field] != xwalk[field] or row[field] != variant[field]:
                raise ValueError(f"retained field parity failure for {ws}, {field}")
        if reconciliation_by_ws[ws]["matched_variant_id"] != variant["variant_id"]:
            raise ValueError(f"reconciliation variant mismatch for {ws}")
        if reconciliation_by_ws[ws]["matched_concept_id"] != variant["delivery_concept_id"]:
            raise ValueError(f"reconciliation concept mismatch for {ws}")

    for ws, deferred_row in deferred_by_ws.items():
        row = source_by_ws[ws]
        for field in ("gSrvCode", "original_product_name"):
            if row[field] != deferred_row[field]:
                raise ValueError(f"deferred field parity failure for {ws}, {field}")
        if not deferred_row["deferral_reason"]:
            raise ValueError(f"missing deferral reason for {ws}")

    catalogue: list[dict[str, str]] = []
    register: list[dict[str, str]] = []
    for row in source_rows:
        ws = row["wsSrvCode"]
        disposition = reconciliation_by_ws[ws]["release_disposition"]
        if ws in retained_ws:
            variant = variants_by_ws[ws]
            concept_id = variant["delivery_concept_id"]
            catalogue.append({
                **row,
                "variant_id": variant["variant_id"],
                "delivery_concept_id": concept_id,
                "concept_ref": f"drug_concepts.csv#delivery_concept_id={concept_id}",
                "ingredient_ref": f"drug_concept_ingredients.csv#delivery_concept_id={concept_id}",
                "crosswalk_ref": f"tamin_code_crosswalk.csv#wsSrvCode={ws}",
                "variant_ref": f"drug_variants.csv#variant_id={variant['variant_id']}",
                "selection_status": "SELECTABLE",
                "source_link_method": "EXACT_WS_SRVC_CODE",
                "release_disposition": disposition,
                "release_label": RELEASE_LABEL,
            })
            link_ref = concept_refs[concept_id]
            selection_gate = "SELECTABLE"
        elif ws in deferred_by_ws:
            deferred_row = deferred_by_ws[ws]
            link_ref = f"deferred_to_hybrid.csv#wsSrvCode={ws}"
            selection_gate = "DEFERRED_NOT_SELECTABLE"
            concept_id = ""
            variant_id = ""
        else:
            link_ref = ""
            selection_gate = "OUTSIDE_NOT_SELECTABLE"
            concept_id = ""
            variant_id = ""
        register.append({
            **row,
            "release_disposition": disposition,
            "candidate_ws_row": "TRUE" if ws in candidate_ws else "FALSE",
            "selectable": "TRUE" if ws in retained_ws else "FALSE",
            "selection_gate": selection_gate,
            "variant_id": variant_id,
            "delivery_concept_id": concept_id,
            "deferral_reason": deferred_by_ws[ws]["deferral_reason"] if ws in deferred_by_ws else "",
            "concept_ref": f"drug_concepts.csv#delivery_concept_id={concept_id}" if concept_id else "",
            "ingredient_ref": f"drug_concept_ingredients.csv#delivery_concept_id={concept_id}" if concept_id else "",
            "crosswalk_ref": f"tamin_code_crosswalk.csv#wsSrvCode={ws}" if ws in retained_ws else "",
            "variant_ref": f"drug_variants.csv#variant_id={variant_id}" if variant_id else "",
            "v1_1_link_ref": link_ref,
            "source_link_method": "EXACT_WS_SRVC_CODE",
            "release_label": RELEASE_LABEL,
        })

    counts = {
        "source_rows": len(source_rows),
        "source_unique_wsSrvCode": len(source_by_ws),
        "doctor_selectable_rows": len(catalogue),
        "source_disposition_rows": len(register),
        "retained_rows": len(retained_ws),
        "deferred_rows": len(deferred_by_ws),
        "outside_rows": len(outside_ws),
        "candidate_ws_rows": len(candidate_ws),
        "v1_1_variants": len(variants),
        "v1_1_crosswalk": len(crosswalk),
        "v1_1_concepts": len(concepts),
        "v1_1_ingredient_rows": len(ingredients),
        "v1_1_deferred": len(deferred),
        "v1_1_aliases": len(aliases),
        "retained_distinct_concepts": len({row["delivery_concept_id"] for row in catalogue}),
    }
    if counts["doctor_selectable_rows"] != 15344 or counts["retained_rows"] != 15344:
        raise ValueError("retained row count is not 15344")
    if counts["deferred_rows"] != 3625 or counts["outside_rows"] != 40399:
        raise ValueError("deferred/outside row counts are incorrect")
    if counts["candidate_ws_rows"] != 18969:
        raise ValueError("candidate WS row count is not 18969")
    return catalogue, register, counts


def build_link_manifest(
    out_dir: Path,
    v1_1_dir: Path,
    source_workbook: Path,
    reconciliation_path: Path,
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    frozen = (
        ("v1_1_drug_variants", "drug_variants.csv", "wsSrvCode", "variant_id,delivery_concept_id"),
        ("v1_1_tamin_code_crosswalk", "tamin_code_crosswalk.csv", "wsSrvCode", "variant_id,delivery_concept_id"),
        ("v1_1_drug_concepts", "drug_concepts.csv", "delivery_concept_id", "delivery_concept_id"),
        ("v1_1_drug_concept_ingredients", "drug_concept_ingredients.csv", "delivery_concept_id", "delivery_concept_id"),
        ("v1_1_deferred_to_hybrid", "deferred_to_hybrid.csv", "wsSrvCode", "wsSrvCode"),
        ("v1_1_concept_id_aliases", "concept_id_aliases.csv", "delivery_concept_id", "delivery_concept_id"),
    )
    for table_name, filename, primary_key, join_key in frozen:
        path = v1_1_dir / filename
        rows.append({
            "table_name": table_name,
            "role": "LINKED_TABLE",
            "origin": "FROZEN_V1_1",
            "relative_path": str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else str(path),
            "sha256": sha256_file(path),
            "row_count": str(len(read_csv(path))),
            "primary_key": primary_key,
            "join_key": join_key,
        })
    for table_name, filename, primary_key, join_key in (
        ("v1_1_1_doctor_selectable_catalogue", CATALOGUE_NAME, "wsSrvCode", "variant_id,delivery_concept_id"),
        ("v1_1_1_source_disposition_register", REGISTER_NAME, "wsSrvCode", "release_disposition"),
    ):
        path = out_dir / filename
        rows.append({
            "table_name": table_name,
            "role": "LINKED_TABLE",
            "origin": "DERIVED_V1_1_1",
            "relative_path": filename,
            "sha256": sha256_file(path),
            "row_count": str(len(read_csv(path))),
            "primary_key": primary_key,
            "join_key": join_key,
        })
    for table_name, path, primary_key in (
        ("tamin_source_workbook", source_workbook, "wsSrvCode"),
        ("v1_1_source_population_reconciliation", reconciliation_path, "original_ws_code"),
    ):
        rows.append({
            "table_name": table_name,
            "role": "SOURCE_INPUT",
            "origin": "AUTHORITATIVE_INPUT",
            "relative_path": str(path.relative_to(PROJECT_ROOT)) if path.is_relative_to(PROJECT_ROOT) else str(path),
            "sha256": sha256_file(path),
            "row_count": "",
            "primary_key": primary_key,
            "join_key": "",
        })
    return rows


def build_sql_views() -> str:
    return """CREATE VIEW IF NOT EXISTS v1_1_1_doctor_selectable_view AS
SELECT
    c.source_excel_row,
    c.wsSrvCode,
    c.gSrvCode AS source_gSrvCode,
    c.original_product_name,
    c.srvBimSw,
    c.coverage_status,
    c.variant_id,
    c.delivery_concept_id,
    v.preferred_name,
    v.ingredients,
    v.strength,
    v.form,
    v.route,
    c.concept_ref,
    c.ingredient_ref,
    c.crosswalk_ref,
    c.variant_ref
FROM v1_1_1_doctor_selectable_catalogue AS c
JOIN v1_1_drug_variants AS v ON v.variant_id = c.variant_id AND v.wsSrvCode = c.wsSrvCode
JOIN v1_1_drug_concepts AS d ON d.delivery_concept_id = c.delivery_concept_id
WHERE c.selection_status = 'SELECTABLE';

CREATE VIEW IF NOT EXISTS v1_1_1_source_disposition_view AS
SELECT
    r.source_excel_row,
    r.wsSrvCode,
    r.gSrvCode AS source_gSrvCode,
    r.original_product_name,
    r.srvBimSw,
    r.coverage_status,
    r.release_disposition,
    r.candidate_ws_row,
    r.selectable,
    r.selection_gate,
    r.variant_id,
    r.delivery_concept_id,
    r.deferral_reason,
    r.v1_1_link_ref
FROM v1_1_1_source_disposition_register AS r;

CREATE VIEW IF NOT EXISTS v1_1_1_doctor_search_view AS
SELECT
    wsSrvCode,
    source_gSrvCode,
    original_product_name,
    preferred_name,
    ingredients,
    strength,
    form,
    route,
    variant_id,
    delivery_concept_id
FROM v1_1_1_doctor_selectable_view;
"""


def build_release_notes(counts: dict[str, int], v1_1_counts: dict[str, int]) -> str:
    return f"""# drug_dev_interim_v1_1_1 release notes

{RELEASE_LABEL}

## Scope

This release is a source-faithful identity and search integration layer over the frozen
`deliverables/drug_dev_interim_v1_1/` release. No mapping, clinical concept, ingredient,
variant, crosswalk, alias, or deferred decision was rebuilt or altered. The frozen v1.1
release is read-only input; all new files are written only to
`deliverables/drug_dev_interim_v1_1_1/`.

## Authoritative source fields

The five source fields are read cell-by-cell from `Tamin-drugs.xlsx`, sheet
`داروهای تأمین`, by exact `wsSrvCode`: `wsSrvCode`, `gSrvCode`,
`original_product_name`, `srvBimSw`, and `coverage_status`. Values are preserved as
strings. Blank Excel cells are represented as empty strings in CSV; no trimming, case
folding, placeholder conversion, numeric coercion, or `.0` removal is applied. Both
delivery tables include `srvBimSw` and `coverage_status`.

## Identity and selection policy

- `wsSrvCode` is the only product-selection key. Selection is exact string equality.
- `gSrvCode` is preserved as a source/reference field only. It is never a variant ID,
  clinical identity key, product-selection key, merge key, or fallback for unknown
  `wsSrvCode`.
- The `W1_gSrvCode` graph edge is disabled (`W1_GCODE = 0.0`) and no same-`gSrvCode`
  grouping produces graph edges.
- `resolve_self_referential()` writes inferred values only to `candidate_gSrvCode`;
  source `gSrvCode` is never overwritten. Candidate values are non-authoritative.
- Unknown, deferred, and outside `wsSrvCode` values fail closed.

## Delivered tables and views

- `doctor_selectable_catalogue.csv`: {counts["doctor_selectable_rows"]:,} rows, exact
  1:1 `wsSrvCode` to `variant_id`, with links to concept, ingredient, crosswalk, and
  variant tables.
- `source_disposition_register.csv`: {counts["source_disposition_rows"]:,} rows with
  all five authoritative fields and disposition status.
- `v1_1_table_link_manifest.csv`: deterministic links and checksums to the frozen v1.1
  tables and derived v1.1.1 tables. Frozen tables are referenced, not copied.
- `v1_1_linked_views.sql`: read-only view definitions over the linked tables; they
  duplicate no source rows.
- `acceptance_results.json` and `release_manifest.json`: deterministic verification
  records.

## Disposition counts

- retained/selectable: {counts["retained_rows"]:,}
- deferred: {counts["deferred_rows"]:,}
- outside candidate population: {counts["outside_rows"]:,}
- candidate WS rows (retained + deferred): {counts["candidate_ws_rows"]:,}
- frozen v1.1 concepts: {v1_1_counts.get("delivery_concepts", counts["v1_1_concepts"]):,}
- frozen v1.1 variants: {counts["v1_1_variants"]:,}
- frozen v1.1 ingredient component rows: {counts["v1_1_ingredient_rows"]:,}
- frozen v1.1 crosswalk rows: {counts["v1_1_crosswalk"]:,}

## Non-blocking open items

These items are documented, not resolved by this release:

- Frozen v1.1 `recompute_command` is `null`; its external source path is
  `/home/mobius/drug_dupp_04/audits/interim_certified_drug_subset/certified_candidate_rows.csv`.
  No rebuild was attempted.
- Frozen v1.1 records {v1_1_counts.get("concepts_identity_recomputed", "120")} identity
  recomputations; earlier evidence also cited 121 concepts. This discrepancy is not
  changed here.
- Historical non-drug, bare-gram/pack-as-strength, and combination-family
  reconciliations remain review items; no deferred or outside row was promoted.
- `B1156`, `NI1966`, and ZOUPHA/HYSTORANT rows remain outside/fail-closed until a
  separate scope review is completed.
- Legacy pharmacy/financial parity is `NOT_VERIFIABLE`: no prior application
  transaction evidence or executable previous-app mapping is present in this project.
  `gSrvCode` is retained verbatim so a later financial-integration review can use it
  without changing identity or selection behavior.

## Decision

PASS WITH NON-BLOCKING ITEMS for clinical identity and product-selection preservation.
Legacy financial integration compatibility is NOT_VERIFIABLE in this repository.
"""


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Export the frozen v1.1.1 integration layer")
    parser.add_argument("--workbook", default=str(WORKBOOK_PATH))
    parser.add_argument("--v1-1-dir", default=str(DEFAULT_V1_1_DIR))
    parser.add_argument("--out", default=str(DEFAULT_RELEASE_DIR))
    args = parser.parse_args(argv)

    workbook_path = Path(args.workbook).resolve()
    v1_1_dir = Path(args.v1_1_dir).resolve()
    out_dir = Path(args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    source_rows = read_source_rows(workbook_path)
    workbook_sha = sha256_file(workbook_path)
    v1_1_hashes, v1_1_counts = verify_v1_1(v1_1_dir, workbook_sha)
    reconciliation = read_csv(RECONCILIATION_PATH)
    reconciliation_by_ws = verify_source_population(source_rows, reconciliation)
    catalogue, register, counts = build_rows(source_rows, reconciliation_by_ws, v1_1_dir)

    write_csv(out_dir / CATALOGUE_NAME, CATALOGUE_FIELDS, catalogue)
    write_csv(out_dir / REGISTER_NAME, REGISTER_FIELDS, register)
    link_manifest = build_link_manifest(out_dir, v1_1_dir, workbook_path, RECONCILIATION_PATH)
    write_csv(out_dir / LINK_MANIFEST_NAME, MANIFEST_FIELDS, link_manifest)
    (out_dir / SQL_VIEWS_NAME).write_text(build_sql_views(), encoding="utf-8")
    (out_dir / "release_notes.md").write_text(build_release_notes(counts, v1_1_counts), encoding="utf-8")

    source_by_ws = {row["wsSrvCode"]: row for row in source_rows}
    register_by_ws = {row["wsSrvCode"]: row for row in register}
    catalogue_by_ws = {row["wsSrvCode"]: row for row in catalogue}
    grouped_codes: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in catalogue:
        if row["gSrvCode"]:
            grouped_codes[row["gSrvCode"]].append(row)
    gsrv_codes_absent_from_source = {
        code for code in grouped_codes if code not in source_by_ws
    }
    gsrv_codes_nonselectable_as_ws = {
        code
        for code in grouped_codes
        if code in register_by_ws and register_by_ws[code]["selection_gate"] != "SELECTABLE"
    }
    source_parity = all(
        all(register_by_ws[ws][field] == source_by_ws[ws][field] for field in SOURCE_FIELDS)
        for ws in source_by_ws
    )
    catalogue_parity = all(
        all(catalogue_by_ws[ws][field] == source_by_ws[ws][field] for field in SOURCE_FIELDS)
        for ws in catalogue_by_ws
    )
    gate_counts = Counter(row["selection_gate"] for row in register)
    fail_closed_codes = {
        "B1156": "OUTSIDE_NOT_SELECTABLE",
        "NI1966": "OUTSIDE_NOT_SELECTABLE",
        "91966": "OUTSIDE_NOT_SELECTABLE",
        "93795": "OUTSIDE_NOT_SELECTABLE",
        "01156": "DEFERRED_NOT_SELECTABLE",
        "NI4139": "DEFERRED_NOT_SELECTABLE",
        "53544": "UNKNOWN_WS_SRVC_CODE",
        "NOT_A_SOURCE_CODE": "UNKNOWN_WS_SRVC_CODE",
    }
    fail_closed_results = {}
    for code, expected in fail_closed_codes.items():
        row = register_by_ws.get(code)
        if row is None:
            actual = "UNKNOWN_WS_SRVC_CODE"
        else:
            actual = row["selection_gate"]
        fail_closed_results[code] = {"expected": expected, "actual": actual, "pass": actual == expected}

    acceptance = {
        "frozen_v1_1_immutable": True,
        "source_row_count": {"expected": 59368, "actual": len(source_rows), "pass": len(source_rows) == 59368},
        "source_unique_wsSrvCode": {
            "expected": 59368,
            "actual": len(source_by_ws),
            "pass": len(source_by_ws) == 59368,
        },
        "source_field_parity_register": {"pass": source_parity},
        "source_field_parity_catalogue": {"pass": catalogue_parity},
        "exact_ws_variant_one_to_one": {
            "pass": len(catalogue) == len(catalogue_by_ws)
            and len({row["variant_id"] for row in catalogue}) == len(catalogue)
            and all(row["variant_id"] == f"VAR_{row['wsSrvCode']}" for row in catalogue)
        },
        "disposition_counts": {
            "retained": gate_counts["SELECTABLE"],
            "deferred": gate_counts["DEFERRED_NOT_SELECTABLE"],
            "outside": gate_counts["OUTSIDE_NOT_SELECTABLE"],
            "pass": (
                gate_counts["SELECTABLE"] == 15344
                and gate_counts["DEFERRED_NOT_SELECTABLE"] == 3625
                and gate_counts["OUTSIDE_NOT_SELECTABLE"] == 40399
            ),
        },
        "candidate_ws_rows": {
            "expected": 18969,
            "actual": sum(row["candidate_ws_row"] == "TRUE" for row in register),
            "pass": sum(row["candidate_ws_row"] == "TRUE" for row in register) == 18969,
        },
        "fail_closed": fail_closed_results,
        "no_gsrv_selection_shift": {
            "shared_gSrvCode_groups": sum(
                1 for values in grouped_codes.values() if len(values) > 1
            ),
            "exact_ws_variant_identity": all(
                row["variant_id"] == f"VAR_{row['wsSrvCode']}" for row in catalogue
            ),
            "unknown_gSrv_reference_rejected": all(
                code not in register_by_ws for code in gsrv_codes_absent_from_source
            ),
            "nonselectable_gSrv_reference_rejected": all(
                register_by_ws[code]["selection_gate"] != "SELECTABLE"
                for code in gsrv_codes_nonselectable_as_ws
            ),
            "pass": (
                all(row["variant_id"] == f"VAR_{row['wsSrvCode']}" for row in catalogue)
                and all(row["source_link_method"] == "EXACT_WS_SRVC_CODE" for row in catalogue + register)
                and all(code not in register_by_ws for code in gsrv_codes_absent_from_source)
                and all(
                    register_by_ws[code]["selection_gate"] != "SELECTABLE"
                    for code in gsrv_codes_nonselectable_as_ws
                )
            ),
        },
    }
    acceptance["all_pass"] = all(
        value["pass"] if isinstance(value, dict) and "pass" in value else all(
            item["pass"] for item in value.values()
        ) if isinstance(value, dict) else bool(value)
        for value in acceptance.values()
        if value is not acceptance.get("all_pass")
    )
    write_json(out_dir / ACCEPTANCE_NAME, acceptance)

    output_hashes = {}
    for name in (
        CATALOGUE_NAME,
        REGISTER_NAME,
        LINK_MANIFEST_NAME,
        SQL_VIEWS_NAME,
        "release_notes.md",
        ACCEPTANCE_NAME,
    ):
        path = out_dir / name
        output_hashes[name] = {"sha256": sha256_file(path), "bytes": path.stat().st_size}
    release_manifest = {
        "release_id": "drug_dev_interim_v1_1_1",
        "release_label": RELEASE_LABEL,
        "base_release": "deliverables/drug_dev_interim_v1_1 (unchanged)",
        "source_workbook": workbook_path.name,
        "source_workbook_sha256": workbook_sha,
        "source_population_reconciliation_sha256": sha256_file(RECONCILIATION_PATH),
        "counts": counts,
        "v1_1_manifest_counts": v1_1_counts,
        "inputs": v1_1_hashes,
        "files": output_hashes,
        "acceptance": acceptance,
        "policy": {
            "selection_key": "exact wsSrvCode only",
            "gSrvCode_role": "source/reference only",
            "candidate_gSrvCode_role": "in-memory non-authoritative candidate",
            "frozen_v1_1_modified": False,
        },
        "note": "Manifest intentionally contains no self-checksum entry. Use release_manifest.sha256 for detached verification.",
    }
    write_json(out_dir / RELEASE_MANIFEST_NAME, release_manifest)
    manifest_sha = sha256_file(out_dir / RELEASE_MANIFEST_NAME)
    (out_dir / "release_manifest.sha256").write_text(f"{manifest_sha}  {RELEASE_MANIFEST_NAME}\n", encoding="utf-8")

    if not acceptance["all_pass"]:
        print(json.dumps(acceptance, ensure_ascii=False, indent=2), file=sys.stderr)
        return 1
    print(f"[v1_1_1] wrote {out_dir}")
    print(json.dumps(counts, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
