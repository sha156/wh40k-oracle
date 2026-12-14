"""Ordinary retrieval must not act as the staged corpus's scope selector."""
import sqlite3
from types import SimpleNamespace

import pytest

pytest.importorskip("streamlit", reason="Full retrieval stack is local-only")
import app
from tests.test_source_retrieval_scope import QueryOnlyEmbedding, manifest


def packet(**changes):
    return {"listing_id": "42", "book": "Current Rules", "source": "general.pdf",
            "locale": "en", "scope": "general", "status": "current", "layer": "rules",
            "edition": "11", "page": 1, **changes}


@pytest.fixture
def title_search(tmp_path, monkeypatch):
    database = tmp_path / "lookup.sqlite"
    with sqlite3.connect(database) as conn:
        conn.executescript("""
            CREATE TABLE units(id, name_en, name_zh, faction_id, points_json);
            CREATE TABLE aliases(alias, canonical_id);
            CREATE TABLE source_archived_units(name_en, name_zh);
            CREATE TABLE unit_zh_detail(canonical_id, name_zh, faction_zh);
            CREATE TABLE blacklibrary_detail_identity(canonical_id, source_id, source_name_en,
                source_faction_zh, canonical_name_en, faction_id);
            INSERT INTO units VALUES ('one','Wardens','守望者','A','{"mfm":{"current":true}}');
            INSERT INTO aliases VALUES ('金甲守卫','one');
            INSERT INTO unit_zh_detail VALUES ('one','守望者','甲');
            INSERT INTO blacklibrary_detail_identity VALUES ('one','123','WARDENS','甲','Wardens','A');
        """)
    monkeypatch.setattr(app, "_DB_PATH", database)
    monkeypatch.setattr(app, "_CORPUS_MANIFEST", manifest())
    monkeypatch.setattr(app, "RERANK_TOP_N", 3)
    monkeypatch.setattr(app, "RULES_FLOOR_K", 1)
    monkeypatch.setattr(app, "expand_query", lambda text: text + "（守望者 Wardens）")

    def search(query, *, reranker=None, duplicate=False, unindexed=False, shared_text=False, **changes):
        target = dict(source="blacklibrary", book="黑图书馆", canonical_id="one", source_id="123",
                      source_name_en="WARDENS", source_faction_zh="甲", canonical_name_en="Wardens",
                      faction_id="A", unit="守望者", layer="codex-base")
        other = dict(target, canonical_id="another", unit="其他")
        target.update(changes)
        metadata = [packet(), other, dict(book="Faction Pack Active", source="pack.pdf"), target]
        vectors = [("rule", [0.0]), ("other", [1.0]), ("update", [2.0]),
                   ("other" if shared_text else "target", [3.0])]
        if shared_text:
            metadata.append(dict(other, canonical_id="third"))
            vectors.append(("third", [2.5]))
        if duplicate:
            metadata.append(dict(target))
            vectors.append(("second copy", [4.0]))
        store = app.FAISS.from_embeddings(vectors, QueryOnlyEmbedding(), metadatas=metadata)
        if unindexed:
            store.index_to_docstore_id.pop(3)
        errors = []
        hits = app.hybrid_retrieve(query, store, None, reranker, errors=errors)
        assert not errors
        return [hit["text"] for hit in hits]

    return database, search


@pytest.mark.parametrize("query", ["金甲守卫的移动力是多少？", "守望者（Wardens）的属性", "WARDENS’ stats"])
def test_verified_title_only_reorders_blacklibrary_slots(title_search, query):
    _, search = title_search
    assert search(query) == ["rule", "target", "update"]


def test_exact_indexed_card_can_miss_both_retrieval_cutoffs(title_search, monkeypatch):
    _, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 3)
    assert search("金甲守卫的属性") == ["rule", "target", "update"]


@pytest.mark.parametrize("changes", [
    {"duplicate": True}, {"unindexed": True}, {"source_faction_zh": "乙"},
    {"status": "historical", "effective_date": "2026-06-13"}, {"listing_id": "17", "scope": "matched_play"},
])
def test_direct_title_cannot_reintroduce_unavailable_cards(title_search, monkeypatch, changes):
    _, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 3)
    assert search("金甲守卫的属性", **changes) == ["rule", "other", "update"]


