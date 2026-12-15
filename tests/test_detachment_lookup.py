import json
import sqlite3

import pytest

from db_compile.lifecycle import LIFECYCLE_DDL
from web_api import main
from web_api.detachment_lookup import detachment_answer


@pytest.fixture
def database(tmp_path):
    path = tmp_path / "lookup.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript(LIFECYCLE_DDL)
        conn.executescript("""
            CREATE TABLE factions(id, name);
            INSERT INTO factions VALUES ('TAU','T’au Empire'), ('ORK','Orks'), ('SM','Space Marines');
            CREATE TABLE official_mfm_points(faction_slug, source_url, source_sha256, fetched_at,
                                            kind, section, tier, unit_name, models, cost, ordinal);
            CREATE TABLE official_mfm_detachments(faction_slug, source_url, fetched_at, name, dp, disposition_json);
            CREATE TABLE enhancements(faction_id, detachment_id, detachment_name);
            CREATE TABLE detachments(id, faction, name_en, name_zh, detachment_id, detachment_name);
            CREATE TABLE abilities(id, name_en, effect_dsl_json);
            INSERT INTO detachments VALUES ('hunter','TAU','Hunter’s Instincts','狩猎本能','pack','Kroot Hunting Pack'),
                ('fighter','TAU','Skirmish Fighters','特遣队','pack','Kroot Hunting Pack'),
                ('keyword','TAU','KEYWORDS','关键词','pack','Kroot Hunting Pack'),
                ('other','ORK','Other','错阵营','pack','Kroot Hunting Pack'),
                ('historical','TAU','Markerlight Precision','标记光精准','starfire','Starfire Cadre'),
                ('fp11e-tau-aac-det','TAU','Expert Fieldcraft','野战专精',NULL,NULL);
            INSERT INTO enhancements VALUES ('TAU','pack','Kroot Hunting Pack'),
                ('TAU','starfire','Starfire Cadre'), ('TAU','fp11e-tau-aac','Advanced Acquisition Cadre');
        """)
        for slug, names in [('tau-empire', ['KROOT HUNTING PACK', 'ADVANCED ACQUISITION CADRE']),
                            ('orks', ['KROOT HUNTING PACK']), ('space-marines', ['GLADIUS TASK FORCE']),
                            ('black-templars', ['RIGHTEOUS CRUSADERS'])]:
            source = (slug, 'https://40k-rules.warhammer-community.com/en/' + slug, '2026-11-29T06:00:00Z')
            conn.execute('INSERT INTO official_mfm_points(faction_slug,source_url,fetched_at,source_sha256) '
                         'VALUES (?,?,?,?)', (*source, 'a' * 64))
            for number, name in enumerate(names):
                conn.execute('INSERT INTO official_mfm_detachments VALUES (?,?,?,?,?,?)', (*source, name, number, '[]'))
        link = dict(id='detfp11e-tau-aac-det', faction='TAU', name_en='Expert Fieldcraft',
                    detachment='Advanced Acquisition Cadre',
                    materialize=dict(from_table='detachments', from_id='fp11e-tau-aac-det', from_column='rule_text'))
        conn.execute('INSERT INTO abilities VALUES (?,?,?)', (link['id'], link['name_en'], json.dumps(link)))
    return path


@pytest.mark.parametrize('question', ['钛帝国有哪些团策', '钛帝国的团策都有什么', '钛帝国有哪些分遣队？', '请列出钛帝国的分队规则。',
                                      'List all detachments for the T’au Empire.', 'Which detachments can Tau take?',
                                      'How many detachments does the T’au Empire have?', 'T’au Empire detachment rules',
                                      'TAU的团策清单', 'T’au Empire有几个分队？', '钛帝国分队有哪些'])
def test_matched_list_uses_dated_parents_and_all_named_rules(database, question):
    answer, text = detachment_answer(question, database)
    assert '2 个分遣队' in text and '3 条具名团策' in text and '2026-11-29' in text
    assert '克鲁特猎群' in text and '狩猎本能' in text and '特遣队' in text and '野战专精' in text
    assert not any(term in text for term in ('标记光精准', '错阵营', '关键词'))
    assert not answer.degraded and not answer.entity_card and len(answer.calc) == 2
    assert answer.cites[0].url == 'https://40k-rules.warhammer-community.com/en/tau-empire'
    assert answer.cites[1].book == '本地规则库'


