# MANIFOLD v1.1.1 Developer Hand‑off Package

## Folder navigation
| Folder / File | Purpose |
|---|---|
| **README.md** | Package overview and recommended starting point (this file). |
| **01_FLAT_SEARCH_EXPORT/doctor_search_catalogue_flat.csv** | 15 344‑row flat CSV – one row per retained `wsSrvCode`, with all search‑ready fields. |
| **02_RELATIONAL_DATA/drug_variants.csv** | Variant table from frozen v1.1 – `variant_id`, `delivery_concept_id`, `wsSrvCode`, `gSrvCode`, `brand`, `package_size`, `preferred_name`, `ingredients`, `strength`, `form`, `route`, etc. |
| **02_RELATIONAL_DATA/drug_concepts.csv** | Concept table – `delivery_concept_id`, `preferred_clinical_name`, `ingredients`, `strength`, `form`, `route`, `release_form_qualifier`, etc. |
| **02_RELATIONAL_DATA/drug_concept_ingredients.csv** | Component table – ingredient‑strength pairings, denominators, pairing status/evidence. |
| **02_RELATIONAL_DATA/tamin_code_crosswalk.csv** | Cross‑walk of `wsSrvCode` ↔ `gSrvCode` (authoritative source only). |
| **02_RELATIONAL_DATA/concept_id_aliases.csv** | Alias mapping for clinical concepts. |
| **02_RELATIONAL_DATA/deferred_to_hybrid.csv** | Deferred rows from v1.1. |
| **02_RELATIONAL_DATA/data_dictionary.md** | Field definitions, data types, null/blank handling and relationships (re‑used from v1.1). |
| **03_INTEGRATION_AND_MAPPING/v1_1_linked_views.sql** | Three SQLite‑compatible views (`v1_1_1_doctor_selectable_view`, `v1_1_1_source_disposition_view`, `v1_1_1_doctor_search_view`) and their dependencies. |
| **04_VALIDATION/acceptance_results.json** | Deterministic acceptance test outcomes (all PASS). |
| **05_RELEASE_INFO/release_manifest.json** | Manifest with file inventories, SHA‑256 hashes, counts and policy notes. |
| **05_RELEASE_INFO/release_manifest.sha256** | Detached SHA‑256 checksums for the files listed in the manifest. |

## Recommended starting point
1. Open **README.md** for a high‑level map of the package.  
2. Load **doctor_search_catalogue_flat.csv** (flat CSV) into your preferred data tool – `wsSrvCode` is the key.  
3. Load the relational tables in **02_RELATIONAL_DATA/** for normalised data, component JSON and cross‑walk information.  
4. Run the SQL views defined in **03_INTEGRATION_AND_MAPPING/v1_1_linked_views.sql** (import the flat CSV as `doctor_selectable_catalogue` and the v1.1 tables with their original headers).  
5. Review **04_VALIDATION/acceptance_results.json** and **05_RELEASE_INFO/** for release classification and verification status.

*All source files are read‑only copies from the verified v1.1.1 release; no clinical data, mappings or SQL logic have been altered.*

---