def test_duplicate_outside_candidate_pool_blocks_title_move(title_search, monkeypatch):
    _, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 4)
    assert search("金甲守卫的属性", duplicate=True) == ["rule", "other", "update"]


def test_direct_title_does_not_duplicate_a_shared_faction_body(title_search, monkeypatch):
    _, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 4)
    monkeypatch.setattr(app, "RERANK_TOP_N", 4)
    assert search("金甲守卫的属性", shared_text=True) == ["rule", "other", "update", "third"]


def test_exact_card_cannot_displace_a_rule_when_no_card_ranked(title_search, monkeypatch):
    _, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 1)
    assert search("金甲守卫的属性") == ["rule"]


def test_explicit_ranking_and_duplicate_records_keep_original_order(title_search):
    _, search = title_search
    reranker = SimpleNamespace(rerank=lambda request: request.passages)
    assert search("守望者的属性", reranker=reranker) == ["rule", "other", "update"]
    assert search("守望者的属性", duplicate=True) == ["rule", "other", "update"]


@pytest.mark.parametrize("query", [
    "金甲的属性", "其他的属性", "守望者（Other）的属性", "守望者与其他的属性", "守望者的属性和其他的属性",
    "Compare Wardens and Others", "Wardens' stats and other units",
])
def test_expansion_fragments_and_comparisons_cannot_promote_a_title(title_search, query):
    _, search = title_search
    assert search(query) == ["rule", "other", "update"]


@pytest.mark.parametrize(("statement", "title"), [
    ("INSERT INTO units VALUES ('hidden','Other','金甲守卫','B',NULL)", "金甲守卫"),
    ("INSERT INTO aliases VALUES ('金甲守卫','hidden')", "金甲守卫"),
    ("INSERT INTO source_archived_units VALUES ('Retired','金甲守卫')", "金甲守卫"),
    ("INSERT INTO aliases VALUES ('打击小队','one')", "打击小队"),
    ("UPDATE units SET points_json='{\"mfm\":{\"current\":false}}'", "金甲守卫"),
    ("UPDATE units SET points_json='invalid'", "金甲守卫"),
    ("UPDATE units SET faction_id='B'", "金甲守卫"),
    ("DROP TABLE blacklibrary_detail_identity", "金甲守卫"),
])
def test_missing_or_conflicting_identity_keeps_original_order(title_search, statement, title):
    database, search = title_search
    with sqlite3.connect(database) as conn:
        conn.execute(statement)
    assert search(title + "的属性") == ["rule", "other", "update"]


@pytest.mark.parametrize("field", [
    "source_id", "source_name_en", "source_faction_zh", "faction_id", "canonical_name_en", "unit",
])
def test_stale_index_identity_cannot_win_a_title_match(title_search, field):
    _, search = title_search
    assert search("金甲守卫的属性", **{field: "mismatch"}) == ["rule", "other", "update"]


@pytest.mark.parametrize("books", [None, ["Current Rules"]])
def test_legacy_pdf_hold_precedes_sparse_and_dense_ranking(monkeypatch, books):
    from corpus_policy import HISTORICAL_PDFS

    monkeypatch.setattr(app, "_CORPUS_MANIFEST", manifest())
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    monkeypatch.setattr(app, "expand_query", lambda text: text)
    metadata = []
    for name, digest in HISTORICAL_PDFS.items():
        metadata.extend([
            dict(book="Current Rules", source="data\\" + name.upper()),
            dict(book="Current Rules", source="data/" + name, raw_pdf_sha256="unreviewed"),
            dict(book="Current Rules", source="renamed.pdf", raw_pdf_sha256=digest),
        ])
    valid = dict(book="Current Rules", source="data/Other Faction Pack Orks.pdf")
    texts = [("withheld", [0.0])] * len(metadata) + [("permitted", [10.0])]
    store = app.FAISS.from_embeddings(texts, QueryOnlyEmbedding(), metadatas=[*metadata, valid])
    cached = SimpleNamespace(docs=list(store.docstore._dict.values()))
    sparse = app._scoped_bm25(store, cached, books)
    assert [doc.page_content for doc in sparse.docs] == ["permitted"]
    errors = []
    hits = app.hybrid_retrieve("withheld", store, cached, None, books, errors)
    assert not errors and [hit["text"] for hit in hits] == ["permitted"]
    assert all(not app._eligible_source(record, manifest(), books) for record in metadata)


