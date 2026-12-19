# Acceptance & Limitations – Manifold v1.1.1

## Acceptance results
All deterministic acceptance checks passed:

- **15 344 rows** with unique `wsSrvCode` values – **PASS**
- **Exact parity** of the five Tamin source fields (`wsSrvCode`, `gSrvCode`, `original_product_name`, `srvBimSw`, `coverage_status`) against the original Excel source – **PASS**
- **Clinical fields** (`preferred_name`, `preferred_clinical_name`, `ingredients`, `strength`, `form`, `route`, `release_form_qualifier`, `brand`, `package_size`) correctly populated from their authoritative sources (`drug_variants`, `drug_concepts`) – **PASS**
- **Brand and `package_size`** values match `drug_variants.csv` (including legitimate blanks) – **PASS**
- **Ingredient `ingredient_components_JSON`** matches `drug_concept_ingredients.csv` exactly in membership and ingredient‑strength pairings – **PASS**
- **Disposition counts** – retained 15 344, deferred 3 625, outside 40 399 – **PASS**
- **SQL view logic** – variant joins on `variant_id ∧ wsSrvCode`, concept joins on `delivery_concept_id`, `gSrvCode` never used as identity/join key – **PASS**
- **Release manifest checksums** – all file SHA‑256/size values verified – **PASS**

*Overall status: **HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1_1 — NOT PHARMACIST_CERTIFIED**.*

## Scope boundaries
- The flat CSV (`doctor_search_catalogue_flat.csv`) is a **denormalized search/display export**; the relational files in `02_RELATIONAL_DATA/` remain the authoritative source for any normal‑ised processing.
- `wsSrvCode` is the **only** product‑selection key. `gSrvCode` is **never** used for identity, merging or selection.
- Deferred and outside‑candidate products are **not** selectable; the selection logic must fail‑close.
- Combination‑product ingredient‑strength associations are supplied as structured JSON (`ingredient_components_json`) – do not reconstitute from name/strength strings.

## Known limitations
- The flat CSV does **not** contain every clinical field that exists in the relational tables (`drug_variants`, `drug_concepts`). Fields such as `preferred_name`, `ingredients`, `strength`, etc., are optional; blank values are stored as empty strings.
- `gSrvCode` appears only as a source/reference field; any attempt to use it for product selection or merging will break the identity contract.
- The release is **not** pharmacist‑certified; it is a deterministic integration layer over the frozen v1.1 release.
- Legacy pharmacy/financial parity is **NOT_VERIFIABLE** – no prior‑application transaction evidence or executable previous‑app mapping is present in this package.

## What was left unchanged
- Frozen v1.1 directory (`deliverables/drug_dev_interim_v1_1/`) – completely untouched.
- Original v1.1.1 source deliverables – unchanged.
- Clinical data, mappings, SQL logic and acceptance criteria – no modifications.
- The existing verified `v1.1.1_release.zip` – left as‑is; a separate hand‑off ZIP is provided.
