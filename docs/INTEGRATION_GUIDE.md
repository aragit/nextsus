# Integration Guide – Manifold v1.1.1

## 1. Loading the flat search CSV
The file `doctor_search_catalogue_flat.csv` (folder **01_FLAT_SEARCH_EXPORT**) is a denormalized, read‑only export.

- **Row count**: exactly 15 344, one row per retained `wsSrvCode`.
- **Key column**: `wsSrvCode` – authoritative product‑selection key.
- **Loading example (Python‑pandas)**:
  ```python
  import pandas as pd
  df = pd.read_csv(
      "01_FLAT_SEARCH_EXPORT/doctor_search_catalogue_flat.csv",
      dtype=str,
      keep_default_na=False,
      encoding="utf-8-sig"
  )
  ```
- **Blank / null handling**: every field that has no value in the source Excel is stored as an empty string `""`. Do not treat `""` as missing data unless your logic explicitly requires it.
- **Field list** (all columns that exist in the CSV):
  - `wsSrvCode` – ws code (string, may contain leading zeros, alphanumeric such as `B1156`, `NI1966`, `NI4139`).
  - `gSrvCode` – generic code, source/reference only; never use for identity or joins.
  - `original_product_name` – exact product name from Tamin.
  - `srvBimSw` – coverage code (string, may be blank).
  - `coverage_status` – coverage status string (may be blank).
  - `variant_id` – `VAR_<wsSrvCode>` (e.g. `VAR_00001`).
  - `delivery_concept_id` – clinical concept identifier.
  - `preferred_name` – preferred name (may be blank).
  - `preferred_clinical_name` – clinical name (may be blank).
  - `ingredients` – ingredient name string (may be blank).
  - `strength` – strength string (may be blank).
  - `form` – dosage form (may be blank).
  - `route` – administration route (may be blank).
  - `release_form_qualifier` – optional qualifier (may be blank).
  - `brand` – brand name (may be blank).
  - `package_size` – package size string (may be blank).
  - `selection_status` – SELECTABLE / NOT_SELECTABLE etc.
  - `source_link_method` – EXACT_WS_SRVC_CODE.
  - `release_disposition` – RETAINED_IN_V1_1, DEFERRED_IN_V1_1, OUTSIDE_CANDIDATE_POPULATION.
  - `release_label` – `HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1_1 — NOT PHARMACIST_CERTIFIED`.
  - `selectable`, `selection_gate`, `candidate_ws_row`, `deferral_reason` – disposition metadata.
  - `ingredient_components_json` – JSON array of component records (see § 4).

## 2. SQL integration – three views
The file `v1_1_linked_views.sql` (folder **03_INTEGRATION_AND_MAPPING**) defines three SQLite‑compatible views. All views rely on the relational tables that reside in **02_RELATIONAL_DATA**. The exact table‑name mapping needed to recreate the views in a fresh SQLite database is:

| View name | Dependent tables (source files) | Join key |
|-----------|--------------------------------|----------|
| `v1_1_1_doctor_selectable_view` | `doctor_selectable_catalogue` (flat), `v1_1_drug_variants`, `v1_1_drug_concepts`, `v1_1_drug_concept_ingredients`, `v1_1_deferred_to_hybrid`, `v1_1_concept_id_aliases` | `wsSrvCode` (primary key in catalogue; foreign key in variants/concepts/crosswalk) |
| `v1_1_1_source_disposition_view` | `source_disposition_register` | `wsSrvCode` |
| `v1_1_1_doctor_search_view` | `v1_1_1_doctor_selectable_view` (derived) | `wsSrvCode` |