@pytest.mark.parametrize("books", [None, ["黑图书馆"]])
def test_explicit_book_never_reactivates_quarantined_translations(books):
    source = dict(book="黑图书馆", source="blacklibrary", unit="工造修士")
    historical = dict(source, canonical_id="000000148", source_id="2904")
    misattributed = dict(source, canonical_id="000001396", source_id="598", faction_id="AM")
    adm = dict(misattributed, canonical_id="000000840", faction_id="AdM")
    for entry in (source, historical, misattributed, adm):
        assert not app._eligible_source(entry, manifest(), books)
    corrected_adm = dict(adm, ability_policy="english_only", source_faction_zh="机械修会")
    corrected_am = dict(misattributed, source_id="214", ability_policy="english_only", source_faction_zh="星界军")
    for corrected, wrong in ((corrected_adm, "星界军"), (corrected_am, "机械修会")):
        assert app._eligible_source(corrected, manifest(), books)
        assert not app._eligible_source(dict(corrected, source_faction_zh=wrong), manifest(), books)
        assert not app._eligible_source(dict(corrected, source_faction_zh=None), manifest(), books)


@pytest.mark.parametrize("books", [None, ["黑图书馆"]])
def test_row17_translation_excluded_before_sparse_and_dense_ranking(title_search, monkeypatch, books):
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    base = dict(book="黑图书馆", source="blacklibrary", layer="codex-base")
    held = [
        dict(base, canonical_id="000004134", source_id="1052", faction_id="QT", unit="毁灭者骑士"),
        dict(base, canonical_id="000004134"),
        dict(base, source_id=1052),
        dict(base, unit="毁灭者骑士"),
    ]
    allowed = dict(base, canonical_id="one", unit="守望者")
    vectors = [("withheld", [0.0])] * len(held) + [("allowed", [10.0])]
    store = app.FAISS.from_embeddings(vectors, QueryOnlyEmbedding(), metadatas=[*held, allowed])
    cached = SimpleNamespace(docs=list(store.docstore._dict.values()))
    assert [doc.page_content for doc in app._scoped_bm25(store, cached, books).docs] == ["allowed"]
    search = store.index.search
    selections = []

    def observe(query, count, *, params=None):
        selections.append([pos for pos in range(len(vectors)) if params is None or params.sel.is_member(pos)])
        return search(query, count, params=params)

    monkeypatch.setattr(store.index, "search", observe)
    errors = []
    hits = app.hybrid_retrieve("withheld", store, cached, None, books, errors)
    assert selections == [[len(held)]]
    assert not errors and [hit["text"] for hit in hits] == ["allowed"]
    assert len(store.docstore._dict) == len(vectors)


@pytest.mark.parametrize("books", [None, ["黑图书馆"]])
@pytest.mark.parametrize("revision", ["rule", "profile", "archived"])
def test_old_store_obeys_current_translation_scope(title_search, monkeypatch, books, revision):
    from db_compile.lifecycle import Lifecycle

    database, _ = title_search
    with sqlite3.connect(database) as conn:
        if revision == "rule":
            conn.executescript("CREATE TABLE official_rule_revisions(unit_id);"
                               "INSERT INTO official_rule_revisions VALUES ('one');")
        elif revision == "profile":
            conn.executescript("CREATE TABLE official_profile_revisions(unit_id,section);"
                               "INSERT INTO official_profile_revisions VALUES ('one','weapons');")
        else:
            monkeypatch.setattr(Lifecycle, "archived_unit_ids", lambda self, conn: {"one"})
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    legacy = dict(book="黑图书馆", source="blacklibrary", unit="守望者", layer="codex-base")
    metadata = [legacy, dict(legacy, canonical_id="one"), dict(legacy, canonical_id="another")]
    if revision == "profile":
        metadata.append(dict(legacy, canonical_id="one", omitted_profile_sections=["weapons"]))
    expected = ["independent"] + (["revised"] if revision == "profile" else [])
    vectors = [(text, [float(pos)]) for pos, text in enumerate(["legacy", "obsolete", *expected])]
    store = app.FAISS.from_embeddings(vectors, QueryOnlyEmbedding(), metadatas=metadata)
    cached = SimpleNamespace(docs=list(store.docstore._dict.values()))
    search = store.index.search
    selections = []

    def observe(query, count, *, params=None):
        selections.append([pos for pos in range(len(metadata)) if params is None or params.sel.is_member(pos)])
        return search(query, count, params=params)

    monkeypatch.setattr(store.index, "search", observe)
    errors = []
    hits = app.hybrid_retrieve("obsolete", store, cached, None, books, errors)
    assert selections == [list(range(2, len(metadata)))]
    assert not errors and {hit["text"] for hit in hits} == set(expected)


