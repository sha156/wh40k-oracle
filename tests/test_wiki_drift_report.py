import sys
from pathlib import Path
from unittest.mock import patch

from wiki_engine import from_db


def test_zero_is_a_stat_not_a_missing_value():
    model = dict(name="Imperial Space Marine", m=None, t=None, sv=None, w=None, ld=None, oc="1")
    assert from_db.check_drift([model], [{"oc": 0}]) == [
        dict(kind="stat", model=model["name"], field="oc", official="1", zh=0)
    ]
    assert from_db.check_drift([dict(model, oc=0)], [{"oc": "1"}])[0]["official"] == 0
    assert not from_db.check_drift([dict(model, oc=0)], [{"oc": "0"}])
    for missing in (None, "", " "):
        assert not from_db.check_drift([model], [{"oc": missing}])
    assert not from_db.check_drift([model], [{}])


def test_report_keeps_name_collision_separate_from_stat_mismatch():
    unit = "Imperial Space Marine"
    events = [dict(unit=unit, kind="stat", model=unit, field="oc", official="1", zh=0),
              dict(unit=unit, kind="weapon_name_collision", side="射击", statline="1/5/-1/1")]
    report = dict(faction="星际战士", fid="SM", written=1, zh_pages=1, drift=events)
    with patch.object(sys, "argv", ["from_db"]), patch.object(from_db, "generate_all", return_value=[report]), \
            patch.object(Path, "write_text") as write:
        from_db.main()
    write.assert_called_once()
    text = write.call_args.args[0]
    assert f"- {unit} · {unit}/oc：官方 `1` ≠ 中文 `0`" in text.splitlines()
    assert f"- {unit} · 射击武器中文名称冲突：A/S/AP/D `1/5/-1/1`" in text.splitlines()
    assert "None" not in text
