import pytest

from agent import tools


@pytest.fixture(scope='module')
def resolver():
    if not tools.DB_PATH.exists():
        pytest.skip('local unit database required')
    return tools._get_default_resolver()


@pytest.mark.parametrize('name', ['xv8', 'XV-8', 'ＸＶ８', 'XV8危机战斗服'])
def test_xv8_returns_three_crisis_candidates(resolver, name):
    rows = resolver.resolve_candidates(name)
    assert {r.id for r in rows} == {'000003699', '000003700', '000003701'}
    assert all(r.match == 'code' and r.source and r.faction == 'TAU' for r in rows)
    result = resolver.resolve(name)
    assert result.confidence == 'ambiguous' and result.canonical_id is None
    assert {resolver.resolve(label).canonical_id for label in result.candidates} == {r.id for r in rows}


def test_distinct_codes_and_variant(resolver):
    for name, uid in [('XV85', '000001478'), ('XV86', '000000402'), ('XV88', '000000433'),
                      ('XV8危机战斗服（Fireknife）', '000003700')]:
        assert resolver.resolve(name).canonical_id == uid
    for name in ('XV8A', 'XV888', 'XV25', 'XV8虚构版', '(XV89)舷炮战斗服', 'fakeXV8'):
        assert not resolver.resolve(name).canonical_id


def test_shared_name_returns_faction_candidates(resolver):
    rows = resolver.resolve_candidates('噪音战士')
    assert {(r.id, r.faction) for r in rows} == {('000004088', 'EC'), ('000004099', 'CSM')}
    assert all(r.match == 'legacy' and r.source for r in rows)
    assert '旧译名' in tools.entity_resolver('噪音战士')['note']
    for name in ('Noise Marines', '音爆战士', 'Land Raider', '兰德掠袭者坦克'):
        assert len({r.faction for r in resolver.resolve_candidates(name)}) >= 2
        assert not resolver.resolve(name).canonical_id
    assert resolver.resolve('兰德掠袭者坦克 (GK)').canonical_id == '000000391'
    assert resolver.resolve('基利曼 (SM)').canonical_id == '000000138'
    assert resolver.resolve('基利曼 (GK)').canonical_id is None


def test_short_faction_names_resolve(resolver):
    assert tools.list_faction_units('死灵')['faction_id'] == 'NEC'


@pytest.mark.parametrize('name,expected', [('XV88 (TAU)', {'000000433'}),
                                           ('XV8（钛帝国）', {'000003699', '000003700', '000003701'}),
                                           ('XV8 (EC)', set())])
def test_code_candidates_respect_explicit_faction(resolver, name, expected):
    result = tools.entity_resolver(name, resolver)
    rows = result.get('identities', [])
    assert {row['id'] for row in rows} == expected
    assert all(row['match'] == 'code' and row['source'] for row in rows)
    assert result['canonical_id'] == (next(iter(expected)) if len(expected) == 1 else None)


@pytest.mark.parametrize('faction,expected', [('EC', '000004088'), ('CSM', '000004099')])
def test_legacy_qualifier_narrows_candidates_without_confirming_prices(resolver, faction, expected):
    result = tools.entity_resolver(f'噪音战士 ({faction})', resolver)
    row, = result['identities']
    assert row['id'] == expected and row['match'] == 'legacy' and row['faction'] == faction
    assert result['canonical_id'] is None and '旧译名' in result['note']
    assert not resolver.resolve_candidates('噪音战士 (TAU)')


def test_guilliman_short_form_reviewed_alias(resolver):
    row, = resolver.resolve_candidates('基利曼')
    assert row.id == '000000138' and row.match == 'alias' and row.source
    assert resolver.resolve('基利曼').confidence == 'exact'


def test_fabricated_name_still_unresolved(resolver):
    assert not resolver.resolve('Flamestorm Drake').canonical_id
    assert not resolver.resolve_candidates('Flamestorm Drake')


def test_retired_spellings_have_evidence_but_do_not_supply_prices(resolver):
    from corpus_policy import retired_alias_spellings
    from db_compile.aliases import historical_identities

    rows = historical_identities()
    assert {row[0] for row in rows} == retired_alias_spellings()
    for spelling, uid, en, faction, source in rows:
        assert source and resolver._unit_meta[uid][::2] == (en, faction)
    candidates = resolver.resolve_candidates('仇天使机甲')
    assert {row.name_en for row in candidates} == {'Mortifiers'}
    assert all(row.match == 'legacy' for row in candidates)
    assert not resolver.resolve('仇天使机甲').canonical_id
    assert '旧译名' in tools.entity_resolver('仇天使机甲')['note']