def test_revised_card_cannot_return_through_exact_title_preference(title_search, monkeypatch):
    database, search = title_search
    monkeypatch.setattr(app, "FAISS_TOP_K", 3)
    assert search("金甲守卫的属性") == ["rule", "target", "update"]
    with sqlite3.connect(database) as conn:
        conn.executescript("CREATE TABLE official_rule_revisions(unit_id);"
                           "INSERT INTO official_rule_revisions VALUES ('one');")
    assert search("金甲守卫的属性") == ["rule", "other", "update"]


def test_profile_change_invalidates_cached_hits_without_rebuilding_the_store(title_search, monkeypatch):
    database, _ = title_search
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    source = dict(book="黑图书馆", source="blacklibrary", canonical_id="one", unit="守望者")
    metadata = [dict(source, omitted_profile_sections=value) for value in
                (["stats"], "weapons", ["weapons", {}], ["weapons"])]
    vectors = [(text, [float(pos)]) for pos, text in enumerate(["wrong", "string", "malformed", "current"])]
    store = app.FAISS.from_embeddings(vectors, QueryOnlyEmbedding(), metadatas=metadata)
    sparse = app.build_bm25(store)
    assert len(sparse.docs) == 4
    with sqlite3.connect(database) as conn:
        conn.executescript("CREATE TABLE official_profile_revisions(unit_id,section);"
                           "INSERT INTO official_profile_revisions VALUES ('one','weapons');")
    errors = []
    hits = app.hybrid_retrieve("wrong", store, sparse, None, errors=errors)
    assert not errors and [hit["text"] for hit in hits] == ["current"]
    assert len(sparse.docs) == store.index.ntotal == 4


@pytest.mark.parametrize("books", [None, ["黑图书馆"]])
def test_scoped_bm25_reuses_only_unchanged_eligible_documents(monkeypatch, books):
    monkeypatch.setattr(app, "_CORPUS_MANIFEST", manifest())
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    records = [dict(source="blacklibrary", book="黑图书馆", canonical_id=uid)
               for uid in ("one", "two", "three")]
    store = app.FAISS.from_embeddings([("first", [0.0]), ("second", [1.0]), ("third", [2.0])],
                                     QueryOnlyEmbedding(), metadatas=records)
    app._build_bm25.clear()
    try:
        full = app.build_bm25(store)

        def select(excluded):
            return app._scoped_bm25(store, full, books, eligible_source=lambda meta: meta["canonical_id"] != excluded)

        first = select("one")
        assert [doc.page_content for doc in first.docs] == ["second", "third"]
        assert select("one") is first
        second = select("two")
        assert [doc.page_content for doc in second.docs] == ["first", "third"]
        assert select("two") is second
        target = store.docstore._dict[store.index_to_docstore_id[0]]
        target.page_content = "revised"
        replaced = select("two")
        assert replaced is not second and replaced.docs[0].page_content == "revised"
        target.metadata["unit"] = "更新"
        relabeled = select("two")
        assert relabeled is not replaced and relabeled.docs[0].metadata["unit"] == "更新"
        app._build_bm25.clear()
        assert select("two") is not relabeled
    finally:
        app._build_bm25.clear()


