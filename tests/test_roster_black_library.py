import json
import sqlite3
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from db_compile.lifecycle import LIFECYCLE_DDL
from engines.roster.black_library import parse_black_library
from engines.roster.parse import parse_roster
from tests.roster_fixtures import create_schema, insert_unit
from web_api import main
from web_api.contract import RosterIn


EXPORT = """导入演练(730分)

编码：TEST0001
帝皇禁军
亡者之威,帝皇之狮,太阳卫(占领与坚守)(3DP)
突击(2000)
-------------------
人物
图拉真·瓦洛瑞斯(主将)(280分)
\t· 1x 守望者之斧
-------------------
其他单位
阿拉琉斯终结者(270分)
强化：测试强化；分数：30
单位组成：
\t· 3x 阿拉琉斯终结者
\t\t· 3x 卫士之矛
\t\t· 1x 禁军鹰旗
阿拉琉斯终结者(180分)
单位组成：
\t· 2x 阿拉琉斯终结者
\t\t· 2x 卫士之矛
-------------------
由黑图书馆提供技术支持
版本号：v1.0
感/谢/您/的/使/用"""


@pytest.fixture
def database(tmp_path, monkeypatch):
    path = tmp_path / "library.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute(LIFECYCLE_DDL)
        conn.executescript("""
            CREATE TABLE factions(id TEXT, name TEXT);
            CREATE TABLE units(id TEXT, faction_id TEXT, name_en TEXT, name_zh TEXT);
            CREATE TABLE aliases(canonical_id TEXT, alias TEXT);
            CREATE TABLE weapons(unit_id TEXT, name_en TEXT, name_zh TEXT);
            CREATE TABLE enhancements(id TEXT, faction_id TEXT, detachment_id TEXT,
                                      detachment_name TEXT, name TEXT, name_zh TEXT, cost INTEGER);
            CREATE TABLE detachment_names_zh(name_en TEXT, name_zh TEXT);
            INSERT INTO factions VALUES ('AC','Adeptus Custodes'),('SM','Space Marines');
            INSERT INTO units VALUES ('first','AC','Trajann Valoris','图拉真'),
                                     ('second','AC','Allarus Custodians','阿拉琉斯终结者'),
                                     ('other','SM','Another unit','阿拉琉斯终结者'),
                                     ('squad','SM','Intercessor Squad','测试小队');
            INSERT INTO aliases VALUES ('first','图拉真·瓦洛瑞斯'),('second','阿拉琉斯终结者');
            INSERT INTO weapons VALUES ('second','Guardian spear','卫士之矛'),
                                       ('second','Guardian spear','卫士之矛'),
                                       ('other','Other spear','卫士之矛');
            INSERT INTO enhancements VALUES ('en','AC','lions','Lions','Test option','测试强化',25);
            INSERT INTO detachment_names_zh VALUES ('Lions','帝皇之狮');
        """)
    monkeypatch.setattr(main, "DB_PATH", path)
    return path


@pytest.mark.parametrize("text", [
    EXPORT,
    "\ufeff" + EXPORT.replace("\n", "\r\n").replace("(", "（").replace(")", "）")
        .replace("x ", " × ").replace("\t", "    ").replace("· ", "• "),
    EXPORT.replace("\t", ""),
    EXPORT.replace("编码：TEST0001\n", ""),
])
def test_website_imports_export_without_reusing_previous_selection(database, text):
    response = TestClient(main.app).post("/roster/parse", json={
        "text": text, "factionId": "SM", "detachmentId": "wrong", "size": "incursion"})
    assert response.status_code == 200
    result = response.json()
    assert result == parse_roster(database, text, "SM")
    assert result["complete"] and not result["issues"]
    roster = RosterIn(**result["roster"])
    assert (roster.faction_id, roster.detachment_id, roster.size) == ("AC", None, "strike_force")
    assert [unit.canonical_id for unit in roster.units] == ["first", "second", "second"]
    assert [unit.models for unit in roster.units] == [1, 3, 2]
    assert [unit.is_warlord for unit in roster.units] == [True, False, False]
    assert [unit.loadout for unit in roster.units] == [[], [["Guardian spear", 3]], [["Guardian spear", 2]]]
    source = result["source"]
    assert source["points"] == sum(entry["points"] for entry in source["entries"]) == 730
    assert source["detachment"].endswith("(3DP)")
    assert source["entries"][1]["enhancement"] == {"name": "测试强化", "points": 30}
    assert roster.units[1].enhancement is None
    assert source["entries"][1]["equipment"][1] == {"name": "禁军鹰旗", "count": 1, "matched": False}


