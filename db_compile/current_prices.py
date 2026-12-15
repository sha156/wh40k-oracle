"""Project the installed MFM ledger without writing to the database."""
from __future__ import annotations

import json
import re
from contextlib import closing
from datetime import datetime
from pathlib import Path
from typing import TypedDict
from urllib.parse import urlsplit

from db_compile import mfm
from db_compile.lifecycle import Lifecycle, read_only
from db_compile.mfm_sync import operational_factions
from db_compile.point_tiers import minimum_unit_cost


class PriceSchedule(TypedDict):
    points: int | None
    items: list[dict]
    mfm: dict


class CurrentPrices:
    """One read snapshot per request or batch. write_ledger replaces all rows."""

    def __init__(self, conn):
        self.schedules = {}
        self._source_only = False
        self._empty = False
        fields = {row[1] for row in conn.execute('PRAGMA table_info(official_mfm_points)')}
        installed = bool(conn.execute('PRAGMA table_info(official_mfm_detachments)').fetchone())
        complete = {'section', 'source_sha256', 'ordinal', 'fetched_at'} <= fields
        self.has_ledger = installed or complete
        if not complete:
            return
        if not {'faction_slug', 'unit_name', 'kind', 'tier', 'models', 'cost', 'source_url'} <= fields:
            return

        pages = {}
        captures = set()
        for slug, url, digest, captured in conn.execute(
                "SELECT DISTINCT faction_slug,source_url,source_sha256,fetched_at FROM official_mfm_points"):
            if slug in pages or slug not in mfm.MFM_SLUG_TO_FACTION:
                return
            try:
                datetime.fromisoformat(captured)
                source = urlsplit(url)
            except (TypeError, ValueError):
                return
            if (source.scheme != 'https' or not source.hostname or source.path.rsplit('/', 1)[-1] != slug
                    or not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest)):
                return
            pages[slug] = {'url': url, 'sha256': digest, 'rows': []}
            captures.add(captured)
        if len(captures) > 1:
            return
        for slug, section, name, tier, models, cost in conn.execute(
                "SELECT faction_slug,section,unit_name,tier,models,cost FROM official_mfm_points "
                "WHERE kind='unit' ORDER BY faction_slug,ordinal"):
            if (type(cost) is not int or cost < 0
                    or not all(isinstance(value, str) and value.strip() for value in (section, name, tier, models))):
                return
            pages[slug]['rows'].append(dict(unit=name, kind='unit', section=section,
                                            tier=tier, models=models, cost=cost))
        if not any(page['rows'] for page in pages.values()):
            self._empty = True
            self.has_ledger = installed
            return
        captured = captures.pop()
        snapshot = {'pages': pages, 'fetched_at': captured}
        factions = operational_factions(snapshot)
        try:
            selected, _, _ = mfm._canonical_rows(conn, factions, snapshot)
        except mfm.MfmParseBroken:
            return
        self._source_only = not installed and not selected
        archived = Lifecycle(conn).archived_unit_ids(conn)
        for fid, name, uid, _, _, rows, receipt in selected:
            if uid in archived:
                continue
            base = mfm._base_prices(rows, f'{fid}/{name}')
            if not base:
                continue
            items = [dict(desc=desc, cost=cost) for desc, cost in base.items()]
            tiers = [dict(tier=t, models=models, cost=cost) for t, models, cost in rows]
            source = dict(current=True, fetched_at=captured, source_url=mfm.MFM_BASE, tiers=tiers)
            source.update(receipt or {})
            self.schedules[uid] = PriceSchedule(points=minimum_unit_cost(items), items=items, mfm=source)

    def current_price(self, unit_id: str) -> PriceSchedule | None:
        return self.schedules.get(unit_id)

    def points_json(self, unit_id, stored):
        """Keep legacy schema support and separately labelled historical evidence."""
        if not self.has_ledger and not self._empty:
            return stored
        schedule = self.current_price(unit_id)
        if schedule:
            return json.dumps(schedule)
        try:
            source = json.loads(stored or '{}').get('mfm') or {}
        except (ValueError, AttributeError, TypeError):
            return None
        if not isinstance(source, dict):
            return None
        if not self.has_ledger:
            if source.get('current') is True and not (source.get('fetched_at') and source.get('source_sha256')
                                                      and source.get('tiers')):
                return None
            return stored
        if self._source_only and not source:
            return stored
        return stored if source.get('current') is False else None


def current_price(unit_id: str, *, db_path=Path(__file__).resolve().parents[1] / 'db/wh40k.sqlite') -> PriceSchedule | None:
    with closing(read_only(db_path)) as conn:
        return CurrentPrices(conn).current_price(unit_id)
