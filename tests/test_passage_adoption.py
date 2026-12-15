from collections import Counter
from hashlib import sha256
from types import SimpleNamespace

import pytest

import corpus_policy as policy


def test_december_register():
    sources = policy.passage_sources()
    rows = {key: row for source in sources.values() for key, row in source['chunks'].items()}
    assert len(sources) == 23 and len(rows) == 1438
    assert Counter(row['decision'] for row in rows.values()) == {
        'ADOPT': 94, 'HISTORY-ONLY': 999, 'LEGENDS-ONLY': 319, 'RETIRE': 22, 'EVENT-ONLY': 4}
    assert sum(row['decision'] == 'ADOPT' and row['page'] != row['verified_page']
               for row in rows.values()) == 17
    assert rows['731a6697-0b48-478a-bf49-ca1579a1b003']['decision'] == 'HISTORY-ONLY'
    assert [sum(row['decision'] == 'HISTORY-ONLY' for row in source['chunks'].values())
            for source in sources.values() if source['edition'] == '10'] == [74, 45]


@pytest.fixture
def reviewed(monkeypatch, tmp_path):
    from langchain_core.documents import Document

    source = next(s for s in policy.passage_sources().values() if s['listing'] == '43')
    pdf = tmp_path / source['filename']
    pdf.write_bytes(b'reviewed')
    digest = sha256(pdf.read_bytes()).hexdigest()
    chunks = {}
    docs = []
    for i, decision in enumerate(('ADOPT', 'EVENT-ONLY', 'LEGENDS-ONLY', 'HISTORY-ONLY', 'RETIRE')):
        text = f'needle {decision}'
        docs.append(Document(page_content=text, metadata=dict(source=str(pdf), book=source['book'],
                            page=i + 1, raw_pdf_sha256=digest, edition='11', layer='event')))
        row = dict(page=i + 1, decision=decision, text_sha256=sha256(text.encode()).hexdigest())
        if i < 2:
            row.update(verified_page=4, verified_page_sha256='a' * 64)
        chunks[str(i)] = row
    sample = dict(source, chunks=chunks, raw_pdf_sha256=digest, revision_date='2026-08-26')
    monkeypatch.setattr(policy, 'passage_sources', lambda: {pdf.name.casefold(): sample})
    return pdf, docs, sample


def test_rebuild_binds_page_text_and_pdf_before_assigning_uuid(reviewed):
    pdf, docs, source = reviewed
    selected = policy.reviewed_chunks(pdf, docs)
    assert [doc.id for doc in selected] == ['0', '1', '2']
    assert selected[0].metadata['page'] == 4
    assert selected[0].metadata['source'] == source['url']
    assert selected[2].metadata['status'] == 'historical'
    assert selected[2].metadata['effective_date'] == '2026-08-26'
    pdf.write_bytes(b'replacement')
    with pytest.raises(ValueError, match='Review'):
        policy.active_pdf_digest(pdf)


@pytest.mark.parametrize('drift', ['text', 'page', 'missing', 'extra'])
def test_rebuild_reopens_changed_passages(reviewed, drift):
    pdf, docs, _ = reviewed
    if drift == 'text':
        docs[0].page_content += ' revised'
    if drift == 'page':
        docs[0].metadata['page'] += 1
    if drift == 'missing':
        docs.pop()
    if drift == 'extra':
        docs.append(docs[0])
    with pytest.raises(ValueError, match='Review'):
        policy.reviewed_chunks(pdf, docs)


def test_warm_scope_and_legacy_store_cannot_leak(reviewed, monkeypatch, tmp_path):
    pytest.importorskip('streamlit')
    import app
    from agent.tools import rag_search
    from tests.test_source_retrieval_scope import QueryOnlyEmbedding

    monkeypatch.setattr(app, '_DB_PATH', tmp_path / 'absent')
    monkeypatch.setattr(app, 'chinese_tokenize', str.split)
    monkeypatch.setattr(app, 'expand_query', lambda text: text)
    pdf, raw, source = reviewed
    docs = policy.reviewed_chunks(pdf, raw)
    docs += raw[3:]
    store = app.FAISS.from_embeddings([(d.page_content, [float(i)]) for i, d in enumerate(docs)],
                                      QueryOnlyEmbedding(), metadatas=[d.metadata for d in docs],
                                      ids=[str(i) for i in range(len(docs))])
    cached = SimpleNamespace(docs=list(store.docstore._dict.values()))
    monkeypatch.setattr(app, 'load_resources', lambda: (None, store, None, None))

    def search(scope='general'):
        errors = []
        hits = app.hybrid_retrieve('needle', store, cached, None, [source['book']], errors, scope=scope)
        assert not errors
        return {hit['scope'] for hit in hits}

    assert search('event_dominatus') == {'general', 'event_dominatus'}
    assert search('legends') == {'general', 'legends'}
    assert search('event_teams') == search() == {'general'}
    assert len(app.build_bm25(store).docs) == 1
    assert len(rag_search('needle', app, scope='event_dominatus')['passages']) == 2
    assert len(rag_search('needle', app)['passages']) == 1
    store.docstore.search('0').page_content += ' drift'
    assert not search()
    assert app.build_bm25(store) is None
    store.docstore.search('1').metadata.update(scope='general')
    assert not search('event_dominatus')


def test_exact_rebuild_keeps_distinct_card_vectors_and_ids(tmp_path):
    from ingest import Document, FAISS, RebuildVectors, build_faiss_with_progress
    from langchain_core.embeddings import Embeddings

    class Offline(Embeddings):
        def embed_query(self, text):
            raise AssertionError

        def embed_documents(self, texts):
            raise AssertionError

    metadata = [dict(book='shared', canonical_id=key) for key in ('one', 'two')]
    original = FAISS.from_embeddings([('same', [1.0]), ('same', [2.0])], Offline(),
                                     metadatas=metadata, ids=['first', 'second'])
    original.save_local(str(tmp_path))
    reused = RebuildVectors(tmp_path)
    docs = [Document(page_content='same', metadata=meta) for meta in reversed(metadata)]
    rebuilt = build_faiss_with_progress(docs, reused)
    assert rebuilt.index_to_docstore_id == original.index_to_docstore_id
    for pos in range(2):
        assert rebuilt.index.reconstruct(pos).tolist() == original.index.reconstruct(pos).tolist()
    docs[0].page_content = 'changed'
    with pytest.raises(ValueError, match='Missing exact vector'):
        build_faiss_with_progress(docs, reused)
