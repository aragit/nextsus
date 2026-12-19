# drug_dev_interim_v1_1_1 release notes

HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1_1 — NOT PHARMACIST_CERTIFIED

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

- `doctor_selectable_catalogue.csv`: 15,344 rows, exact
  1:1 `wsSrvCode` to `variant_id`, with links to concept, ingredient, crosswalk, and
  variant tables.
- `source_disposition_register.csv`: 59,368 rows with
  all five authoritative fields and disposition status.
- `v1_1_table_link_manifest.csv`: deterministic links and checksums to the frozen v1.1
  tables and derived v1.1.1 tables. Frozen tables are referenced, not copied.
- `v1_1_linked_views.sql`: read-only view definitions over the linked tables; they
  duplicate no source rows.
- `acceptance_results.json` and `release_manifest.json`: deterministic verification
  records.

## Disposition counts

- retained/selectable: 15,344
- deferred: 3,625
- outside candidate population: 40,399
- candidate WS rows (retained + deferred): 18,969
- frozen v1.1 concepts: 3,741
- frozen v1.1 variants: 15,344
- frozen v1.1 ingredient component rows: 4,039
- frozen v1.1 crosswalk rows: 15,344

## Non-blocking open items

These items are documented, not resolved by this release:

- Frozen v1.1 `recompute_command` is `null`; its external source path is
  `/home/mobius/drug_dupp_04/audits/interim_certified_drug_subset/certified_candidate_rows.csv`.
  No rebuild was attempted.
- Frozen v1.1 records 120 identity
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
