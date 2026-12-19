# Manifold v1.1.1 Architecture Review Baseline

## What Manifold Does

Manifold is a deterministic pharmaceutical data integration pipeline that transforms raw insurer drug data (from `Tamin-drugs.xlsx`) into a frozen, searchable v1.1.1 catalogue. It performs:

- Normalization and parsing of raw product names, strengths, and ingredient lists
- Deduplication and de-duplication of product variants by `wsSrvCode`
- Scope classification (in-scope drug, out-of-scope, needs review)
- Out-of-scope register maintenance
- Combination-product detection and flagging
- Self-referential inheritance resolution for missing codes
- Generation of doctor-facing search catalogues and disposition registers

The pipeline is structured as a series of Python modules (`src/drug_norm/`) with well-defined entry points in `scripts/`, producing flat CSVs, relational datasets, and SQL views for downstream consumption.

## Current v1.1.1 Status

- **Release**: `HIGH_CONFIDENCE_DETERMINISTIC_INTERIM_V1_1_1 — NOT PHARMACIST_CERTIFIED`
- **Source workbook**: `Tamin-drugs.xlsx` (sheet `داروهای conservación`)
- **Source rows**: 59,368 unique `wsSrvCode` values
- **Retained rows**: 15,344 (SELECTABLE disposition)
- **Deferred rows**: 3,625
- **Outside candidate rows**: 40,399
- **Unique clinical concepts**: 3,741
- **Pipeline invariants**: All deterministic acceptance checks pass (structural, conservation, provenance, and regression invariants)
- **QA evidence**: Independent Grok validation report (`qa/v1.1.1/GROK_AUDIT_VALIDATION_REPORT.md`) — verdict: `ACCEPTED_WITH_WARNINGS` (source integrity passes; QA_AUDIT_SUMMARY.json self-referential SHA-256 mismatch is non-critical)

## Main Pipeline Stages

1. **Data ingestion** — Read `Tamin-drugs.xlsx`, audit source rows (`artifacts/scope_audit/`)
2. **Normalization** — Name keying, ingredient parsing, strength extraction (`src/drug_norm/naming.py`, `text_norm.py`, `units.py`)
3. **Deduplication & linking** — TF-IDF character n-gram constrained linking, exact WS code matching (`src/drug_norm/linking.py`)
4. **Scope classification** — In-scope vs out-of-scope using closed taxonomies (`src/drug_norm/scope.py`, `constants.py`)
5. **Inheritance resolution** — Self-referential code resolution for ambiguous/empty gSrvCode (`src/drug_norm/inheritance.py`)
6. **Catalogue export** — Flat search CSV, selectable catalogue, source disposition register (`scripts/export_*.py`)
7. **QA & validation** — Spotcheck generation, audit manifest, discrepancy detection (`scripts/`, `qa_eval.py`)
8. **SQL integration** — Three views (`v1_1_1_doctor_selectable_view`, `v1_1_1_source_disposition_view`, `v1_1_1_doctor_search_view`) (`sql/v1_1_linked_views.sql`)

## Repository Directory Structure

