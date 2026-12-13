import pytest

from wiki_engine.crosslinks import inject_all, inject_wikilinks, load_link_targets
from wiki_engine.models import WikiPage, WikiPageFrontmatter


LOG = "changelog/factions/space-marines.md"
GROUP = "## 烈火风暴突击分队分遣队"
ENTRY = "### 铸于战砧强化"
FIRE = "Firestorm Assault Force"
SEEKERS = "Forgefather’s Seekers"
TARGET = "factions/星际战士/enhancements/forged-in-battle-firestorm-assault-force.md"
OTHER = "factions/星际战士/enhancements/aaa-seekers.md"


def write(root, rel, page):
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(page.to_markdown(), encoding="utf-8")
    return path


def enhancement(root, rel=TARGET, detachment=FIRE, **fields):
    fm = WikiPageFrontmatter(id="000008482004" if rel == TARGET else "000010368004",
                             name_zh="铸于战砧", name_en="Forged in Battle",
                             type="enhancement", faction="星际战士", detachment=detachment,
                             **fields)
    write(root, rel, WikiPage(fm, "Effect."))


def changelog(body, slug="space-marines"):
    return WikiPage(WikiPageFrontmatter(id=f"changelog-{slug}", type="changelog"), body)


def test_current_detachment_beats_first_name_hit_and_limits_scope(tmp_path):
    enhancement(tmp_path, OTHER, SEEKERS)
    enhancement(tmp_path)
    assert load_link_targets(tmp_path)["铸于战砧"] == OTHER
    prefix = f"铸于战砧\n\n{GROUP}\n\n"
    suffix = f"\n\n铸于战砧\n\n## 其他分遣队\n\n{ENTRY}\n\n[[{OTHER}|铸于战砧]]"
    path = write(tmp_path, LOG, changelog(prefix + ENTRY + suffix))
    assert LOG in inject_all(tmp_path)
    result = WikiPage.from_markdown(path.read_text(encoding="utf-8"))
    assert result.body.strip() == prefix + f"### [[{TARGET}|铸于战砧]]强化" + suffix
    assert inject_all(tmp_path) == []


@pytest.mark.parametrize("variant", ["missing", "ambiguous", "retired", "wrong-id", "wrong-path"])
def test_no_fallback_when_reviewed_target_unavailable(tmp_path, variant):
    enhancement(tmp_path, OTHER, SEEKERS)
    if variant == "ambiguous":
        enhancement(tmp_path)
        enhancement(tmp_path, TARGET.replace("forged", "duplicate"))
    elif variant == "retired":
        enhancement(tmp_path, current_play=False)
    elif variant == "wrong-id":
        enhancement(tmp_path, detachment_id="000010367")
    elif variant == "wrong-path":
        enhancement(tmp_path, TARGET.replace("星际战士", "帝皇卫队"))
    page = changelog(f"{GROUP}\n\n{ENTRY}")
    assert inject_wikilinks(page, load_link_targets(tmp_path), self_path=LOG).body == page.body


@pytest.mark.parametrize("group, entry, slug, path", [
    ("## 铸造之父的探寻者分遣队", ENTRY, "space-marines", LOG),
    (GROUP, ENTRY, "aeldari", LOG),
    (GROUP, ENTRY, "space-marines", "changelog/factions/aeldari.md"),
    (GROUP, ENTRY, "aeldari", "changelog/factions/aeldari.md"),
    (GROUP, "### 旧铸于战砧强化", "space-marines", LOG),
    (GROUP, f"### [[{OTHER}|铸于战砧]]强化", "space-marines", LOG),
    (GROUP, "### 旧名称强化", "space-marines", LOG),
])
def test_changelog_requires_exact_reviewed_context(tmp_path, group, entry, slug, path):
    enhancement(tmp_path, aliases=["旧名称"])
    page = changelog(f"{group}\n\n{entry}\n\n铸于战砧", slug)
    assert inject_wikilinks(page, load_link_targets(tmp_path), self_path=path).body == page.body


def test_binding_applies_to_other_unique_canonical_names(tmp_path):
    rel = "factions/星际战士/enhancements/adamantine-mantle-firestorm-assault-force.md"
    fm = WikiPageFrontmatter(id="000008482005", type="enhancement", name_zh="精金斗篷",
                             faction="星际战士", detachment=FIRE, detachment_id="000008481")
    write(tmp_path, rel, WikiPage(fm, "Effect."))
    page = changelog(f"{GROUP}\n\n### 精金斗篷强化 \U0001f195")
    result = inject_wikilinks(page, load_link_targets(tmp_path), self_path=LOG)
    assert result.body == page.body.replace("精金斗篷", f"[[{rel}|精金斗篷]]")


@pytest.mark.parametrize("restriction", ["Smith or Captain model only.",
                                          "Captain, Smith or Smith model only.",
                                          "Smith model only. Additional condition."])
def test_compound_bearer_wins_once(restriction):
    source = "factions/test/enhancements/crown.md"
    unit = "factions/test/units/smith.md"
    effect = "Extend the Smith ability.\n\n## 携带限制\n\n"
    page = WikiPage(WikiPageFrontmatter(id="crown", type="enhancement"), effect + restriction)
    expected = effect + restriction.replace("Smith", f"[[{unit}|Smith]]", 1)
    for _ in range(3):
        page = inject_wikilinks(page, {"Smith": unit}, self_path=source)
        assert page.body == expected


def test_explicit_bearer_link_is_not_duplicated():
    unit = "factions/test/units/smith.md"
    body = f"Extend the Smith ability.\n\n## 携带限制\n\n[[{unit}|The Smith]] or Captain model only."
    page = WikiPage(WikiPageFrontmatter(id="crown", type="enhancement"), body)
    assert inject_wikilinks(page, {"Smith": unit}, self_path="factions/test/enhancements/crown.md").body == body


def test_changelog_does_not_fall_back_to_unrelated_entity():
    page = changelog(f"## 其他分遣队\n\n{ENTRY}")
    targets = {"铸于战砧": "factions/other/stratagems/unrelated.md"}
    assert inject_wikilinks(page, targets, self_path=LOG).body == page.body


def test_authored_bearer_does_not_send_search_into_next_section():
    body = "## 携带限制\n\n[[custom.md|Smith]] or Captain model only.\n\n## Notes\n\nSmith"
    page = WikiPage(WikiPageFrontmatter(id="crown", type="enhancement"), body)
    targets = {"Smith": "factions/test/units/smith.md"}
    assert inject_wikilinks(page, targets, self_path="factions/test/enhancements/crown.md").body == body
