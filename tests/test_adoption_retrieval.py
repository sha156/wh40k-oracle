"""Ordinary retrieval must not act as the staged corpus's scope selector."""
from types import SimpleNamespace

import pytest

pytest.importorskip("streamlit", reason="Full retrieval stack is local-only")
import app
from tests.test_source_retrieval_scope import QueryOnlyEmbedding, manifest


def packet(**changes):
    return {"listing_id": "42", "book": "Current Rules", "source": "general.pdf",
            "locale": "en", "scope": "general", "status": "current", "layer": "rules",
            "edition": "11", "page": 1, **changes}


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
