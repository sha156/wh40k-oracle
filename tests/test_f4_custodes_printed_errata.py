import base64
import json
from pathlib import Path
from uuid import UUID


MANIFEST = Path(__file__).resolve().parents[1] / "scripts/f4_custodes_printed_errata_sources.json"
TRACKER = json.loads(MANIFEST.read_bytes())
REVIEW = TRACKER["publisher_review"]


def test_web_publication_preserves_printed_dates_and_blocked_coverage():
    assert REVIEW["faction_id"] == "6cc4ee5e-3bc6-4142-8147-2e1a9fb6e82c"
    assert REVIEW["publication_id"] == "44022c7f-4c45-4ba6-a3c8-4beeadee8a85"
    assert REVIEW["publication"] == "Codex: Adeptus Custodes"
    assert (REVIEW["versionCode"], REVIEW["releaseDate"]) == ("1.6", "2026-10-23T09:45:01.516Z")
    assert REVIEW["effective_date"] is None
    assert REVIEW["ready_to_apply"] is False
    assert REVIEW["canonical_cards"] == {"complete": 0, "required": 11}
    for lang in ("en", "zh"):
        printed = TRACKER["sources"][f"update-{lang}"]
        assert (printed["revision"], printed["catalogue_date"]) == ("1.0", "2026-10-14")
        assert printed["printed_date"] is printed["effective_date"] is None
        capture = REVIEW["captures"][lang]
        for key, path in (("log", "update-log"), ("updates", "adeptus-custodes/updates"), ("panel", "adeptus-custodes")):
            assert capture[key] == f"https://40k-rules.warhammer-community.com/{lang}/{path}"
            assert len(bytes.fromhex(capture[f"{key}_sha256"])) == 32


def test_correction_anchors_identify_only_the_scoped_changes():
    corrections = REVIEW["corrections"]
    assert set(corrections) == {"custodes-update-01", "custodes-update-02"}
    enhancement = corrections["custodes-update-01"]
    leader = corrections["custodes-update-02"]
    assert enhancement["correction_id"] == "a3ff6ed6-efd1-4d03-a1b4-bfd68d74e4a8"
    assert enhancement["scope"] == "enhancement_replacement"
    assert enhancement["heading"] == {"en": "AURIC CHAMPIONS, SUPERIOR CREATION", "zh": "金甲勇士, 超凡造物"}
    assert leader["correction_id"] == "d21a0c90-5dd3-47b4-a360-417bcd5951f2"
    assert leader["scope"] == "add_core_ability_leader"
    assert leader["heading"] == {
        "en": "Shield-Captain on Dawneagle Jetbike, Core Abilities Section", "zh": "晨鹰喷气摩托盾卫连长，核心技能部分",
    }
    for entry in corrections.values():
        assert entry["current_local_target"] is None
        assert base64.urlsafe_b64decode(entry["anchor"] + "==") == UUID(entry["correction_id"]).bytes


def test_leader_panel_names_are_unordered_and_scoped_to_attachments():
    panel = REVIEW["leader_panel"]
    assert panel["scope"] == "named_attachments_only"
    assert panel["leader"] == {"en": "SHIELD-CAPTAIN ON DAWNEAGLE JETBIKE", "zh": "晨鹰喷气摩托盾卫连长"}
    assert set(panel["targets"]["en"]) == {"GYRFALCON JETBIKE SODALITY", "VERTUS PRAETORS"}
    assert set(panel["targets"]["zh"]) == {"骁骑禁军", "鹘鹰喷气摩托兄弟会"}