def test_single_detachment_binds_current_translated_enhancements_only(database):
    text = EXPORT.replace("亡者之威,帝皇之狮,太阳卫(占领与坚守)(3DP)", "帝皇之狮(1DP)")
    result = parse_black_library(database, text)
    assert result["roster"]["detachmentId"] == "lions"
    assert result["roster"]["units"][1]["enhancement"] == "Test option"
    assert result["source"]["entries"][1]["enhancement"]["points"] == 30
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("INSERT INTO entity_lifecycle VALUES "
                     "('AC','matched_play','enhancement','en','retired','test','1','old',NULL)")
    result = parse_black_library(database, text)
    assert result["complete"] and result["roster"]["units"][1]["enhancement"] is None


def test_mixed_model_groups_and_repeated_equipment(database):
    text = EXPORT.replace("\t· 3x 阿拉琉斯终结者\n\t\t· 3x 卫士之矛",
                          "\t· 1x 队长\n\t\t· 1x 卫士之矛\n\t· 2x 队员\n\t\t· 2x 卫士之矛")
    result = parse_black_library(database, text)
    assert result["complete"]
    unit = result["roster"]["units"][1]
    assert unit["models"] == 3 and unit["loadout"] == [["Guardian spear", 3]]
    assert len(result["source"]["entries"][1]["groups"]) == 2


def test_another_faction_without_detachment_or_footer(database):
    text = "演练(80分)\n编码: ABC123\n星际战士\n突袭(1000)\n---\n战线单位\n测试小队(80分)\n单位组成:\n  · 5x 测试小队"
    result = parse_black_library(database, text)
    assert result["complete"] and result["roster"]["size"] == "incursion"
    assert result["roster"]["factionId"] == "SM" and result["roster"]["units"][0]["models"] == 5


@pytest.mark.parametrize("text", [
    "5x Intercessor Squad", "Faction: Space Marines\n5x Intercessor Squad",
    "5x Intercessor Squad\n由黑图书馆提供技术支持", "测试(2000分)\n编码：A",
    "战团(2000分)\n帝皇禁军\n突击(2000)\n图拉真(主将)(2000分)",
])
def test_website_rejects_other_formats_with_one_message(database, text):
    result = TestClient(main.app).post("/roster/parse", json={"text": text, "factionId": "SM"}).json()
    assert not result["complete"] and not result["roster"]["units"]
    assert len(result["issues"]) == 1 and "黑图书馆" in result["issues"][0]["reason"]


@pytest.mark.parametrize(("before", "after"), [
    ("730分", "740分"), ("帝皇禁军", "未知阵营"), ("突击(2000)", "突击(999)"),
    ("3x 阿拉琉斯终结者", "101x 阿拉琉斯终结者"), ("3x 卫士之矛", "0x 卫士之矛"),
    ("3x 卫士之矛", "9" * 5000 + "x 卫士之矛"), ("2x 卫士之矛", "2 卫士之矛"),
    ("强化：测试强化；分数：30", "强化：测试强化；分数：-1"),
    ("阿拉琉斯终结者(270分)", "未知单位(270分)"),
    ("· 1x 禁军鹰旗", "· 1x 禁军鹰旗\n未知字段"),
    ("\t· 3x 阿拉琉斯终结者\n\t\t· 3x 卫士之矛\n\t\t· 1x 禁军鹰旗", ""),
    ("感/谢/您/的/使/用", "感/谢/您/的/使/用\n图拉真(10分)"),
    ("· 1x 守望者之斧", "\n".join(["· 1x 徽记"] * 41)),
    ("图拉真·瓦洛瑞斯(主将)(280分)", "\n".join(["图拉真(0分)"] * 61)),
])
def test_corrupt_or_partial_exports_never_replace_a_roster(database, before, after):
    result = parse_black_library(database, EXPORT.replace(before, after))
    assert not result["complete"] and result["issues"]


