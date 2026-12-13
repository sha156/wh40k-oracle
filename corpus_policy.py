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


def active_pdf_digest(path: Path) -> str | None:
    """Separate the reviewed historical bytes from unreviewed replacements before ingest."""
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    if digest in HISTORICAL_PDFS.values():
        return None
    if path.name.casefold() in HISTORICAL_PDFS:
        raise ValueError(f"Review replacement PDF before indexing: {path.name} ({digest})")
    return digest


def held_pdf(metadata: dict) -> bool:
    """Use the ingest boundary for older indexes, including entries without PDF hashes."""
    name = str(metadata.get("source", "")).replace("\\", "/").rsplit("/", 1)[-1].casefold()
    return name in HISTORICAL_PDFS or metadata.get("raw_pdf_sha256") in HISTORICAL_PDFS.values()


def check_incremental_sources(documents) -> None:
    """A legacy store cannot prove a held PDF was removed by refreshing unrelated documents."""
    for document in documents:
        if held_pdf(document.metadata):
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
