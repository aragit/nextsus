# Data Dictionary — drug_dev_interim_v1_1

**Release label:** `HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1 — NOT PHARMACIST_CERTIFIED`  
**Scope:** Corrected interim drug-only developer package. Deterministic derivation from the frozen `drug_dev_interim_v1` release and the original Tamin source records. This release is **not** pharmacist-certified and has not received independent clinical verification.

## Files
- `drug_concepts.csv` — one row per retained clinical concept.
- `drug_variants.csv` — one row per retained Tamin product presentation (source WS record).
- `drug_concept_ingredients.csv` — **authoritative structured ingredient-strength representation**, one row per clinical ingredient component.
- `tamin_code_crosswalk.csv` — retained source-code mapping to concept/variant.
- `concept_id_aliases.csv` — concept lineage: current ID, legacy delivery ID, original clinical/canonical IDs.
- `deferred_to_hybrid.csv` — every source WS record not retained, with explicit reason.
- `release_manifest.json` — counts, build metadata, per-file checksums (no self-checksum).
- `release_manifest.sha256` — detached checksums of every release file including the manifest.
- `qa_report.md` — investigation summary and acceptance results.

## Identifier contract
| Identifier | Meaning | Contract |
|---|---|---|
| `delivery_concept_id` | Release-level clinical concept key | **The only application concept foreign key.** Every concept-to-variant/component/crosswalk join uses this field. Deterministic `DIDC_V1_1_<sha1_16>` from the identity signature. Unchanged concepts retain their `DIDC_V1_<sha1_16>` value. |
| `variant_id` | Row/variant key | `VAR_<wsSrvCode>`. **Identifies one Tamin product presentation** (one source WS row). Opaque string; never parsed numerically. |
| `wsSrvCode` | Tamin source row code | Opaque string preserved exactly, including leading zeroes and alphanumeric values (e.g. `00001`, `NI4139`). |
| `gSrvCode` | Tamin generic/service code | Opaque string preserved exactly; empty string when absent from source. Never used in identity. |
| `delivery_clinical_id_used` | Lineage metadata from v1 | **Lineage metadata only, NOT a foreign key.** Do not join application tables on it. Original clinical IDs are preserved in `legacy_clinical_concept_id` and `concept_id_aliases.csv`. |
| `legacy_canonical_id` / `legacy_clinical_concept_id` | Original `C4_*` / `CC_*` IDs | Traceability only. Not application keys. |
| `legacy_delivery_concept_id` | v1 `DIDC_V1_*` ID | Preserved lineage for concepts whose identity components were corrected. |

### Identity procedure (DIDC_V1_1_SIG_V1)
`ingr=<ingredients>||strength=<normalized strength+units>||salt=<salt|NONE>||form=<form>||route=<route|NONE>||release_qual=<qualifier|empty>||pairing=<canonical component pairing>`

`delivery_concept_id = DIDC_V1_1_ + upper(sha1(signature)[:16])`. Only concepts with corrected ingredient-strength components were reassigned; all others retain their v1 ID. Brand, package size/volume, WS/gSrv codes and legacy IDs are excluded from identity.

## drug_concepts.csv
| Column | Description |
|---|---|
| delivery_concept_id | Concept key (see above). |
| preferred_clinical_name | Normalized clinical/display name. |
| ingredients | Canonical ingredient list. |
| ingredient_strength_pairing_raw | **Legacy raw lineage string only.** Not authoritative; developers must not parse it. |
| pairing_status | `NOT_APPLICABLE` (single ingredient) or `PAIRING_VERIFIED`. Unresolved pairings are not published. |
| strength, salt, form, route, release_form_qualifier | Normalized clinical identity attributes. |
| identity_signature_version / identity_signature | `DIDC_V1_1_SIG_V1` and full deterministic signature. |
| variant_count / source_ws_count | Retained variant counts. |
| release_label | Release label string. |

