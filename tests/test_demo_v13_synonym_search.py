import importlib.util
import os
import sqlite3
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


def _load_app_module():
    # Load demo_ui/app.py as a module without requiring streamlit runtime.
    path = ROOT / "demo_ui" / "app.py"
    spec = importlib.util.spec_from_file_location("demo_v13_app", path)
    mod = importlib.util.module_from_spec(spec)
    # stub streamlit minimal attributes used at import time
    import types, sys
    st = types.ModuleType("streamlit")
    def _noop(*a, **k): return None
    st.set_page_config = _noop
    st.markdown = _noop
    st.cache_data = lambda *a, **k: (lambda f: f)
    st.cache_resource = lambda *a, **k: (lambda f: f)
    sys.modules.setdefault("streamlit", st)
    spec.loader.exec_module(mod)
    return mod


def _db(path):
    return sqlite3.connect(f"file:{path}?mode=ro", uri=True)


def _db_has_col(conn, table, col):
    return any(r[1] == col for r in conn.execute(f"PRAGMA table_info({table})").fetchall())


def _search_new(app, db_path, query, selected_categories=None, all_categories=True):
    # Reproduce the app's new-search logic on real DB tables.
    conn = _db(db_path)
    has_cc = _db_has_col(conn, "concepts", "clinical_concept_id")
    cc_expr = "COALESCE(clinical_concept_id,'') AS clinical_concept_id" if has_cc else "'' AS clinical_concept_id"
    master = pd.read_sql_query(
        f"""SELECT concept_id AS canonical_id, preferred_name, ingredients, strength,
                  clinical_category AS category, is_searchable, '' AS aliases,
                  concept_id AS parent_concept_id,
                  {cc_expr}
           FROM concepts""",
        conn,
    )
    conn.close()

    searchable = master[
        master["is_searchable"].astype(str).str.upper().isin(["TRUE", "1"])
    ].copy()
    searchable["_category_group"] = searchable["category"].map(app.normalize_category)
    if not all_categories:
        selected_categories = selected_categories or set()
        searchable = searchable[searchable["_category_group"].isin(selected_categories)]

    token_groups = app._BUILD_QUERY_PREDICATES(query)
    name_match = app._matches_token_groups(searchable["preferred_name"].map(app._NORM_TEXT), token_groups)
    ing_match = app._matches_token_groups(searchable["ingredients"].fillna("").map(app._NORM_TEXT), token_groups)

    conn = _db(db_path)
    alias_ids = set()
    for toks in token_groups:
        clauses = " AND ".join(["upper(alias) LIKE ?" for _ in toks])
        params = [f"%{tok}%" for tok in toks]
        rows = conn.execute(
            f"SELECT DISTINCT concept_id FROM aliases WHERE {clauses}", params
        ).fetchall()
        alias_ids.update(r[0] for r in rows)
    conn.close()

    alias_match = searchable["canonical_id"].isin(alias_ids)
    results = searchable[name_match | ing_match | alias_match].drop_duplicates(subset=["canonical_id"])
    return results


def _pick_db():
    env = os.environ.get("DEMO_V13_DB")
    if env and Path(env).exists():
        return Path(env)
    # Prefer the repaired candidate when present (audit workflow), then previous.
    for cand in (Path("/tmp/opencode/demo_v13_new_fix.db"), Path("/tmp/opencode/demo_v13_new.db")):
        if cand.exists():
            return cand
    return ROOT / "demo_ui" / "demo_v13.db"


