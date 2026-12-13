"""Retired content cannot return through PDF or derived-cache entry points."""
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from corpus_policy import is_excluded_source, require_active_source

RETIRED = "沃坦联盟CODEX-双子星版 V1.30"


def test_historical_pdf_check_binds_bytes_and_requires_review_on_replacement(tmp_path, monkeypatch):
    import corpus_policy

    historical = b"archived edition"
    digest = hashlib.sha256(historical).hexdigest()
    monkeypatch.setattr(corpus_policy, "HISTORICAL_PDFS", {"edition.pdf": digest})
    duplicate = tmp_path / "renamed.pdf"
    duplicate.write_bytes(historical)
    assert corpus_policy.active_pdf_digest(duplicate) is None
    replacement = tmp_path / "Edition.pdf"
    replacement.write_bytes(b"changed edition")
    with pytest.raises(ValueError, match="Review replacement"):
        corpus_policy.active_pdf_digest(replacement)
    unrelated = tmp_path / "Another Edition.pdf"
    unrelated.write_bytes(b"unrelated")
    assert corpus_policy.active_pdf_digest(unrelated) == hashlib.sha256(b"unrelated").hexdigest()


def test_incremental_index_cannot_retain_held_or_unverified_legacy_pdfs():
    from corpus_policy import HISTORICAL_PDFS, check_incremental_sources

    for filename, digest in HISTORICAL_PDFS.items():
        for metadata in ({"source": "data\\" + filename.upper()}, {"source": "data/" + filename},
                         {"source": "renamed.pdf", "raw_pdf_sha256": digest}):
            with pytest.raises(ValueError, match="rebuild on a copy"):
                check_incremental_sources([SimpleNamespace(metadata=metadata)])
    check_incremental_sources([SimpleNamespace(metadata={"source": "blacklibrary"}),
                               SimpleNamespace(metadata={"source": "data/Other Faction Pack Orks.pdf"})])


@pytest.mark.parametrize("source", [RETIRED, f"data/{RETIRED}.pdf",
    f"D:\\Project\\py\\RAG\\data\\{RETIRED}.PDF", f"data_refined/{RETIRED}/page_001.md"])
def test_retirement_matches_raw_and_derived_paths(source):
    assert is_excluded_source(source)
    with pytest.raises(ValueError, match="Source retired"):
        require_active_source(source)


@pytest.mark.parametrize("source", ["data/Faction Pack Leagues Of Votann.pdf",
    "data/官方中文/沃坦联盟.pdf", "blacklibrary", "data/Imperial Knights.pdf"])
def test_allowed_sources_are_preserved(source):
    assert not is_excluded_source(source)


def test_reintroduced_cache_cannot_supply_aliases_or_entities(tmp_path):
    from db_compile.aliases import harvest_bilingual_pairs
    from wiki_compile.extract import extract_book
    retired = tmp_path / RETIRED
    retired.mkdir()
    (retired / "page_001.md").write_text("## 旧名称 OLD UNIT\nOld rules.", encoding="utf-8")
    allowed = tmp_path / "Official Source"
    allowed.mkdir()
    (allowed / "page_001.md").write_text("## 官方名称 OFFICIAL UNIT\nCurrent rules.", encoding="utf-8")
    assert extract_book(retired) == []
    assert harvest_bilingual_pairs(tmp_path) == [("官方名称", "OFFICIAL UNIT")]


def test_retired_refinement_rejected_before_reading_pdf(tmp_path):
    from md_chunker import load_refined_book
    with pytest.raises(ValueError, match="Source retired"):
        load_refined_book(tmp_path / f"{RETIRED}.pdf", tmp_path, {})


def test_retired_terms_cannot_restore_database_names(tmp_path):
    from db_compile.build import _load_name_zh_by_id
    path = tmp_path / "terms.json"
    path.write_text(json.dumps({"pairs": [
        {"canonical_id": "retired", "zh": "旧名", "book": RETIRED},
        {"canonical_id": "kept", "zh": "现名", "book": "Official Source"},
    ]}), encoding="utf-8")
    assert _load_name_zh_by_id(path) == {"kept": "现名"}
