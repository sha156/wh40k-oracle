"""Stage a text-only Black Library card file from verified offline detail captures."""
from __future__ import annotations

import argparse
import html
import json
from pathlib import Path

from db_compile.ability_localization import ability_content_text
from db_compile.blacklibrary_cards import card_text
from db_compile.blacklibrary_identity import quarantined_detail
from db_compile.blacklibrary_snapshot import checked_json, sha, unique_records
from scripts.fetch_blacklibrary_snapshot import DETAIL_PATH, parsed_detail, source_id, write_json


def _power_entries(data):
    entries = []
    seen = set()
    for power in data.get("powerDTOS") or ():
        if (power.get("gameId") != 2 or power.get("powerType") != 5 or power.get("status") != 1
                or power.get("topName") != data["topName"] or power.get("unitName") != data["unitName"]
                or source_id(power) in seen):
            return None
        seen.add(source_id(power))
        effect = json.loads(power.get("effect") or "{}")
        body = effect.get("contentHtml") or html.escape(ability_content_text(effect.get("content")))
        note = str(effect.get("remark") or "").strip()
        if note:
            body = f"<p>{html.escape(note)}</p>{body}"
        entries.append({"id": power["id"], "name": power["powerName"], "contentHtml": body})
    return entries


def stage_cards(snapshot: Path, output: Path):
    if output.suffix != ".json" or output.resolve().is_relative_to(snapshot.resolve()):
        raise ValueError("Output must be a separate JSON file outside the source snapshot")
    manifest_bytes = (snapshot / "manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["game_id"] != 2 or manifest["schema_version"] != 1:
        raise ValueError("Unexpected Black Library snapshot")
    inventory = manifest["outputs"]["units.json"]
    units = unique_records(checked_json(snapshot, "units.json", inventory["sha256"]))
    if (not units or len(units) != inventory["records"]
            or manifest.get("details_progress") != {"processed": len(units), "expected": len(units)}):
        raise ValueError("Incomplete Black Library inventory")
    cards = {}
    excluded = {}
    for sid, unit in units.items():
        key = "unit-details/" + sha(sid.encode())[:16]
        meta = manifest["requests"].get(key)
        if not meta or meta.get("status") not in ("captured", "source_empty", "failed", "ignored_empty_listing"):
            raise ValueError(f"Missing Black Library detail capture status for {sid}")
        if meta["status"] in ("failed", "ignored_empty_listing"):
            excluded[sid] = "no verified capture"
            continue
        raw = checked_json(snapshot, meta["path"], meta["sha256"])
        query = {"gameId": 2, "topName": unit["topName"], "unitName": unit["unitEnglishName"]}
        if (unit["gameId"] != 2 or not query["unitName"] or meta["method"] != "POST"
                or raw["endpoint"] != DETAIL_PATH or meta["endpoint"] != DETAIL_PATH
                or raw["request"] != query or meta["request"] != query
                or raw["fetched_at"] != meta["fetched_at"] or str(raw["envelope"]["code"]) != "200"):
            raise ValueError(f"Unverified detail request for {sid}")
        data = raw["envelope"]["data"]
        if not data:
            excluded[sid] = "empty detail"
            continue
        if source_id(data) != sid or any(data.get(field) != unit[field] for field in
                                        ("gameId", "unitEnglishName", "topName", "unitName")):
            raise ValueError(f"Black Library identity mismatch for {sid}")
        record = {"id": sid, "name_en": data["unitEnglishName"], "faction_zh": data["topName"],
                  "capture_sha256": meta["sha256"], "fetched_at": raw["fetched_at"]}
        if quarantined_detail(record):
            excluded[sid] = "requires source review"
            continue
        entries = _power_entries(data)
        if entries is None:
            excluded[sid] = "inconsistent ability identity"
            continue
        detail = parsed_detail(data) or {}
        text = card_text(detail)
        if entries:
            powers = card_text({"能力": entries})
            if powers["entries"]:
                text["entries"] = powers["entries"]
            text["labels"] = powers["labels"] or text["labels"]
        cards[sid] = {**record, **text}
    if not cards:
        raise ValueError("No verified Black Library cards")
    digest = write_json(output, {"schema_version": 1, "game_id": 2, "excluded": excluded,
                                 "manifest_sha256": sha(manifest_bytes), "cards": cards})
    return {"cards": len(cards), "excluded": excluded, "sha256": digest}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--snapshot", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    print(json.dumps(stage_cards(args.snapshot, args.output), ensure_ascii=False))
