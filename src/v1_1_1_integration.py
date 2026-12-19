from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_V1_1_DIR = PROJECT_ROOT / "deliverables" / "drug_dev_interim_v1_1"
DEFAULT_RELEASE_DIR = PROJECT_ROOT / "deliverables" / "drug_dev_interim_v1_1_1"
CATALOGUE_NAME = "doctor_selectable_catalogue.csv"
REGISTER_NAME = "source_disposition_register.csv"
LINK_MANIFEST_NAME = "v1_1_table_link_manifest.csv"
SQL_VIEWS_NAME = "v1_1_linked_views.sql"
RELEASE_MANIFEST_NAME = "release_manifest.json"
ACCEPTANCE_NAME = "acceptance_results.json"
RELEASE_LABEL = "HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1_1 — NOT PHARMACIST_CERTIFIED"

STRING_COLUMNS = (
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
    "concept_ref",
    "ingredient_ref",
    "crosswalk_ref",
    "variant_ref",
    "deferral_reason",
    "source_link_method",
    "selection_status",
    "release_label",
)


def _read_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, dtype=str, keep_default_na=False, encoding="utf-8-sig")


def load_doctor_catalogue(release_dir: Path | str = DEFAULT_RELEASE_DIR) -> pd.DataFrame:
    path = Path(release_dir) / CATALOGUE_NAME
    return _read_csv(path)


def load_source_disposition_register(release_dir: Path | str = DEFAULT_RELEASE_DIR) -> pd.DataFrame:
    path = Path(release_dir) / REGISTER_NAME
    return _read_csv(path)


def load_link_manifest(release_dir: Path | str = DEFAULT_RELEASE_DIR) -> pd.DataFrame:
    path = Path(release_dir) / LINK_MANIFEST_NAME
    return _read_csv(path)


def load_linked_tables(release_dir: Path | str = DEFAULT_RELEASE_DIR) -> dict[str, pd.DataFrame]:
    release_path = Path(release_dir)
    manifest = load_link_manifest(release_path)
    tables: dict[str, pd.DataFrame] = {}
    for row in manifest.to_dict("records"):
        if row["role"] != "LINKED_TABLE":
            continue
        if row["origin"] == "FROZEN_V1_1":
            path = (PROJECT_ROOT / row["relative_path"]).resolve()
        else:
            path = (release_path / row["relative_path"]).resolve()
        tables[row["table_name"]] = _read_csv(path)
    return tables


class V111Release:
    def __init__(self, release_dir: Path | str = DEFAULT_RELEASE_DIR):
        self.release_dir = Path(release_dir)
        self.catalogue = load_doctor_catalogue(self.release_dir)
        self.register = load_source_disposition_register(self.release_dir)
        self._catalogue_by_ws = self.catalogue.set_index("wsSrvCode", drop=False).to_dict("index")
        self._register_by_ws = self.register.set_index("wsSrvCode", drop=False).to_dict("index")

    def select(self, ws_srv_code: Any) -> dict[str, str]:
        if not isinstance(ws_srv_code, str) or ws_srv_code == "":
            return {
                "status": "REJECTED",
                "reason": "INVALID_WS_SRVC_CODE",
                "wsSrvCode": "" if not isinstance(ws_srv_code, str) else ws_srv_code,
                "release_disposition": "UNKNOWN",
            }
        if ws_srv_code in self._catalogue_by_ws:
            row = self._catalogue_by_ws[ws_srv_code]
            if row.get("selection_status") != "SELECTABLE":
                return {
                    "status": "REJECTED",
                    "reason": "NOT_SELECTABLE",
                    "wsSrvCode": ws_srv_code,
                    "release_disposition": "UNKNOWN",
                }
            return {
                "status": "ACCEPTED",
                "reason": "EXACT_WS_SRVC_CODE_RETAINED",
                "wsSrvCode": ws_srv_code,
                "release_disposition": row["release_disposition"],
                "variant_id": row["variant_id"],
                "delivery_concept_id": row["delivery_concept_id"],
                "source_gSrvCode": row["gSrvCode"],
                "original_product_name": row["original_product_name"],
                "srvBimSw": row["srvBimSw"],
                "coverage_status": row["coverage_status"],
                "concept_ref": row["concept_ref"],
                "ingredient_ref": row["ingredient_ref"],
                "crosswalk_ref": row["crosswalk_ref"],
                "variant_ref": row["variant_ref"],
            }
        row = self._register_by_ws.get(ws_srv_code)
        if row is None:
            return {
                "status": "REJECTED",
                "reason": "UNKNOWN_WS_SRVC_CODE",
                "wsSrvCode": ws_srv_code,
                "release_disposition": "UNKNOWN",
            }
        disposition = row["release_disposition"]
        reason = {
            "DEFERRED_IN_V1_1": "DEFERRED_NOT_SELECTABLE",
            "OUTSIDE_CANDIDATE_POPULATION": "OUTSIDE_NOT_SELECTABLE",
            "RETAINED_IN_V1_1": "NOT_SELECTABLE",
        }.get(disposition, "NOT_SELECTABLE")
        return {
            "status": "REJECTED",
            "reason": reason,
            "wsSrvCode": ws_srv_code,
            "release_disposition": disposition,
            "deferral_reason": row["deferral_reason"],
        }


def select_by_ws(ws_srv_code: Any, release_dir: Path | str = DEFAULT_RELEASE_DIR) -> dict[str, str]:
    return V111Release(release_dir).select(ws_srv_code)


def write_selection_result(result: dict[str, str], path: Path | str) -> None:
    path = Path(path)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result.keys()))
        writer.writeheader()
        writer.writerow(result)