```
nextsus_publish/
├── README.md                        # This file
├── pyproject.toml                   # Project configuration & dependencies
├── requirements.txt                 # Runtime dependency specifications
├── uv.lock                        # Pinned dependency lock file
├── config/
│   ├── known_drug_ingredients.txt  # Known ingredient reference list
│   └── known_rx_combinations.txt   # Known combination therapy reference list
├── schemas/
│   ├── concept_id_aliases.csv      # Alias mapping for concept IDs
│   ├── drug_concepts.csv           # Clinical concept definitions
│   ├── drug_concept_ingredients.csv # Ingredient-component JSON definitions
│   ├── drug_variants.csv           # Drug variant mappings
│   ├── out_of_scope_register.csv   # Out-of-scope code register
│   └── scope_summary.json          # Scope disposition summary statistics
├── src/
│   ├── audit.py                    # Core audit invariants
│   ├── brands.py                   # Brand name handling
│   ├── cli.py                      # Command-line interface
│   ├── constants.py                # Closed taxonomy constants
│   ├── eda.py                      # Exploratory data analysis
│   ├── graph_resolution.py         # Graph-based code resolution
│   ├── groups.py                   # Bucket group management
│   ├── inheritance.py              # Self-referential inheritance resolution
│   ├── io_loader.py                # CSV/Excel I/O utilities
│   ├── linking.py                  # Code linking / matching logic
│   ├── name_key.py                 # Product name key generation
│   ├── naming.py                   # Name normalization and parsing
│   ├── parser.py                   # Raw data parsing
│   ├── registry_index.py           # Registry code index
│   ├── registry.py                 # Registry code management
│   ├── reseed.py                   # Reseed/reconciliation logic
│   ├── sakhad_reseed.py            # Sakhad reseed utilities
│   ├── schema.py                   # Data schema definitions
│   ├── scope_override.py           # Scope override rules
│   ├── scope.py                    # Scope classification
│   ├── selftest.py                 # Selftest runner
│   ├── synonyms.py                 # Synonym expansion
│   ├── text_norm.py                # Text normalization
│   ├── units.py                    # Strength unit handling
│   ├── adapters/
│   │   ├── __init__.py
│   │   ├── sakhad.py               # Sakhad code adapter
│   │   └── tamin.py                # Tamin code adapter
│   └── v1_1_1_integration.py       # v1.1.1 integration utilities
├── scripts/
│   ├── audit_tamin.py              # Tamin audit script
│   ├── build_pharmacist_spotcheck_sakhad.py  # Spotcheck builder
│   ├── export_deliverable_v3.py    # Deliverable export v3
│   ├── export_hybrid_publish_v7.py   # Hybrid publish v7
│   ├── export_partition_publish_v6.py # Partitioned publish v6
│   ├── export_publish_v11.py       # Publish v11
│   ├── export_publish_v12.py       # Publish v12
│   ├── export_tamin_unified_catalog.py  # Unified Tamin catalogue export
│   ├── export_v1_1_1_integration.py  # v1.1.1 integration export
│   ├── extract_brands.py           # Brand extraction
│   ├── patch_reseed.py             # Reseed patch
│   ├── reseed_v4.py                # V4 reseed script
│   └── run_full_eda.py             # Full EDA runner
├── tests/
│   ├── test_*.py                   # Unit and integration tests (pytest)
│   └── fixtures/                   # Test fixture data
├── sql/
│   ├── v1_1_linked_views.sql       # Three SQLite-compatible views for v1.1.1 integration
│   └── v1_1_table_link_manifest.csv  # Table-to-view link manifest
├── docs/
│   ├── ACCEPTANCE_AND_LIMITATIONS.md  # Acceptance results & scope boundaries
│   ├── data_dictionary.md           # Column-level data dictionary
│   ├── INTEGRATION_GUIDE.md         # Integration guide & field descriptions
│   ├── eda_summary.json             # EDA summary statistics
│   ├── eda_summary.md               # EDA summary narrative
│   ├── APP_HANDOFF_SAKHAD.md        # Sakhad adapter handoff notes
│   └── PR_feat_sakhad_adapter.md    # Feature PR for sakhad adapter
├── release/
│   └── v1.1.1/
│       ├── acceptance_results.json    # v1.1.1 acceptance test results
│       ├── complete_handoff_manifest.json  # Manifest of all 17 hand-off files
│       ├── complete_handoff_manifest.sha256  # SHA-256 of the manifest
│       ├── data_dictionary.md         # v1.1.1 data dictionary
│       ├── INTEGRATION_GUIDE.md       # v1.1.1 integration guide
│       ├── README.md                    # v1.1.1 release README
│       ├── release_manifest.json      # Release manifest (file hashes + sizes)
│       ├── release_manifest.sha256    # SHA-256 of the release manifest
│       └── release_notes.md           # v1.1.1 release notes
└── qa/
    └── v1.1.1/
        ├── manifold_v1_1_1_ALL_FLAGGED_SOURCE_ROWS.csv    # 430 flagged WS codes
        ├── manifold_v1_1_1_ISSUE_DETAILS.csv            # 441 individual findings
        ├── manifold_v1_1_1_ACCEPTABLE_GROUP_REPRESENTATIONS.csv  # 7 acceptable-group representations
        ├── manifold_v1_1_1_QA_AUDIT_SUMMARY.json        # QA audit summary (SHA-256 mismatch noted)
        ├── manifold_strength_component_discrepancies_456.csv  # 456-row strength/component discrepancy register
        ├── GROK_AUDIT_VALIDATION_REPORT.md              # Independent Grok validation report
        ├── GROK_AUDIT_ROW_LEVEL_DISCREPANCIES.csv       # Row-level discrepancy log (zero discrepancies)
        ├── GROK_AUDIT_RECONCILIATION.json               # Independently calculated counts
        └── VALIDATION_SHA256SUMS                        # SHA-256 hashes of QA artifacts
```

