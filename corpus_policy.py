"""Persistent source retirement, shared by raw and derived ingestion paths.

Retired files can remain in an excluded archive, but copying their PDF or
refined cache back must not silently restore them to the active corpus.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
from pathlib import Path


HISTORICAL_PDFS = {
    "faction pack adeptus custodes.pdf": "2bd44272dd4abb2c4e44b77ecb3bac55cb21d14f3be9312ee4ca2591b8112427",
    "faction pack black templars.pdf": "9cba4d7699499c58e71062182a8eb0639f7caee7171a1e41cea9316b2c0550e2",
    "faction pack blood angels.pdf": "75aad2a44b40db3dbc6c0fa7786d1a7c76f878f34f15aa7e69b9b80d66caeed1",
    "faction pack dark angels.pdf": "b33b79c207d910a8e6aec4abfa8042507154e7ff17cb88d8e9a77d4c02c78bb1",
    "faction pack deathwatch.pdf": "698b7063a71e3f10301aab1498effcb88ad2be41f3f491e24737c2abc9f988ce",
    "faction pack orks.pdf": "2c15bcd7dde77ad2e3656175410516135f52d6874577e27769d76394f763f7d1",
    "faction pack space wolves.pdf": "0d3424b0c258b3faa11b82b45eba709c11b3380e43bc1b24f3a66edc2bd8fc72",
    "faction pack space-marines.pdf": "f1f96c0a3dda8dfc2d5686b4aa60e7959697651edbc51f5a344439ff6ac1a1f9",
}


@lru_cache(maxsize=1)
def passage_sources():
    policy = json.loads(Path(__file__).with_name('corpus_passages.json').read_bytes())
    if policy['version'] != 1:
        raise ValueError('Unsupported corpus passage policy')
    return {source['filename'].casefold(): source for source in policy['sources']}


def _citation(source, key, row):
    scope = {'ADOPT': 'general', 'LEGENDS-ONLY': 'legends',
             'EVENT-ONLY': 'event_dominatus'}[row['decision']]
    metadata = dict(passage_id=key, book=source['book'], listing_id=source['listing'],
                    locale='en', raw_pdf_sha256=source['raw_pdf_sha256'], scope=scope)
    if 'verified_page' in row:
        metadata.update(status='current', effective_date='2026-12-09', source=source['url'],
                        page=row['verified_page'], sha256=source['sha256'],
                        source_page_sha256=row['verified_page_sha256'])
    elif scope == 'legends' and source['revision_date']:
        metadata.update(status='historical', effective_date=source['revision_date'],
                        source=source['filename'], page=row['page'])
    else:
        raise ValueError(f'Review missing passage citation: {key}')
    return metadata


def reviewed_chunks(path, chunks):
    """Rebind random legacy UUIDs only after checking the complete processed inventory."""
    source = passage_sources().get(path.name.casefold())
    if not source:
        return chunks
    by_location = {(row['page'], row['text_sha256']): (key, row)
                   for key, row in source['chunks'].items()}
    selected = []
    for doc in chunks:
        location = (doc.metadata['page'], hashlib.sha256(doc.page_content.encode()).hexdigest())
        if location not in by_location or doc.metadata['raw_pdf_sha256'] != source['raw_pdf_sha256']:
            raise ValueError(f'Review changed passage in {path.name}, page {location[0]}')
        key, row = by_location.pop(location)
        if row['decision'] in ('HISTORY-ONLY', 'RETIRE'):
            continue
        doc.id = key
        doc.metadata['original_source'] = str(path)
        doc.metadata.update(_citation(source, key, row))
        selected.append(doc)
    if by_location or len(chunks) != len(source['chunks']):
        raise ValueError(f'Review incomplete passage inventory: {path.name}')
    return selected


@lru_cache(maxsize=1)
def _passage_index(get_sources):
    sources = get_sources().values()
    return ({key: (source, row) for source in sources for key, row in source['chunks'].items()},
            {source['raw_pdf_sha256'] for source in sources}, {source['book'] for source in sources})


def valid_passage(doc, key=None):
    """Verify actual text and store key even when a cached document carries old metadata."""
    rows, _, _ = _passage_index(passage_sources)
    identity = doc.metadata.get('passage_id')
    if identity is None:
        return key not in rows and getattr(doc, 'id', None) not in rows
    if identity not in rows or (key is not None and key != identity):
        return False
    _, row = rows[identity]
    return hashlib.sha256(doc.page_content.encode()).hexdigest() == row['text_sha256']


def active_pdf_digest(path: Path) -> str | None:
    """Separate the reviewed historical bytes from unreviewed replacements before ingest."""
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest in HISTORICAL_PDFS.values():
        return None
    if path.name.casefold() in HISTORICAL_PDFS:
        raise ValueError(f"Review replacement PDF before indexing: {path.name} ({digest})")
    source = passage_sources().get(path.name.casefold())
    if source and digest != source['raw_pdf_sha256']:
        raise ValueError(f'Review replacement PDF before indexing: {path.name} ({digest})')
    if not source and digest in _passage_index(passage_sources)[1]:
        raise ValueError(f'Review renamed PDF before indexing: {path.name}')
    return digest


def held_pdf(metadata: dict) -> bool:
    """Use the ingest boundary for older indexes, including entries without PDF hashes."""
    name = str(metadata.get("source", "")).replace("\\", "/").rsplit("/", 1)[-1].casefold()
    raw = metadata.get('raw_pdf_sha256')
    if name in HISTORICAL_PDFS or raw in HISTORICAL_PDFS.values():
        return True
    rows, hashes, books = _passage_index(passage_sources)
    if 'passage_id' not in metadata:
        return name in passage_sources() or raw in hashes or metadata.get('book') in books
    key = metadata['passage_id']
    if key not in rows:
        return True
    source, row = rows[key]
    if row['decision'] in ('HISTORY-ONLY', 'RETIRE'):
        return True
    return any(metadata.get(field) != value for field, value in _citation(source, key, row).items())


def check_incremental_sources(documents) -> None:
    """A legacy store cannot prove a held PDF was removed by refreshing unrelated documents."""
    for document in documents:
        if held_pdf(document.metadata) or not valid_passage(document):
            name = document.metadata.get("source", "")
            raise ValueError(f"Historical or unverified PDF in input index, rebuild on a copy: {name}")


@lru_cache(maxsize=1)
def _policy() -> dict:
    # Missing/malformed policy must fail closed rather than resurrect sources.
    policy = json.loads(Path(__file__).with_name("corpus_policy.json").read_text(encoding="utf-8"))
    for key in ("excluded_stems", "excluded_book_names", "retired_alias_spellings"):
        values = policy[key]
        if not isinstance(values, list) or any(
                not isinstance(s, str) or not s.strip() for s in values):
            raise ValueError(f"corpus_policy.{key} must contain nonempty strings")
        policy[key] = frozenset(s.casefold() for s in values)
    return policy


def is_excluded_source(source: str | Path) -> bool:
    """Match exact PDF stems or cache directory components on either OS."""
    parts = str(source).replace("\\", "/").split("/")
    excluded = _policy()["excluded_stems"]
    return any((part[:-4] if part.lower().endswith(".pdf") else part).casefold() in excluded
               for part in parts)


def is_excluded_book(book: str | Path) -> bool:
    """Match a source path/stem or an exact recorded metadata book label.

    Shortened book labels are scoped to this metadata API, never applied to
    path components, unit names or canonical IDs. No substring/version guessing.
    """
    return (is_excluded_source(book)
            or str(book).casefold() in _policy()["excluded_book_names"])


def require_active_source(source: str | Path) -> None:
    if is_excluded_source(source):
        raise ValueError(f"Source retired by corpus_policy.json: {source}")


def retired_alias_spellings() -> frozenset[str]:
    """Audited lost alias spellings, solely to prevent fuzzy identity swaps.

    These are not source exclusions or assertions that a unit does not exist.
    Resolvers must check surviving exact identities before consulting this set.
    """
    return _policy()["retired_alias_spellings"]