### SQL (SQLite syntax) – create the three views
```sql
-- 1. doctor selectable view (exact wsSrvCode selection, gSrvCode as source reference only)
CREATE VIEW IF NOT EXISTS v1_1_1_doctor_selectable_view AS
SELECT
    c.source_excel_row,
    c.wsSrvCode,
    c.gSrvCode AS source_gSrvCode,
    c.original_product_name,
    c.srvBimSw,
    c.coverage_status,
    v.variant_id,
    v.delivery_concept_id,
    p.preferred_name,
    p.ingredients,
    p.strength,
    p.form,
    p.route,
    c.concept_ref,
    c.ingredient_ref,
    c.crosswalk_ref,
    c.variant_ref,
    c.selection_status,
    c.source_link_method,
    c.release_disposition,
    c.release_label
FROM
    -- the flat CSV is imported as a table called doctor_selectable_catalogue
    doctor_selectable_catalogue AS c
JOIN v1_1_drug_variants AS v
    ON v.variant_id = c.variant_id
    AND v.wsSrvCode = c.wsSrvCode
JOIN v1_1_drug_concepts AS p
    ON p.delivery_concept_id = c.delivery_concept_id
WHERE c.selection_status = 'SELECTABLE';

-- 2. source disposition view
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
FROM source_disposition_register AS r;

-- 3. doctor search view (denormalized search output)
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
```
*Notes*:
- The flat CSV must be imported first as a table named `doctor_selectable_catalogue` (columns match the CSV header).
- The v1.1 relational tables (`drug_variants`, `drug_concepts`, `drug_concept_ingredients`, `concept_id_aliases`, `deferred_to_hybrid`) are assumed to exist in the same SQLite database with the same column names as the original CSV headers.
- `gSrvCode` is **never** used as a join or selection key; it is displayed only as `source_gSrvCode` for reference.

## 3. JSON component parsing (ingredient‑strength associations)
The column `ingredient_components_json` (present in the flat CSV) contains a JSON array built from the frozen v1.1 `drug_concept_ingredients.csv`. Each element has the following keys (all strings; blanks are empty strings):

| Key | Meaning |
|-----|---------|
| `ingredient_name` | Raw ingredient name as stored. |
| `normalized_ingredient` | Normalised ingredient name (case‑folded, pack‑size stripped). |
| `strength_value` | Numeral part of the strength (e.g. `20`). |
| `strength_unit` | Unit part (e.g. `MG`). |
| `denominator_value` | Optional denominator numerator (may be `""`). |
| `denominator_unit` | Optional denominator unit (may be `""`). |
| `pairing_status` | Status such as `NOT_APPLICABLE`, `SINGLE_INGREDIENT_SOURCE_STRENGTH`, etc. |
| `pairing_evidence_source` | Source flag (e.g. `SINGLE_INGREDIENT_SOURCE_STRENGTH`). |

**Loading example (Python)**:
```python
import json, csv
with open("01_FLAT_SEARCH_EXPORT/doctor_search_catalogue_flat.csv", newline="", encoding="utf-8-sig") as f:
    row = next(csv.DictReader(f))   # first row for illustration
    comps = json.loads(row["ingredient_components_json"])
    for comp in comps:
        print(comp["ingredient_name"], comp["strength_value"], comp["strength_unit"])
```
*Important*: Do **not** reconstruct pairings from concatenated ingredient or strength strings – use the structured JSON record as the authoritative source.

## 4. Selection workflow
1. **Identify the target `wsSrvCode`.** This is the only key that may drive product selection.
2. **Check disposition** via `release_disposition` or the `selection_gate` column:
   - `RETAINED_IN_V1_1` → selectable.
   - `DEFERRED_IN_V1_1` / `OUTSIDE_CANDIDATE_POPULATION` → not selectable; fail‑closed.
3. **If selectable**, retrieve the row's `variant_id` and `delivery_concept_id`. These are the canonical identifiers for downstream clinical or dispensing systems.
4. **Never use `gSrvCode`** as a selection key or identity; it is preserved only as a source/reference field.
5. **For combination products**, read `ingredient_components_json` to obtain the exact ingredient‑strength associations. Do not infer components from name or strength strings.

## 5. Known integration constraints
- `wsSrvCode` is the sole product‑selection key; any other code (`gSrvCode`, `variant_id`, `delivery_concept_id`) is derivative.
- Deferred and outside‑candidate products are explicitly **not** selectable; the selection logic must fail‑close.
- The flat CSV is a **denormalized search/display export**; the relational files in **02_RELATIONAL_DATA** remain the authoritative source for any data‑processing that requires normalisation.
- All codes are preserved as strings; leading zeros and alphanumeric WS codes (`B1156`, `NI1966`, `NI4139`) must be kept intact.
- No silent variant‑from‑concept promotion is allowed – each `variant_id` maps 1:1 to its `wsSrvCode`.

---
*All integration rules above must be honoured. Violations (e.g., using `gSrvCode` for merging or selection) will break the deterministic identity contract of v1.1.1.*