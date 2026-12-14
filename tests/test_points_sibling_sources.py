import json
import sqlite3
from contextlib import closing

import pytest

from agent.tools import calc_points, get_datasheet
from db_compile.mfm import MFM_BASE
from db_compile.tool_provenance import canonical_points_source
from tests.test_agent_tools import _mk_same_name_db
from tests.test_calc_points_wire_history import _history, _wire


CAPTURE = "2026-12-10T12:33:09.989021+00:00"
PRICES = {
    "CSM": ("000000954", "chaos-space-marines", 125),
    "DG": ("000001046", "death-guard", 105),
    "TS": ("000001021", "thousand-sons", 100),
    "WE": ("000002632", "world-eaters", 120),
}


def _tier(cost):
    return {"tier": "YOUR UNIT COSTS", "models": "1 model", "cost": cost}


@pytest.fixture
def db(tmp_path):
    path = _mk_same_name_db(tmp_path)
    with closing(sqlite3.connect(path)) as conn, conn:
        conn.execute("CREATE TABLE official_mfm_points(faction_slug, ordinal, kind, unit_name, "
                     "tier, models, cost, source_url, fetched_at)")
        for faction, (uid, slug, cost) in PRICES.items():
            data = {"items": [{"desc": "1 model", "cost": cost}],
                    "mfm": {"current": True, "fetched_at": CAPTURE, "source_url": MFM_BASE,
                            "tiers": [_tier(cost)]}}
            conn.execute("UPDATE units SET id=?, points_json=? WHERE faction_id=? AND name_en='Helbrute'",
                         (uid, json.dumps(data), faction))
            conn.execute("UPDATE datasheets SET id=? WHERE faction_id=? AND name='Helbrute'", (uid, faction))
            conn.execute("INSERT INTO official_mfm_points VALUES(?, 1, 'unit', 'Helbrute', "
                         "'YOUR UNIT COSTS', '1 model', ?, ?, ?)", (slug, cost, f"{MFM_BASE}/en/{slug}", CAPTURE))
        conn.execute("UPDATE aliases SET canonical_id=? WHERE alias='地狱兽'", (PRICES["WE"][0],))
    return path


def test_sibling_pages_and_tiers_survive_mixed_wire(db):
    result = calc_points(["地狱兽"], db_path=db)
    unit, = result["units"]
    siblings = unit["same_name_other_factions"]
    assert len(siblings) == len(result["official_sources"]) == 4
    for row in siblings:
        uid, slug, cost = PRICES[row["faction"]]
        assert (row["name_en"], row["unit_id"], row["points"]) == ("Helbrute", uid, cost)
        source, = row["points_sources"]
        assert source["tiers"] == [_tier(cost)]
        assert source["date"] == "2026-12-10" and source["url"] == f"{MFM_BASE}/en/{slug}"
        assert {"url": source["url"], "fetched_at": CAPTURE} in result["official_sources"]
    result["units"].extend([_history("Pedro Kantor", 80), _history("Marneus Calgar in Armour of Antilochus", 155)])
    wire = _wire(result)
    assert len(wire["units"]) == 3 and wire["units"][0] == unit
    assert "_omitted_fields" not in wire and "_truncated_fields" not in wire


def test_sibling_links_require_matching_current_schedule_and_capture(db):
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("UPDATE official_mfm_points SET fetched_at='2026-12-10' WHERE faction_slug='death-guard'")
        conn.execute("UPDATE official_mfm_points SET models='2 models' WHERE faction_slug='thousand-sons'")
        conn.execute("UPDATE units SET points_json=json_set(points_json,'$.mfm.current',json('false')) "
                     "WHERE faction_id='CSM' AND name_en='Helbrute'")
    result = calc_points(["地狱兽"], db_path=db)
    rows = {row["faction"]: row for row in result["units"][0]["same_name_other_factions"]}
    assert rows["CSM"]["points"] is None and rows["CSM"]["points_sources"][0]["status"] == "historical"
    assert {item["url"] for item in result["official_sources"]} == {MFM_BASE, f"{MFM_BASE}/en/world-eaters"}


@pytest.mark.parametrize("historical", [False, True])
def test_datasheet_cites_current_siblings_even_if_primary_price_is_historical(db, historical):
    primary = PRICES["WE"][0]
    if historical:
        with closing(sqlite3.connect(db)) as conn, conn:
            conn.execute("UPDATE units SET points_json=json_set(points_json,'$.mfm.current',json('false')) "
                         "WHERE id=?", (primary,))
    result = get_datasheet(primary, db_path=db)
    expected = {f"{MFM_BASE}/en/{slug}" for uid, slug, _ in PRICES.values() if not historical or uid != primary}
    assert result["datasheet"]["unit_id"] == primary
    assert {item["url"] for item in result["official_sources"]} == expected
    assert len(result["official_sources"]) == len(expected)
    assert all(item["fetched_at"] == CAPTURE for item in result["official_sources"])
    source, = result["points_sources"]
    if historical:
        assert source["status"] == "historical" and result["datasheet"]["points_min"] is None
        assert not result["datasheet"]["points_options"]
    else:
        assert source["url"] == f"{MFM_BASE}/en/world-eaters"


def test_published_schedule_preserves_multiple_sizes_and_rejects_inconsistent_minimum():
    tiers = [_tier(100), {**_tier(185), "models": "2 models"}]
    encoded = json.dumps({"mfm": {"current": True, "tiers": tiers}})
    assert canonical_points_source(encoded, 100)["tiers"] == tiers
    assert "tiers" not in canonical_points_source(encoded, 185)
    conflicting = json.dumps({"items": [{"desc": "2 models", "cost": 100}],
                              "mfm": {"current": True, "tiers": [_tier(100)]}})
    assert "tiers" not in canonical_points_source(conflicting, 100)
