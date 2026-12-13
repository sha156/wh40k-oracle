from types import SimpleNamespace

import pytest

from wiki_engine._io import load_gen_hashes, save_gen_hashes, text_sha256
from wiki_engine.build_outputs import scan_wiki_pages
from wiki_engine.crosslinks import inject_all, inject_wikilinks, load_link_targets
from wiki_engine.entity_pages import _write
from wiki_engine.lifecycle import current_page
from wiki_engine.lint import auto_fix_broken_links, check_broken_links
from wiki_engine.models import WikiPage, WikiPageFrontmatter
from wiki_engine.operations.query_op import query


def write_page(root, rel, kind, name, body):
    page = WikiPage(WikiPageFrontmatter(id="" if kind == "redirect" else rel,
                                       type=kind, name_en=name), body)
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page.to_markdown(), encoding="utf-8")
    return page


@pytest.fixture
def moved(tmp_path):
    write_page(tmp_path, "new.md", "enhancement", "Current", "New effect.")
    return write_page(tmp_path, "old.md", "redirect", "",
                      "已移至 [[new.md|Current]]。\n\n## 历史规则（旧版）\n\n## 效果\n\nOld effect.")


def test_redirect_is_navigation_only(tmp_path, moved):
    assert [page.source_rel for page in scan_wiki_pages(tmp_path)] == ["new.md"]
    assert not current_page(moved.fm, SimpleNamespace(decisions={}, containers={}))
    unavailable = set()
    assert load_link_targets(tmp_path, unavailable_paths=unavailable) == {"Current": "new.md"}
    assert not unavailable
    source = write_page(tmp_path, "note.md", "unit", "Note", "See [[old.md|Earlier]].")
    save_gen_hashes(tmp_path, {"note.md": text_sha256(source.to_markdown())})
    assert inject_all(tmp_path) == []
    assert not check_broken_links(tmp_path)


@pytest.mark.parametrize("term", ["Previous", "Prev", "obsolete"])
def test_stale_index_does_not_return_redirect(tmp_path, moved, term):
    (tmp_path / "index.md").write_text(
        "| enhancement | [Previous](old.md) | obsolete | - |\n", encoding="utf-8")
    assert query(term, tmp_path) == {"found": False, "page": None, "results": []}


@pytest.mark.parametrize("unavailable", ["redirect", "archived", "missing"])
def test_unavailable_exact_title_only_suggests_other_identities(tmp_path, moved, unavailable):
    if unavailable == "archived":
        page = write_page(tmp_path, "old.md", "unit", "Guard", "Old.")
        page.fm.current_play = False
        (tmp_path / "old.md").write_text(page.to_markdown(), encoding="utf-8")
    path = "missing.md" if unavailable == "missing" else "old.md"
    write_page(tmp_path, "other.md", "unit", "Guard Captain", "Different.")
    (tmp_path / "index.md").write_text(
        f"| unit | [Guard]({path}) | old | - |\n"
        "| unit | [Guard Captain](other.md) | new | - |\n", encoding="utf-8")
    result = query(" guard ", tmp_path)
    assert result["page"] is None
    assert [entry.path for entry in result["results"]] == ["other.md"]


def test_available_exact_title_wins_and_unrelated_partial_search_still_works(tmp_path, moved):
    write_page(tmp_path, "other.md", "unit", "Guard Captain", "Different.")
    write_page(tmp_path, "guard.md", "unit", "Guard", "Current.")
    (tmp_path / "index.md").write_text(
        "| unit | [Guard](old.md) | old | - |\n"
        "| unit | [Guard Captain](other.md) | other | - |\n"
        "| unit | [Guard](guard.md) | new | - |\n", encoding="utf-8")
    assert query("GUARD", tmp_path)["page"].fm.id == "guard.md"
    assert query("Capt", tmp_path)["page"].fm.id == "other.md"


def test_redirect_is_not_an_inline_detachment_child(tmp_path, moved, monkeypatch):
    from web_api import wiki_browse

    monkeypatch.setattr(wiki_browse, "WIKI_ROOT", tmp_path)
    monkeypatch.setattr(wiki_browse, "_faction_dirs", lambda: {"TEST": "test"})
    write_page(tmp_path, "factions/test/detachments/team.md", "detachment", "Team",
               "## 增强\n\n- [[old.md|Previous]]")
    with pytest.raises(wiki_browse.WikiUnavailable, match="old.md"):
        wiki_browse.detachment_detail("TEST", "team")


def test_history_is_linted_but_not_fuzzy_rewritten(tmp_path, moved):
    path = tmp_path / "old.md"
    original = moved.to_markdown() + "\n\n[[neww.md|old reference]]"
    path.write_text(original, encoding="utf-8")
    issues = check_broken_links(tmp_path)
    assert len(issues) == 1 and issues[0].page_path == "old.md"
    assert auto_fix_broken_links(issues, tmp_path) == 0
    assert path.read_text(encoding="utf-8") == original


def test_empty_policy_does_not_sign_a_manual_edit(tmp_path, moved):
    source = write_page(tmp_path, "note.md", "enhancement", "Note", "Generated.")
    hashes = {"note.md": text_sha256(source.to_markdown())}
    save_gen_hashes(tmp_path, hashes)
    edited = source.to_markdown() + " Current is my note."
    path = tmp_path / "note.md"
    path.write_text(edited, encoding="utf-8")
    inject_all(tmp_path, policy=SimpleNamespace(decisions={}, containers={}))
    report = {"conflicts": []}
    assert not _write(tmp_path, "note.md", source, load_gen_hashes(tmp_path), report)
    assert report["conflicts"] == ["note.md"]
    assert path.read_text(encoding="utf-8") == edited


@pytest.mark.parametrize("kind", ["unit", "stratagem", "detachment"])
def test_repeat_injection_does_not_move_to_the_next_mention(kind):
    source = WikiPage(WikiPageFrontmatter(id="note", type=kind), "Mek. Mek. Mek.")
    targets = {"Mek": "factions/test/units/mek.md"}
    first = inject_wikilinks(source, targets)
    assert first.body == "[[factions/test/units/mek.md|Mek]]. Mek. Mek."
    assert inject_wikilinks(first, targets).body == first.body


@pytest.mark.parametrize("existing", ["[[units/mek|Mek]]", r"[[units/mek.md\|Mek]]"])
def test_existing_link_suppresses_only_the_matching_destination_and_label(existing):
    page = WikiPage(WikiPageFrontmatter(id="note", type="unit"), f"{existing} Mek Engineer")
    result = inject_wikilinks(page, {"Mek": "units/mek.md", "Engineer": "units/mek.md"})
    assert result.body == f"{existing} Mek [[units/mek.md|Engineer]]"
    other = inject_wikilinks(page, {"Mek": "units/other.md"})
    assert other.body == f"{existing} [[units/other.md|Mek]] Engineer"