def test_synonym_paracetamol_acetaminophen_bidirectional():
    app = _load_app_module()
    db = _pick_db()
    conn = _db(db)
    has_cc = _db_has_col(conn, "concepts", "clinical_concept_id")
    # source-of-truth IDs
    paracetamol = {r[0] for r in conn.execute(
        "SELECT concept_id FROM concepts WHERE upper(preferred_name) LIKE '%PARACETAMOL%' OR upper(ingredients) LIKE '%PARACETAMOL%'"
    ).fetchall()}
    acet = {r[0] for r in conn.execute(
        "SELECT concept_id FROM concepts WHERE upper(preferred_name) LIKE '%ACETAMINOPHEN%' OR upper(ingredients) LIKE '%ACETAMINOPHEN%'"
    ).fetchall()}
    # same-clinical-concept acetaminophen concepts for the paracetamol-named rows
    same_cc_acet = set()
    if has_cc:
        shared_cc = conn.execute(
            "SELECT DISTINCT clinical_concept_id FROM concepts WHERE concept_id IN (%s)" % ",".join("?"*len(paracetamol)),
            tuple(paracetamol),
        ).fetchall()
        shared_cc = {r[0] for r in shared_cc if r[0]}
        if shared_cc:
            same_cc_acet = {r[0] for r in conn.execute(
                "SELECT concept_id FROM concepts WHERE clinical_concept_id IN (%s) AND (upper(ingredients) LIKE '%%ACETAMINOPHEN%%' OR upper(preferred_name) LIKE '%%ACETAMINOPHEN%%')" % ",".join("?"*len(shared_cc)),
                tuple(shared_cc),
            ).fetchall()}
    conn.close()

    res_para = _search_new(app, db, "PARACETAMOL")
    res_acet = _search_new(app, db, "ACETAMINOPHEN")
    got_para = set(res_para["canonical_id"])
    got_acet = set(res_acet["canonical_id"])

    # all 6 paracetamol-named concepts found by PARACETAMOL
    assert paracetamol.issubset(got_para)
    # acetaminophen concepts sharing same clinical concept are retrievable by PARACETAMOL
    assert same_cc_acet.issubset(got_para)
    # reverse: PARACETAMOL-named concepts retrievable by ACETAMINOPHEN
    assert paracetamol.issubset(got_acet)
    # no duplicate concept rows
    assert len(res_para) == len(got_para)
    assert len(res_acet) == len(got_acet)
    # sanity: we did not collapse to empty
    assert len(got_para) >= len(paracetamol)


def test_synonym_other_pairs_and_orthography():
    app = _load_app_module()
    db = _pick_db()
    conn = _db(db)

    def ids_like(col, term):
        return {r[0] for r in conn.execute(
            f"SELECT concept_id FROM concepts WHERE is_searchable=1 AND upper({col}) LIKE ?", (f"%{term}%",)
        ).fetchall()}

    salbutamol = ids_like('ingredients', 'SALBUTAMOL') | ids_like('preferred_name', 'SALBUTAMOL')
    aluminium = ids_like('ingredients', 'ALUMINIUM') | ids_like('preferred_name', 'ALUMINIUM')
    aluminum = ids_like('ingredients', 'ALUMINUM') | ids_like('preferred_name', 'ALUMINUM')
    sulphate = ids_like('ingredients', 'SULPHATE') | ids_like('preferred_name', 'SULPHATE')
    sulfate = ids_like('ingredients', 'SULFATE') | ids_like('preferred_name', 'SULFATE')
    conn.close()

    # SALBUTAMOL/ALBUTEROL bidirectional (only salbutamol exists in data; query albuterol must find it)
    got_sal = set(_search_new(app, db, "SALBUTAMOL")["canonical_id"])
    got_alb = set(_search_new(app, db, "ALBUTEROL")["canonical_id"])
    assert salbutamol.issubset(got_sal)
    assert salbutamol.issubset(got_alb)

    # Orthographic
    got_aluminium = set(_search_new(app, db, "ALUMINIUM")["canonical_id"])
    got_aluminum = set(_search_new(app, db, "ALUMINUM")["canonical_id"])
    assert aluminium.issubset(got_aluminium)
    assert aluminum.issubset(got_aluminum)
    assert aluminium.issubset(got_aluminum)
    assert aluminum.issubset(got_aluminium)

    got_sulphate = set(_search_new(app, db, "SULPHATE")["canonical_id"])
    got_sulfate = set(_search_new(app, db, "SULFATE")["canonical_id"])
    assert sulphate.issubset(got_sulphate)
    assert sulfate.issubset(got_sulfate)
    assert sulphate.issubset(got_sulfate)
    assert sulfate.issubset(got_sulphate)