@pytest.mark.parametrize("statement", [
    "INSERT INTO aliases VALUES ('second','图拉真·瓦洛瑞斯')",
    "INSERT INTO entity_lifecycle VALUES ('AC','matched_play','unit','first','retired','test','1','old',NULL)",
])
def test_ambiguous_or_archived_unit_reports_its_line(database, statement):
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute(statement)
    result = parse_black_library(database, EXPORT)
    assert not result["complete"] and result["issues"][0]["line"] == 9
    assert all(unit["canonicalId"] != "first" for unit in result["roster"]["units"])


@pytest.fixture
def official_db(database):
    captured = "2026-11-29T06:06:25+00:00"
    url = "https://mfm.warhammer-community.com/en/adeptus-custodes"
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.executescript("""
            ALTER TABLE units ADD COLUMN keywords_json TEXT;
            ALTER TABLE units ADD COLUMN points_json TEXT;
            CREATE TABLE official_mfm_detachments(faction_slug, name, dp, disposition_json, source_url, fetched_at);
            CREATE TABLE official_mfm_points(faction_slug, ordinal, kind, section, unit_name, tier, models,
                                              cost, source_url, source_sha256, fetched_at);
            UPDATE units SET id='000001446', keywords_json='{"keywords":["CHARACTER"]}' WHERE id='first';
            UPDATE aliases SET canonical_id='000001446' WHERE canonical_id='first';
            INSERT INTO weapons VALUES ('000001446','Watcher’s Axe',NULL);
            INSERT INTO units(id,faction_id,name_en,name_zh) VALUES ('000002521','AC','Prosecutors','控诉者');
        """)
        conn.execute("UPDATE units SET points_json=?", (json.dumps({"items": [
            {"desc": f"{count} models", "cost": count * 80} for count in range(1, 4)]}),))
        conn.execute("UPDATE units SET points_json=? WHERE id='000002521'",
                     (json.dumps({"mfm": {"current": False, "checked_at": captured}}),))
        for name, disposition in (("MIGHT OF THE MORITOI", "TAKE AND HOLD"), ("SOLAR WATCH", "RECONNAISSANCE"),
                                  ("LIONS OF THE EMPEROR", "DISRUPTION")):
            conn.execute("INSERT INTO official_mfm_detachments VALUES ('adeptus-custodes',?,1,?,?,?)",
                         (name, json.dumps([disposition]), url, captured))
        for ordinal, row in enumerate([
            ("enhancement", "DETACHMENTS", "MIGHT OF THE MORITOI", "ENHANCEMENTS",
             "Augury Uplink (one per army) (Upgrade)", 30),
            ("enhancement", "DETACHMENTS", "SOLAR WATCH", "ENHANCEMENTS", "Auric Eagle (Upgrade)", 15),
            ("unit", "UNITS", "TRAJANN VALORIS", "YOUR UNIT COSTS", "1 model", 90),
            ("unit", "UNITS", "ALLARUS CUSTODIANS", "YOUR UNIT COSTS", "2 models", 180),
            ("unit", "UNITS", "ALLARUS CUSTODIANS", "YOUR UNIT COSTS", "3 models", 270),
            ("unit", "ANATHEMA PSYKANA", "PROSECUTOR SQUAD", "YOUR UNIT COSTS", "4 models", 45),
        ]):
            conn.execute("INSERT INTO official_mfm_points VALUES ('adeptus-custodes',?,?,?,?,?,?,?,?,?,?)",
                         (ordinal, *row, url, "a" * 64, captured))
    return database