## How to Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
# Or use uv:
uv sync
```

The `uv.lock` file provides pinned dependencies. If using `uv`, run `uv sync` to install the exact dependency set.

## How to Run Tests

```bash
source .venv/bin/activate
pytest tests/ -v
```

The test suite includes unit tests for pipeline modules, integration tests for v1.1.1 export logic, and invariant checks for scope classification, inheritance resolution, and catalogue dedup.

## Where the Release and QA Evidence Are Located

- **v1.1.1 release artifacts**: `release/v1.1.1/` — flat catalogue, selectable catalogue, release manifest, acceptance results, SQL integration script, source disposition register, data dictionary, integration guide
- **QA evidence**: `qa/v1.1.1/` — flagged source rows, issue details, acceptable group representations, QA audit summary, 456-row strength/component discrepancy register, independent Grok validation report

## Known Limitations

- The flat CSV (`doctor_search_catalogue_flat.csv`) is a **denormalized search/display export**; the relational files in `schemas/` remain the authoritative source for any normalised processing.
- `gSrvCode` is **never** used as a selection key or identity; it is preserved only as a source/reference field. Using `gSrvCode` for merging or selection breaks the identity contract.
- Deferred and outside-candidate products are **not** selectable; the selection logic must fail-close.
- Combination-product ingredient-strength associations are supplied as structured JSON (`ingredient_components_json`) — do not reconstitute from concatenated name or strength strings.
- The release is **not** pharmacist-certified; it is a deterministic integration layer over the frozen v1.1 release.
- Clinical data, mappings, SQL logic and acceptance criteria are unchanged from the verified v1.1.1 developer handoff.
- The `QA_AUDIT_SUMMARY.json` has a self-referential SHA-256 hash mismatch (the file was modified after initial hash computation). Internal content is consistent with the CSV artifacts. All three CSV artifact hashes match their expected values.
- No patient-identifiable data (PHI) is included in this baseline. The source workbook `Tamin-drugs.xlsx` is referenced but not published.
- The Tamin-drugs.xlsx source dataset (2MB) is the upstream data origin; inclusion was evaluated but excluded due to confidentiality/licensing review. The pipeline invariants and QA evidence are derived from this dataset without republishing the raw workbook.

## Purpose of the Upcoming Architecture Review

This repository provides Gemini, Grok, and ChatGPT with a reproducible, complete and trustworthy snapshot of Manifold v1.1.1 and its actual engineering pipeline. The architecture review will assess:

- Whether the self-referential inheritance resolution correctly handles all code-string edge cases (`.0` suffixes, blank source codes)
- If the `gSrvCode` source/reference pattern is sustainable across future pipeline iterations, or if a unified identity key is preferable
- How the flat CSV / relational table divergence is managed going forward, particularly for combination products and multi-component strengths
- Whether the QA audit invariants (conservation, provenance, regression) are sufficient or whether additional clinical-signoff checkpoints are needed
- Pipeline modularity and the feasibility of splitting the current monolithic `export_publish_v12.py` into smaller, focused exporters
- Data drift detection for the `ingredient_components_json` field as new drug strengths/formats are on-boarded
- Whether the current bucket A/B/C/D disposition taxonomy adequately captures emerging clinical classification needs without requiring schema changes