def test_clinical_boundaries_and_eligibility():
    app = _load_app_module()
    db = _pick_db()
    conn = _db(db)
    has_cc = _db_has_col(conn, "concepts", "clinical_concept_id")

    # same clinical concept paracetamol/acetaminophen IV rows remain distinct concepts
    ids = ['C4_000268','C4_000269','C4_000270','C4_030154','C4_030155','C4_030156','C4_030157','C4_030158','C4_030159']
    if has_cc:
        rows = conn.execute(
            f"SELECT concept_id,clinical_concept_id,strength,form,route,is_searchable,search_visible FROM concepts WHERE concept_id IN ({','.join('?'*len(ids))})",
            ids,
        ).fetchall()
        assert len(rows) == 9
        # all share same clinical concept id
        assert len({r[1] for r in rows}) == 1
        # but concept_ids remain distinct (no merge)
        assert len({r[0] for r in rows}) == 9
        # clinical attributes unchanged
        assert {r[2] for r in rows} == {'10mg/1mL'}
        assert {r[3] for r in rows} == {'INJECTION'}
        assert {r[4] for r in rows} == {'INTRAVENOUS'}
    else:
        rows = conn.execute(
            f"SELECT concept_id,strength,form,route,is_searchable,search_visible FROM concepts WHERE concept_id IN ({','.join('?'*len(ids))})",
            ids,
        ).fetchall()
        assert len(rows) == 9
        assert len({r[0] for r in rows}) == 9
    # clinical attributes unchanged
    assert {r[2] for r in rows} == {'10mg/1mL'}
    assert {r[3] for r in rows} == {'INJECTION'}
    assert {r[4] for r in rows} == {'INTRAVENOUS'}

    # search does not return non-searchable concepts
    cur = conn.cursor()
    cur.execute("SELECT concept_id FROM concepts WHERE is_searchable=0 LIMIT 5")
    non_searchable = [r[0] for r in cur.fetchall()]
    conn.close()
    # a query that would match by id/name is irrelevant; ensure our search path filters
    res = _search_new(app, db, "ACETAMINOPHEN")
    got = set(res["canonical_id"])
    assert got.isdisjoint(set(non_searchable))

    # category filter still works
    res_drug = _search_new(app, db, "ACETAMINOPHEN", selected_categories={'drug'}, all_categories=False)
    res_food = _search_new(app, db, "ACETAMINOPHEN", selected_categories={'food'}, all_categories=False)
    assert len(res_drug) >= 1
    assert all(app.normalize_category(c) == 'drug' for c in res_drug['category'])
    assert len(res_food) == 0

    # no duplicate rows per concept
    assert len(res_drug) == res_drug['canonical_id'].nunique()


