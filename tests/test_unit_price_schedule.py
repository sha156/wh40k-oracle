import json
import sqlite3
from contextlib import closing

import pytest

from db_compile import coverage_notes
from wiki_engine import from_db


def _points(*rows, current=True):
    return {
        "items": [{"desc": name, "cost": cost} for tier, name, cost in rows if tier == rows[0][0]],
        "mfm": {
            "current": current, "fetched_at": "2026-12-10",
            "tiers": [{"tier": tier, "models": name, "cost": cost} for tier, name, cost in rows],
        },
    }


def _shield(cost=35):
    return _points(("YOUR 1ST UNIT COSTS", "1 model", 180),
                   ("YOUR 2ND + UNIT COSTS", "1 model", 200),
                   ("WARGEAR OPTIONS", "per Praesidium Shield", cost))


@pytest.mark.parametrize("cost", [25, 35])
def test_schedule_is_scoped_to_the_selected_row(monkeypatch, cost):
    prices = {"matched": _shield(cost), "old": _shield(99)}
    prices["old"]["mfm"]["current"] = False

    def fetch(conn, uid):
        unit = dict(id=uid, name_en="Shared name", name_zh=None, version=None,
                    points_json=json.dumps(prices[uid]), keywords_json="{}")
        return unit, [], [], [], None

    monkeypatch.setattr(from_db, "_fetch_unit", fetch)
    monkeypatch.setattr(coverage_notes, "coverage_note", lambda *args, **kwargs: "Body unverified.")
    with closing(sqlite3.connect(":memory:")) as conn:
        page, _ = from_db.render_unit(conn, "matched", "AC", {})
        old, _ = from_db.render_unit(conn, "old", "AC", {})
    assert page.fm.points == {"1 model": 180}
    assert page.fm.version["points"] == "MFM 2026-12-10"
    assert page.body.startswith("Body unverified.\n")
    assert page.body.split("## 单位构成\n")[1].split("\n## 关键词")[0].strip().splitlines() == [
        "### 第 1 个单位（YOUR 1ST UNIT COSTS）", "- **1个模型** — 180 分", "",
        "### 第 2 个单位起（YOUR 2ND + UNIT COSTS）", "- **1个模型** — 200 分", "",
        "### 装备附加点数，按件另计（WARGEAR OPTIONS）", f"- **per Praesidium Shield** — +{cost} 分",
    ]
    assert old.fm.points is None and old.fm.version["points"] == "historical / unmatched"
    assert "历史点数" in old.body and "180 分" in old.body
    assert "200 分" not in old.body and "Shield" not in old.body


@pytest.mark.parametrize("first,repeat,threshold", [
    ("YOUR 1ST UNIT COSTS", "YOUR 2ND + UNIT COSTS", 2),
    ("YOUR 1ST TO 2ND UNITS COST", "YOUR 3RD + UNIT COSTS", 3),
    ("YOUR 1ST TO 3RD UNITS COST", "YOUR 4TH + UNIT COSTS", 4),
])
def test_repeat_threshold_is_not_inferred_from_prices(first, repeat, threshold):
    points = _points((first, "2 models", 220), (first, "3 models", 330),
                     (repeat, "2 models", 240), (repeat, "3 models", 350))
    lines = from_db._unit_price_lines(points)
    assert first in lines[0] and lines[1:3] == ["- **2个模型** — 220 分", "- **3个模型** — 330 分"]
    assert lines[4:] == [f"### 第 {threshold} 个单位起（{repeat}）",
                         "- **2个模型** — 240 分", "- **3个模型** — 350 分"]


def test_equipment_without_repeat_and_single_group_legacy_output():
    points = _points(("YOUR UNIT COSTS", "2 models", 90), ("WARGEAR OPTIONS", "per Bombast Field Gun", 10))
    lines = from_db._unit_price_lines(points)
    assert lines[0] == "### 单位基础点数（YOUR UNIT COSTS）"
    assert lines[-1] == "- **per Bombast Field Gun** — +10 分"
    points["mfm"]["tiers"].pop()
    assert from_db._unit_price_lines(points) == ["- **2个模型** — 90 分"]


def test_reordered_repeat_prices_keep_their_source_order_and_surcharge():
    first, repeat = "YOUR 1ST UNIT COSTS", "YOUR 2ND + UNIT COSTS"
    points = _points((first, "2 models", 100), (first, "3 models", 150),
                     (repeat, "3 models", 170), (repeat, "2 models", 120),
                     ("WARGEAR OPTIONS", "per Shield", 10))
    lines = from_db._unit_price_lines(points)
    assert lines[1:3] == ["- **2个模型** — 100 分", "- **3个模型** — 150 分"]
    assert lines[5:7] == ["- **3个模型** — 170 分", "- **2个模型** — 120 分"]
    assert lines[-1] == "- **per Shield** — +10 分"


@pytest.mark.parametrize("duplicate", ["first", "repeat"])
def test_repeated_model_label_is_not_a_unique_size_match(duplicate):
    first, repeat = "YOUR 1ST UNIT COSTS", "YOUR 2ND + UNIT COSTS"
    rows = [(first, "2 models", 100), (repeat, "2 models", 120)]
    if duplicate == "first":
        rows.insert(1, (first, "2 models", 110))
    else:
        rows.append((repeat, "2 models", 130))
    assert not any(line.startswith("###") for line in from_db._unit_price_lines(_points(*rows)))


@pytest.mark.parametrize("field,value", [
    ("current", None), ("current", 1), ("fetched_at", ""), ("tiers", None), ("tiers", [None]),
])
def test_no_unverified_schedule(field, value):
    points = _shield()
    points["mfm"][field] = value
    assert from_db._unit_price_lines(points) == ["- **1个模型** — 180 分"]


@pytest.mark.parametrize("index,field,value", [
    (0, "cost", 181), (0, "models", "2 models"), (1, "tier", "YOUR 3RD + UNIT COSTS"),
    (1, "models", "3 models"), (1, "cost", True), (2, "cost", -1), (2, "cost", "35"),
    (2, "models", "per X\n## heading"), (2, "models", "per [[link|label]]"),
    (2, "models", "per <img src=x>"), (2, "tier", "[[unexpected]]"),
])
def test_inconsistent_or_unsafe_schedule_never_partially_rendered(index, field, value):
    points = _shield()
    points["mfm"]["tiers"][index][field] = value
    assert from_db._unit_price_lines(points) == ["- **1个模型** — 180 分"]