## drug_variants.csv
| Column | Description |
|---|---|
| variant_id / delivery_concept_id | Variant key and concept foreign key. |
| wsSrvCode / gSrvCode | Preserved source strings. |
| brand | Normalized brand only when supported by source extraction; empty when missing/unverified. |
| brand_status | `MISSING` / `SOURCE_EXTRACTED_UNVERIFIED` / `UNVERIFIED`. An unverified brand is never presented as a certified brand. |
| brand_evidence_source / brand_raw_extracted | Lineage for brand handling; raw value may be dosage-leaky and is not authoritative. |
| package_size | Normalized package size from source; empty when absent/ambiguous. |
| package_status | `MISSING` / `NORMALIZED_FROM_SOURCE_PIPELINE_UNVERIFIED`. |
| original_product_name | Original Tamin product name, preserved exactly. |
| legacy_canonical_id / legacy_clinical_concept_id / delivery_clinical_id_used | Lineage metadata only. |
| preferred_name, ingredients, strength, form, route | Normalized clinical attributes. |
| mapping_status / verification_status / release_label | Disposition and verification state. |

### Brand and package status semantics
- `brand=MISSING`: the source provided no usable brand. `brand_status=MISSING`.
- `brand` populated with `SOURCE_EXTRACTED_UNVERIFIED`: deterministic source extraction, not independently verified.
- `brand_status=UNVERIFIED`: restored null-brand row where a dosage-leaked raw brand was withheld.
- `package_size` is **packaging information only** and is never part of clinical identity or strength.
- Absent brand/package values are empty strings, not fabricated placeholders.

## drug_concept_ingredients.csv (authoritative)
| Column | Description |
|---|---|
| delivery_concept_id | Concept foreign key. |
| component_index | 1-based ordinal within the concept's canonical component set. |
| ingredient_name | Clinical ingredient component name. |
| normalized_ingredient | Normalized component name used for identity. |
| strength_value | Numeric clinical strength for this component. Never inferred. |
| strength_unit | Unit of `strength_value` (MG, MCG, %, IU, G, etc.). |
| denominator_value / denominator_unit | Per-denominator basis when present (e.g. `5` / `ML` for `/5mL`); empty when absent. |
| pairing_status | `PAIRING_VERIFIED` or `NOT_APPLICABLE`. |
| pairing_evidence_source | `ORIGINAL_TAMIN_NAME_POSITIONAL_MAPPING` (combination mapped positionally from the original Tamin product name, then aligned to canonical order) or `SINGLE_INGREDIENT_SOURCE_STRENGTH`. |

- One row per clinical component. Single-ingredient concepts also appear here (one row each).
- Every retained combination has a complete component set with no missing strength.
- No ingredient-strength value is inferred: if association cannot be proven from the original source record, the concept is deferred, not published with a guessed strength.
- The legacy pairing string is retained only in `drug_concepts.csv:ingredient_strength_pairing_raw` for lineage.

## Clinical strength versus package size
- `strength` is a clinical dose (e.g. `500mg`, `160mg/5mL`, `1%`, `100[iU]/mL`, `3g/0.375g` injection powder).
- Gram/mL values that are actually product net weight or container volume (e.g. cosmetic/depilatory powders `100 g`, nutrition powders `400 g`) are **package mass/volume**, not clinical strength; those concepts are deferred.
- A gram value is retained as clinical strength only with source evidence of a drug substance and a drug-appropriate form (injectable powder, tablet/capsule dose, etc.). No blanket transformation of `g`/`mL` quantities into package size was applied.

## Empty-string / NULL handling
- Empty string in CSV = NULL/absent/unknown (genuinely missing or intentionally withheld).
- No `NA`, `NULL` or `UNKNOWN` placeholder strings are fabricated.
- Source identifiers are preserved as strings; alphanumeric and leading-zero values are never coerced to numbers.

## Deferred reasons
`deferred_to_hybrid.csv:deferral_reason` states the exact reason. Values include:
- `SCOPE_*` — confirmed non-drug scope (decolorant/hair bleach, depilatory/hair removal, cosmetic/make-up, hair-building fibers, sports/gainer/energy nutrition, medical nutrition, supplement/herbal).
- `PACKAGE_MASS_OR_VOLUME_AS_STRENGTH` — product weight/volume used as strength with no recoverable clinical identity.
- `UNRESOLVED_CLINICAL_STRENGTH` — strength could not be established from source evidence.
- `PAIRING_UNRESOLVED` — ingredient-strength association could not be proven; entire concept and variants deferred.
- Prior v1 deferral reasons are preserved verbatim.

No row in this release is pharmacist-certified or independently clinically verified.