def test_persian_5htp_t3_z1_restored_and_iu_excluded():
    app = _load_app_module()
    db = _pick_db()
    conn = _db(db)

    # Persian acetaminophen alias restored for verified acetaminophen concepts.
    persian_rows = conn.execute("SELECT concept_id FROM aliases WHERE alias='استامینوفن'").fetchall()
    persian_ids = {r[0] for r in persian_rows}
    # must include all old-DB evidenced concepts (51) and same-ingredient paracetamol-named concepts
    assert 'C4_000245' in persian_ids
    assert 'C4_000268' in persian_ids  # acetaminophen IV (old evidenced)
    # paracetamol-named same-clinical acetaminophen concepts also get Persian alias (safe/consistent)
    assert 'C4_030154' in persian_ids
    # all Persian-aliased concepts are actually acetaminophen/paracetamol by ingredient/name
    for cid in persian_ids:
        row = conn.execute("SELECT preferred_name,ingredients FROM concepts WHERE concept_id=?", (cid,)).fetchone()
        blob = ((row[0] or '') + ' ' + (row[1] or '')).upper()
        assert ('ACETAMINOPHEN' in blob) or ('PARACETAMOL' in blob)

    got = set(_search_new(app, db, "استامینوفن")["canonical_id"])
    assert 'C4_000245' in got

    # 5-HTP restored for C4_000053 (ingredient identity 5-HYDROXYTRYPTOPHAN confirmed).
    has_5htp = conn.execute("SELECT 1 FROM aliases WHERE alias='5-HTP' AND concept_id='C4_000053'").fetchone()
    assert has_5htp is not None
    got_5htp = set(_search_new(app, db, "5-HTP")["canonical_id"])
    assert 'C4_000053' in got_5htp

    # T3/Z1 restored only for individually verified brand-alias concepts.
    assert conn.execute("SELECT 1 FROM aliases WHERE alias='T3' AND concept_id='C4_021909'").fetchone()
    assert conn.execute("SELECT 1 FROM aliases WHERE alias='Z1' AND concept_id='C4_003734'").fetchone()
    t3 = _search_new(app, db, "T3")
    z1 = _search_new(app, db, "Z1")
    assert 'C4_021909' in set(t3['canonical_id'])
    assert 'C4_003734' in set(z1['canonical_id'])

    # IU remains excluded (ambiguous short token; old brand noise). No IU alias rows.
    iu_rows = conn.execute("SELECT COUNT(*) FROM aliases WHERE upper(alias)='IU'").fetchone()[0]
    assert iu_rows == 0

    # Existing brand aliases remain searchable (old DB evidence).
    for brand, cid in [('VOLTAREN', 'C4_010541'), ('LASIX', 'C4_015108'), ('LIPITOR', 'C4_003193')]:
        assert conn.execute("SELECT 1 FROM aliases WHERE alias=? AND concept_id=?", (brand, cid)).fetchone()
        got_brand = set(_search_new(app, db, brand)["canonical_id"])
        assert cid in got_brand

    # TYLENOL must not become a generic ingredient synonym / alias.
    assert conn.execute("SELECT COUNT(*) FROM aliases WHERE upper(alias)='TYLENOL'").fetchone()[0] == 0
    assert len(_search_new(app, db, "TYLENOL")) == 0
    conn.close()


def test_db_invariants_vs_baseline():
    # compare temp rebuilt DB to real active DB for invariants
    active = ROOT / 'demo_ui' / 'demo_v13.db'
    new = Path(os.environ.get('DEMO_V13_DB', '/tmp/opencode/demo_v13_new_fix.db'))
    if not new.exists():
        new = Path('/tmp/opencode/demo_v13_new.db')
    if not active.exists() or not new.exists():
        return
    def load(path):
        conn=_db(path); cur=conn.cursor()
        d={}
        for t in ('concepts','variants','aliases'):
            cur.execute(f'SELECT COUNT(*) FROM {t}'); d[f'n_{t}']=cur.fetchone()[0]
        cur.execute('SELECT concept_id FROM concepts ORDER BY concept_id'); d['concept_ids']=[r[0] for r in cur.fetchall()]
        cur.execute('SELECT ws_code,concept_id FROM variants ORDER BY ws_code'); d['variant_map']=[(r[0],r[1]) for r in cur.fetchall()]
        cur.execute("SELECT COUNT(*) FROM variants v LEFT JOIN concepts c ON c.concept_id=v.concept_id WHERE c.concept_id IS NULL")
        d['orphan_variants']=cur.fetchone()[0]
        cur.execute("SELECT COUNT(*) FROM aliases a LEFT JOIN concepts c ON c.concept_id=a.concept_id WHERE c.concept_id IS NULL")
        d['orphan_aliases']=cur.fetchone()[0]
        cur.execute('PRAGMA table_info(concepts)'); d['cols']=[r[1] for r in cur.fetchall()]
        conn.close(); return d
    a=load(active); n=load(new)
    assert a['concept_ids']==n['concept_ids']
    assert a['variant_map']==n['variant_map']
    assert a['n_concepts']==n['n_concepts']
    assert a['n_variants']==n['n_variants']
    assert n['n_aliases'] >= a['n_aliases']  # additive
    assert n['orphan_variants']==0
    assert n['orphan_aliases']==0
    assert 'clinical_concept_id' in n['cols']
