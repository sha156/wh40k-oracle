"""Apply the database policy to wiki identities and rendered historical pages."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import re

from db_compile.lifecycle import Lifecycle, REMOVED_11E_DATE, REMOVED_11E_NOTE, read_only
from wiki_engine.models import WikiPage, WikiPageFrontmatter


def is_current_rule(kind: str, rule_id: str, *, db_path=None) -> bool:
    policy = Lifecycle.from_path(db_path or Path(__file__).resolve().parents[1] / 'db/wh40k.sqlite')
    return policy is None or policy.is_current_rule(kind, rule_id)


def removed_rule_result(query, policy, db_path):
    """Exact rule history remains addressable after removal from navigation."""
    if policy is None or not query.strip():
        return None
    key = query.strip().casefold()
    hits = []
    for (kind, uid), row in policy.removed_rules.items():
        if key == uid or any(key == (row.get(field) or '').casefold()
                             for field in ('name_en', 'name', 'name_zh')):
            hits.append(dict(row, id=uid, entity_type=kind, status='removed_11e',
                             effective_date=REMOVED_11E_DATE))
    if not hits:
        return None
    if not any(hit['id'] == key for hit in hits):
        with closing(read_only(db_path)) as conn:
            if policy.has_current_namesake(conn, query.strip()):
                return None
    result = {'found': True, 'page': None, 'current_play': False, 'note': REMOVED_11E_NOTE}
    if len(hits) > 1:
        return dict(result, ambiguous=True, candidates=hits)
    hit = hits[0]
    fm = WikiPageFrontmatter(id=hit['id'], type=hit['entity_type'], current_play=False,
                             name_en=hit.get('name_en') or hit.get('name'), name_zh=hit.get('name_zh'),
                             faction=hit.get('faction') or hit.get('faction_id'),
                             sources=[{'book': 'Faction Pack', 'date': REMOVED_11E_DATE}])
    return dict(result, historical_record=hit, page=WikiPage(fm, REMOVED_11E_NOTE))


def filter_detachment_links(page, wiki_root, policy):
    """A stale container can still link to a removed rule by its old slug."""
    from wiki_engine.operations.query_op import read_page_header

    if page.fm.type != 'detachment' or not policy or not policy.removed_rules:
        return
    root = wiki_root.resolve()
    lines = []
    for line in page.body.splitlines(keepends=True):
        match = re.match(r'^- \[\[([^|\\]+\.md)\\?\|', line)
        if match:
            path = (root / match[1]).resolve()
            header = read_page_header(path) if path.is_relative_to(root) and path.is_file() else None
            fm = WikiPageFrontmatter.from_yaml_text(header) if header else None
            if fm and not current_page(fm, policy):
                continue
        lines.append(line)
    page.body = ''.join(lines)


def page_scope(fm, policy):
    from wiki_engine.from_db import FACTION_DIRS

    faction = next((fid for fid, name in FACTION_DIRS.items() if name == fm.faction), fm.faction)
    eid = str(fm.id)
    parent_name = fm.name_en if fm.type == "detachment" else fm.detachment
    parent_id = fm.detachment_id
    if fm.type == "detachment":
        # Older pages use a rule ID in fm.id. Only a catalogue binding can
        # promote that page to a container identity.
        eid = parent_id or policy.detachment_id_for_name(faction, parent_name or "")
    return faction, fm.type, eid, parent_id, parent_name


def historical_page(wiki_root, hit, policy):
    """Resolve an archived page independently of the current navigation index."""
    from wiki_engine.from_db import FACTION_DIRS
    from wiki_engine.models import WikiPage, WikiPageFrontmatter
    from wiki_engine.operations.query_op import read_page_header

    directory = {"unit": "units", "enhancement": "enhancements",
                 "stratagem": "stratagems", "detachment": "detachments"}.get(hit["entity_type"])
    if directory is None:
        return None
    faction = FACTION_DIRS.get(hit["faction_id"], hit["faction_id"])
    parent = wiki_root / "factions" / faction if faction else wiki_root / "core-rules"
    matches = []
    for path in (parent / directory).glob("*.md"):
        header = read_page_header(path)
        fm = WikiPageFrontmatter.from_yaml_text(header) if header is not None else None
        if fm is None:
            continue
        faction_id, kind, eid, _, _ = page_scope(fm, policy)
        if (faction_id, kind, eid) == (hit["faction_id"], hit["entity_type"], hit["id"]):
            matches.append(path)
    if len(matches) != 1:
        return None
    page = WikiPage.from_markdown(matches[0].read_text(encoding="utf-8"))
    if page is not None:
        faction_id, kind, eid, _, _ = page_scope(page.fm, policy)
        if (faction_id, kind, eid) == (hit["faction_id"], hit["entity_type"], hit["id"]):
            return page
    return None


def current_page(fm, policy=None):
    if fm.type == "redirect" or fm.lifecycle or fm.current_play is False:
        return False
    if getattr(policy, "removed_rules", None) and not policy.is_current_rule(fm.type, str(fm.id)):
        return False
    if policy is None or not (policy.decisions or policy.containers):
        return True
    faction, kind, eid, parent_id, parent_name = page_scope(fm, policy)
    return policy.current(faction, kind, eid, parent_id=parent_id, parent_name=parent_name)


def mark_page(page, policy, *, faction=None, parent_id=None):
    fid, kind, eid, bound_parent, name = page_scope(page.fm, policy)
    fid = faction or fid
    parent_id = parent_id or bound_parent
    decision = policy.archived(fid, kind, eid, parent_id=parent_id, parent_name=name)
    if decision:
        page.fm.lifecycle = asdict(decision)
        page.body = (
            f"> 历史资料 · {decision.source} ({decision.revision}) · {decision.reason}\n\n"
            + page.body
        )
    if not policy.current(fid, kind, eid, parent_id=parent_id, parent_name=name):
        page.fm.current_play = False
