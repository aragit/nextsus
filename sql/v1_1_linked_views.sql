CREATE VIEW IF NOT EXISTS v1_1_1_doctor_selectable_view AS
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