def test_formation_roundtrip_prices_upgrades_once_and_checks_edits(official_db):
    client = TestClient(main.app)
    result = client.post("/roster/parse", json={"text": EXPORT.replace("测试强化；分数：30", "占卜链接；分数：40")}).json()
    roster = result["roster"]
    assert result["complete"] and result["source"]["priceDate"] == "2026-11-29"
    assert roster["formation"] == {"names": ["MIGHT OF THE MORITOI", "LIONS OF THE EMPEROR", "SOLAR WATCH"],
                                   "dp": 3, "disposition": "TAKE AND HOLD"}
    assert roster["units"][0]["loadout"] == [["Watcher’s Axe", 1]]
    assert roster["units"][1]["enhancement"] == "Augury Uplink (one per army) (Upgrade)"
    report = client.post("/roster/validate", json=roster).json()
    assert report["totalPoints"] == 570 and report["unitPoints"] == [90, 300, 180]
    assert {item["code"] for item in report["issues"]} == {"upgrade_bearer_unverified"}
    roster["units"][2]["enhancement"] = roster["units"][1]["enhancement"]
    assert "enh_duplicate" in str(client.post("/roster/validate", json=roster).json())
    roster["formation"]["names"].remove("MIGHT OF THE MORITOI")
    assert "formation_invalid" in str(client.post("/roster/validate", json=roster).json())
    roster["formation"].update(dp=2, disposition=None)
    report = client.post("/roster/validate", json=roster).json()
    assert report["totalPoints"] == 540 and "enh_wrong_detachment" in str(report)


@pytest.mark.parametrize("before,after", [("3DP", "2DP"), ("占领与坚守", "未知态势"), ("帝皇之狮", "太阳卫")])
def test_inconsistent_formation_is_not_applied(official_db, before, after):
    result = parse_black_library(official_db, EXPORT.replace(before, after))
    assert not result["complete"] and result["issues"]


def test_squad_pricing_requires_same_publication_and_identity(official_db):
    client = TestClient(main.app)
    roster = {"factionId": "AC", "units": [{"canonicalId": "000002521", "models": 4}]}
    assert client.post("/roster/validate", json=roster).json()["unitPoints"] == [45]
    roster["units"][0]["models"] = 7
    assert client.post("/roster/validate", json=roster).json()["unitPoints"] == [None]
    roster["units"][0]["models"] = 4
    with closing(sqlite3.connect(official_db)) as conn, conn:
        conn.execute("UPDATE official_mfm_points SET fetched_at='2025-01-01' WHERE kind='unit'")
    assert client.post("/roster/validate", json=roster).json()["unitPoints"] == [None]


@pytest.mark.parametrize("candidate", ["000004252", "unexpected"])
def test_squad_price_requires_verified_staged_identity(official_db, candidate):
    client = TestClient(main.app)
    roster = {"factionId": "AC", "units": [{"canonicalId": "000002521", "models": 4}]}
    with closing(sqlite3.connect(official_db)) as conn, conn:
        conn.execute("INSERT INTO units(id,faction_id,name_en,name_zh) VALUES (?, 'AC', 'Prosecutor Squad', ?)",
                     (candidate, "审判修女小队"))
    assert client.post("/roster/validate", json=roster).json()["unitPoints"] == [None]


def test_components_keep_verified_and_missing_profiles_separate(database):
    text = EXPORT.replace("守望者之斧", "1把甲、2只乙及1具丙")
    with closing(sqlite3.connect(database)) as conn, conn:
        conn.execute("INSERT INTO weapons VALUES ('first','Test profile','乙')")
    result = parse_black_library(database, text)
    unit = result["roster"]["units"][0]
    assert result["complete"] and unit["loadout"] == [["Test profile", 2]]
    assert unit["unmodeled"] == [["甲", 1], ["丙", 1]]
    assert not parse_black_library(database, text.replace("2只", "101只"))["complete"]


