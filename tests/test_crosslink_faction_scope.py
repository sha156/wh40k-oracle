import pytest

from wiki_engine._io import save_gen_hashes, text_sha256
from wiki_engine.crosslinks import inject_all, inject_wikilinks
from wiki_engine.models import WikiPage, WikiPageFrontmatter


SWARM = "Infestation Swarm"
LOCAL = "factions/泰伦虫族/detachments/infestation-swarm.md"
OTHER = "factions/基因窃取者教派/detachments/infestation-swarm.md"


def write_page(root, rel, body, **fields):
    _, faction, folder, filename = rel.split("/")
    fm = WikiPageFrontmatter(id=filename, faction=faction, type=folder[:-1], **fields)
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(WikiPage(fm, body).to_markdown(), encoding="utf-8")
    return path


@pytest.mark.parametrize("folder", ["stratagems", "enhancements"])
def test_child_uses_local_parent_and_respects_hand_edits(tmp_path, folder):
    for rel in (OTHER, LOCAL):
        write_page(tmp_path, rel, "Rules", name_en=SWARM, detachment=SWARM)
    source = f"factions/泰伦虫族/{folder}/child.md"
    child = write_page(tmp_path, source, f"1 CP、{SWARM} 分队。", detachment=SWARM)
    edited = f"factions/泰伦虫族/{folder}/edited.md"
    manual = write_page(tmp_path, edited, SWARM, detachment=SWARM)
    save_gen_hashes(tmp_path, {source: text_sha256(child.read_text(encoding="utf-8")),
                               edited: text_sha256("original")})
    original = manual.read_bytes()
    assert inject_all(tmp_path) == [source]
    assert f"[[{LOCAL}|{SWARM}]]" in child.read_text(encoding="utf-8")
    assert inject_all(tmp_path) == []
    assert manual.read_bytes() == original


@pytest.mark.parametrize("parent_id", [None, "000000941", "000000979"])
def test_parent_identity_disambiguates_local_candidates(tmp_path, parent_id):
    duplicate = LOCAL.replace("swarm.md", "swarm-2.md")
    write_page(tmp_path, LOCAL, "Rules", name_en=SWARM, detachment_id="000000979")
    write_page(tmp_path, duplicate, "Rules", name_en=SWARM, detachment_id="000000980")
    child = write_page(tmp_path, "factions/泰伦虫族/stratagems/outflank.md", SWARM,
                       detachment=SWARM, detachment_id=parent_id)
    inject_all(tmp_path)
    expected = f"[[{LOCAL}|{SWARM}]]" if parent_id == "000000979" else SWARM
    assert WikiPage.from_markdown(child.read_text(encoding="utf-8")).body.strip() == expected


@pytest.mark.parametrize("folder", ["detachments", "enhancements", "stratagems"])
def test_foreign_names_are_not_inferred_from_titles_or_aliases(folder):
    foreign = f"factions/other/{folder}/guardian.md"
    local = f"factions/local/{folder}/shield.md"
    body = f"| 卫戍守护者 |\n### Cosmic Guardian\nShield [[{foreign}|Guardian]]"
    page = WikiPage(WikiPageFrontmatter(id="unit", type="unit"), body)
    for _ in range(2):
        page = inject_wikilinks(page, {"Guardian": foreign, "Shield": local},
                                {"守护者": "Guardian"}, self_path="factions/local/units/unit.md")
        assert page.body == body.replace("Shield", f"[[{local}|Shield]]")