@pytest.mark.parametrize('question', ['钛帝国有多少单位？', '钛帝国的团策怎么用？', '钛帝国有哪些战略？',
                                      'Which Orks detachment is best?', 'List T’au and Orks detachments',
                                      'What are the 10th edition Tau detachments?', 'Kroot Hunting Pack detachment rules',
                                      'List detachments for Orks and their enhancements', 'Space Wolves vs Orks detachments',
                                      '钛帝国和兽人的分队有哪些', '钛帝国第10版有哪些团策', '星火核心队的团策是什么',
                                      '钛帝国有哪些团策和强化？', '钛帝国的团策都有什么，哪些适合我？', '钛帝国登舰作战有哪些分队'])
def test_unrelated_or_mixed_requests_do_not_use_list_route(database, question):
    assert detachment_answer(question, database) is None


def test_ambiguous_or_wrong_identity_links_cannot_supply_rules(database):
    with sqlite3.connect(database) as conn:
        conn.execute("INSERT INTO enhancements VALUES ('TAU','duplicate','Kroot Hunting Pack')")
        conn.execute("UPDATE abilities SET effect_dsl_json=replace(effect_dsl_json,'TAU','ORK')")
    answer, text = detachment_answer('钛帝国的团策都有什么', database)
    assert answer.degraded and text.count('待核实') == 2
    assert '野战专精' not in text and '狩猎本能' not in text and len(answer.cites) == 1


@pytest.mark.parametrize('field', ['name_en', 'id', 'faction', 'materialize'])
def test_parent_link_requires_complete_identity(database, field):
    with sqlite3.connect(database) as conn:
        link = json.loads(conn.execute('SELECT effect_dsl_json FROM abilities').fetchone()[0])
        link[field] = 'other'
        conn.execute('UPDATE abilities SET effect_dsl_json=?', (json.dumps(link),))
    answer, text = detachment_answer('钛帝国有哪些团策', database)
    assert answer.degraded and '野战专精' not in text and '狩猎本能' in text


@pytest.mark.parametrize('question', ['Orks detachments', '兽人有哪些分遣队', 'What are the Orks detachments?'])
def test_other_factions_use_their_own_rules(database, question):
    answer, text = detachment_answer(question, database)
    assert answer.cites[0].url.endswith('/orks') and '错阵营' in text and '狩猎本能' not in text


def test_old_or_unverified_catalogue_cannot_assert_zero(database):
    with sqlite3.connect(database) as conn:
        conn.execute("UPDATE official_mfm_points SET source_sha256=NULL")
    assert detachment_answer('钛帝国有哪些分队', database) is None
    assert detachment_answer('钛帝国有哪些分队', database.with_name('absent')) is None


def test_chapter_does_not_inherit_other_lists(database):
    chapter, text = detachment_answer('黑色圣堂有哪些团策', database)
    assert 'Righteous Crusaders' in text and 'Gladius' not in text
    assert chapter.cites[0].url.endswith('/black-templars')
    assert detachment_answer('List Black Templars detachments', database)[1] == text
    general, text = detachment_answer('星际战士有哪些团策', database)
    assert 'Gladius Task Force' in text and 'Crusaders' not in text
    assert general.cites[0].url.endswith('/space-marines')


def test_chat_bypasses_model_preserves_history_and_streams_all_rows(database, monkeypatch):
    monkeypatch.setattr(main, 'DB_PATH', database)
    monkeypatch.setattr(main, 'retrieval_enabled', lambda: True)
    monkeypatch.setattr(main, '_make_clients', lambda: pytest.fail('inventory asked the model'))
    monkeypatch.setattr(main, '_SESSIONS', main.SessionStore())
    request = main.ChatRequest(question='钛帝国的团策都有什么', session_id='list')
    result = main._run_answer(request)
    stream = ''.join(main._stream_answer(result))
    assert stream.count('event: calc') == stream.count('event: cite') == 2
    assert 'event: done' in stream and 'event: entityCard' not in stream
    assert '野战专精' in stream and '特遣队' in stream
    with main._SESSIONS.session('list') as session:
        assert session.history[0]['content'] == request.question
        assert '特遣队' in session.history[1]['content']