TELEMON = "000001479"
OPTION = "1把阿德拉希克荒灭枪、1只凯斯图斯拳及1具双联中子素级联投射器"
CARD_EXPORT = f"""导入演练(290分)
编码：TEST0002
帝皇禁军
突击(2000)
其他单位
特拉蒙重型无畏机甲(290分)
    · 1x 针刺爆矢发射器
    · 1x {OPTION}"""


@pytest.fixture
def card_db(tmp_path, monkeypatch):
    path = tmp_path / "cards.sqlite"
    with closing(sqlite3.connect(path)) as conn, conn:
        create_schema(conn)
        conn.execute(LIFECYCLE_DDL)
        conn.execute("INSERT INTO factions(id,name) VALUES('AC','Adeptus Custodes')")
        insert_unit(conn, TELEMON, "Telemon Heavy Dreadnought", "AC", [],
                    points={"items": [{"desc": "1 model", "cost": 290}]})
        conn.executescript("""
            UPDATE units SET name_zh='特拉蒙重型无畏机甲';
            CREATE TABLE blacklibrary_detail_identity(canonical_id TEXT PRIMARY KEY,source_id TEXT,
                source_name_en TEXT,source_faction_zh TEXT,canonical_name_en TEXT,faction_id TEXT);
            INSERT INTO blacklibrary_detail_identity SELECT id,'873',name_en,'帝皇禁军',name_en,faction_id FROM units;
            INSERT INTO weapons(id,unit_id,name_en,name_zh,range,a,bs_ws,s,ap,d) VALUES
                ('old','000001479','Twin plasma projector','并联离子喷焰器','12','D3','N/A','7','-2','1'),
                ('shared','000001479','Spiculus bolt launcher','斯皮库鲁斯爆弹巢','36','D6+3','2','5','0','1');
        """)
    monkeypatch.setattr(main, "DB_PATH", path)
    return path


def test_combination_uses_one_reviewed_card_from_preview_through_simulation(card_db, monkeypatch):
    from engines.simulator import engine
    from engines.simulator.assembly import usable_in_phase

    client = TestClient(main.app, client=(card_db.parent.name, 50000))
    parsed = client.post("/roster/parse", json={"text": CARD_EXPORT}).json()
    roster = parsed["roster"]
    unit = roster["units"][0]
    entry = parsed["source"]["entries"][0]
    assert parsed["complete"] and not unit["unmodeled"]
    assert "黑图书馆社区" in entry["profileSource"]
    assert all(item["matched"] for item in entry["equipment"])
    assert [part["matched"] for part in entry["equipment"][1]["parts"]] == [True, True, True]
    assert unit["loadout"] == [["Spiculus Bolt Launcher", 1], ["Adrathic Desolator", 1],
                               ["Caestus Fist", 1], ["Twin Neutronium Cascade Projectors", 1]]
    url = f"/roster/units/{TELEMON}/weapons"
    pool = client.get(url, params={"profile_set": unit["profileSet"]}).json()["weaponPool"]
    assert len(pool) == 7 and set(dict(unit["loadout"])) <= set(pool) and "Twin plasma projector" not in pool
    assert client.get(url).json()["weaponPool"] == ["Twin plasma projector", "Spiculus bolt launcher"]
    observed = {}
    simulate = engine.simulate

    def capture(attacker, target, stance, **kwargs):
        observed[stance.phase] = {profile.name_en: profile for profile in usable_in_phase(attacker.loadout, stance.phase)}
        return simulate(attacker, target, stance, **kwargs)

    monkeypatch.setattr(engine, "simulate", capture)
    response = client.post("/roster/critique", json=roster)
    assert response.status_code == 200, response.text
    report = response.json()
    assert report["assessments"][0]["assessed"] and entry["profileSource"] in str(report["notModeled"])
    assert "缺少对应档案" not in str(report)
    ranged = observed["shooting"]
    assert set(ranged) == {"Spiculus Bolt Launcher", "Adrathic Desolator", "Twin Neutronium Cascade Projectors"}
    assert set(observed["melee"]) == {"Caestus Fist"}
    assert ranged["Spiculus Bolt Launcher"].attacks.k == 6
    assert ranged["Adrathic Desolator"].damage.k == 4
    assert observed["melee"]["Caestus Fist"].strength == 14
    projector = ranged["Twin Neutronium Cascade Projectors"]
    assert (projector.ap, projector.bs_ws, projector.attacks.k) == (-2, None, 3)
    assert {effect.op for effect in projector.effects} == {"blast", "auto_hit", "reroll"}


