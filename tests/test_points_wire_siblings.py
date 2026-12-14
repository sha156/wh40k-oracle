import json

import pytest

from agent.tools import calc_points
from tests.test_calc_points_wire_history import _history, _wire
from tests.test_points_sibling_sources import CAPTURE, db


def test_full_history_and_sibling_provenance_fit_together(db):
    payload = calc_points(["地狱兽"], db_path=db)
    group, = payload["units"]
    for uid, name, cost in (("000000001", "Pedro Kantor", 80),
                            ("000000002", "Marneus Calgar in Armour of Antilochus", 155)):
        payload["units"].append({**_history(name, cost), "unit_id": uid, "name_en": name,
                                 "resolved_via": {"canonical_id": uid, "confidence": "exact"}})
    wire = _wire(payload)
    expected = [{key: value for key, value in row.items() if key != "points_sources"}
                for row in payload["units"][1:]]
    assert wire == {**{k: v for k, v in payload.items() if k != "official_sources"},
                    "units": [group, *expected]}


@pytest.mark.parametrize("change", ["exact", "reverse", "different_capture", "subset", "extra_field"])
def test_only_exact_ordered_capture_index_can_be_removed(change):
    links = [{"url": "https://example.org/prices", "fetched_at": timestamp}
             for timestamp in (CAPTURE, "2026-12-10T12:33:10.000000+00:00")]
    siblings = [{"points_sources": [{**link, "status": "published_snapshot"}]} for link in links]
    group = {**siblings[0], "same_name_other_factions": siblings[::-1]}
    if change == "reverse":
        links.reverse()
    elif change == "different_capture":
        links[0]["fetched_at"] = CAPTURE[:10]
    elif change == "subset":
        links.pop()
    elif change == "extra_field":
        links[0]["scope"] = "localized_price_heading"
    payload = {"units": [group], "official_sources": links, "note": ""}
    payload["note"] = "x" * (4001 - len(json.dumps(payload)))
    wire = _wire(payload)
    if change == "exact":
        assert wire == {"units": [group], "note": payload["note"]}
    else:
        assert wire == payload