def test_replacement_store_with_unchanged_manifest_cannot_reuse_stale_sparse_hits(monkeypatch):
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    monkeypatch.setattr(app, "_CORPUS_MANIFEST", manifest())
    original = app.Document(page_content="previous", metadata=packet())
    current = app.Document(page_content="replacement", metadata=packet())
    store = SimpleNamespace(docstore=SimpleNamespace(_dict={"same-key": original}))
    app._build_bm25.clear()
    try:
        prior = app.build_bm25(store)
        assert prior is app.build_bm25(store)
        store.docstore._dict["same-key"] = current
        refreshed = app.build_bm25(store)
        assert [doc.page_content for doc in refreshed.docs] == ["replacement"]
        assert [doc.page_content for doc in app._scoped_bm25(store, prior, None).docs] == ["replacement"]
        store.docstore._dict["same-key"] = app.Document(page_content="replacement", metadata=packet(scope="preview"))
        assert app.build_bm25(store) is None
        assert app._scoped_bm25(store, refreshed, None) is None
    finally:
        app._build_bm25.clear()


@pytest.mark.parametrize("books", [None, ["Current Rules"]])
def test_packet_policy_precedes_book_and_manifest_overrides(books):
    reviewed = manifest()
    assert app._eligible_source(packet(), reviewed, books)
    for scope in ("history", "legends", "matched_play", "event_teams", "errata", "points",
                  "imperial_armour", "preview", "future_scope", None, []):
        assert not app._eligible_source(packet(scope=scope), reviewed, books)
    for status in ("preview", "historical", "carry_forward", "unknown", None, []):
        assert not app._eligible_source(packet(status=status), reviewed, books)
    for missing in ("status", "scope"):
        incomplete = packet()
        del incomplete[missing]
        assert not app._eligible_source(incomplete, reviewed, books)
    assert app._eligible_source({"book": "Current Rules", "scope": "core rules"}, reviewed, books)


@pytest.mark.parametrize("books", [None, ["Current Rules"]])
def test_packet_filtered_before_distance_and_term_statistics(monkeypatch, books):
    monkeypatch.setattr(app, "_CORPUS_MANIFEST", {"defaults": {}, "books": {}, "prefixes": []})
    monkeypatch.setattr(app, "FAISS_TOP_K", 1)
    monkeypatch.setattr(app, "RULES_FLOOR_K", 1)
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    metadata = [packet(scope="errata", page=page) for page in range(250)] + [packet()]
    texts = [("restricted", [0.0])] * 250 + [("allowed", [10.0])]
    store = app.FAISS.from_embeddings(texts, QueryOnlyEmbedding(), metadatas=metadata)
    search = store.index.search
    selections = []

    def observe(query, count, *, params=None):
        selections.append([pos for pos in range(len(metadata)) if params.sel.is_member(pos)])
        return search(query, count, params=params)

    monkeypatch.setattr(store.index, "search", observe)
    unfiltered = SimpleNamespace(docs=list(store.docstore._dict.values()))
    sparse = app._scoped_bm25(store, unfiltered, books)
    assert [doc.page_content for doc in sparse.docs] == ["allowed"]
    assert sparse.vectorizer.corpus_size == 1
    errors = []
    hits = app.hybrid_retrieve("restricted", store, unfiltered, None, books, errors)
    assert not errors and [hit["text"] for hit in hits] == ["allowed"]
    assert selections == [[250]] * (1 if books else 2)


def test_preview_does_not_disable_build_or_procedural_lookup(monkeypatch):
    denied = app.Document(page_content="preview", metadata=packet(scope="preview", status="preview"))
    allowed = app.Document(page_content="allowed", metadata=packet())
    store = SimpleNamespace(docstore=SimpleNamespace(_dict={0: denied, 1: allowed}))
    monkeypatch.setattr(app, "chinese_tokenize", str.split)
    app._build_bm25.clear()
    try:
        assert [doc.page_content for doc in app.build_bm25(store).docs] == ["allowed"]
    finally:
        app._build_bm25.clear()

    def select_docs(store, include, anchors, select):
        return [doc for doc in store.docstore._dict.values() if include(doc.metadata)]

    monkeypatch.setattr(app._PROCEDURAL_SECTIONS, "supporting_blocks", select_docs)
    assert app.procedural_support(store, [], None) == [allowed]