@pytest.mark.parametrize("option,expected", [
    ("1门阿拉克努斯风暴炮、1只凯斯图斯拳及1具双联中子素级联投射器", "Arachnus Storm Cannon"),
    ("1只凯斯图斯拳、1门伊利阿斯图斯加速长炮及1具双联中子素级联投射器", "Iliastus Accelerator Culverin"),
    ("1对双凯斯图斯拳及2具双联中子素级联投射器", "Dual Caestus Fists"),
])
def test_other_card_options_and_component_counts(card_db, option, expected):
    result = parse_black_library(card_db, CARD_EXPORT.replace(OPTION, option))
    unit = result["roster"]["units"][0]
    assert result["complete"] and not unit["unmodeled"]
    assert dict(unit["loadout"])[expected] == 1
    assert dict(unit["loadout"])["Twin Neutronium Cascade Projectors"] == (2 if "2具" in option else 1)


def test_stale_or_unknown_components_do_not_leak_into_card(card_db):
    legacy = CARD_EXPORT.replace("针刺爆矢发射器", "斯皮库鲁斯爆弹巢").replace(OPTION, "并联离子喷焰器")
    original = parse_black_library(card_db, legacy)["roster"]["units"][0]
    assert "profileSet" not in original and not original["unmodeled"]
    for label in ("未收录选项", "并联离子喷焰器"):
        result = parse_black_library(card_db, CARD_EXPORT.replace("阿德拉希克荒灭枪", label))
        assert result["roster"]["units"][0]["unmodeled"] == [[label, 1]]
        assert not result["source"]["entries"][0]["equipment"][1]["matched"]


@pytest.mark.parametrize("change", [
    "UPDATE blacklibrary_detail_identity SET source_id='874'",
    "UPDATE blacklibrary_detail_identity SET faction_id='SM'",
    "UPDATE blacklibrary_detail_identity SET source_name_en='Other'",
    "INSERT INTO entity_lifecycle VALUES ('AC','matched_play','unit','000001479','retired','test','1','old',NULL)",
    "DROP TABLE blacklibrary_detail_identity",
])
def test_server_rechecks_card_identity_after_import(card_db, change):
    client = TestClient(main.app, client=(card_db.parent.name, 50000))
    roster = parse_black_library(card_db, CARD_EXPORT)["roster"]
    unit = roster["units"][0]
    url = f"/roster/units/{TELEMON}/weapons"
    assert client.get(url, params={"profile_set": "unknown"}).status_code == 404
    with closing(sqlite3.connect(card_db)) as conn, conn:
        conn.execute(change)
    assert client.get(url, params={"profile_set": unit["profileSet"]}).status_code == 404
    unit["loadout"] = [["Spiculus bolt launcher", 1]]
    response = client.post("/roster/critique", json=roster)
    assert response.status_code == 200, response.text
    assert not response.json()["assessments"][0]["assessed"]


def test_new_database_labels_cannot_silently_change_imported_card(card_db):
    before = parse_black_library(card_db, CARD_EXPORT)
    with closing(sqlite3.connect(card_db)) as conn, conn:
        conn.executemany("INSERT INTO weapons(id,unit_id,name_en,name_zh) VALUES(?,?,?,?)", [
            (name, TELEMON, name, name) for name in ("针刺爆矢发射器", "凯斯图斯拳", "阿德拉希克荒灭枪", "双联中子素级联投射器")])
    assert parse_black_library(card_db, CARD_EXPORT) == before
