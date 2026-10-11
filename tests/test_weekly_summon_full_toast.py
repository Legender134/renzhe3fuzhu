"""Explicit summon rejection only; scene ACKs are synthetic, not device joins."""
import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from ninja_daily.visual_flow import FlowStopped
from test_pve_modes import make
from test_weekly_summon_current import graph

FULL = '加入失败，队伍人数已满'
STARTED = '加入失败，队伍已经开始战斗'
TOAST = '玩法_summon_full_toast'
OLD = '日常试炼_join_expired'
TARGET = 'summon_join_summon_S'


def test_summon_full_toast_has_only_the_exact_observed_readonly_contract(graph):
    node = graph[TOAST]
    assert node['recognition'] == dict(type='OCR', param=dict(
        roi=[450, 225, 380, 65], expected=['^' + FULL + '$'],
        threshold=.8, only_rec=False))
    assert node['action'] == {'type': 'DoNothing'}
    assert node['next'] == node['on_error'] == []
    assert graph['玩法_summon_expired']['recognition'] == dict(
        type='Or', param=dict(any_of=[OLD, TOAST]))


def test_original_daily_bounty_and_treasure_expiry_do_not_gain_the_summon_leaf(graph):
    for mode in ('treasure',):
        assert graph['玩法_' + mode + '_expired']['recognition'] == dict(
            type='And', param=dict(all_of=[OLD]))
    assert graph['玩法_bounty_expired']['recognition'] == dict(
        type='Or', param=dict(any_of=[OLD, '玩法_bounty_full_toast']))
    for name, node in graph.items():
        if name != '玩法_summon_expired':
            assert TOAST not in json.dumps(node, ensure_ascii=False), name


def expiry_hit(graph, text, score=.99):
    """Evaluate only expiry composition, with independent OCR observations."""
    root = Path(__file__).resolve().parents[1]
    daily = json.loads((root / 'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf8'))
    nodes = daily | graph

    def hit(name):
        spec = nodes[name]['recognition']; param = spec['param']
        if spec['type'] == 'And':
            return all(hit(child) for child in param['all_of'])
        if spec['type'] == 'Or':
            return any(hit(child) for child in param['any_of'])
        if name not in (TOAST, '日常试炼_join_expired_toast'):
            return False  # No expired-card observation is supplied by these scenes.
        return score >= param['threshold'] and any(
            re.fullmatch(pattern, text) for pattern in param['expected'])

    return bool(hit('玩法_summon_expired'))


@pytest.mark.parametrize('text,score,expected', [
    (FULL, .997217, True), (STARTED, .998635, True), (FULL, .799, False),
    ('', .99, False), ('队伍人数已满', .99, False),
    ('加入失败，队伍人数未满', .99, False), ('加入成功，队伍人数已满', .99, False),
    (FULL + '？', .99, False),
])
def test_only_explicit_known_failure_text_can_expire_pending(graph, text, score, expected):
    assert expiry_hit(graph, text, score) is expected


def rejection_scene(graph, text, score=.99, *, repeat=False):
    session, flow, _, journal, _, identity, counter = make('weekly_summon')
    counter += '_count'
    session.scene = 'lobby'
    session.scenes['retry'] = set(session.scenes['lobby'])
    session.scenes['rejected'] = set(session.scenes['lobby'])
    session.scenes['rejected'].difference_update({TARGET, 'summon_row_' + identity})
    session.scenes['rejected'].update({'summon_refresh','summon_refresh_S'})
    for scene in ('retry', 'rejected'):
        session.texts[(scene, counter)] = '1'
        session.transitions[(scene, 'back')] = 'parent'
    session.transitions[('lobby', TARGET)] = 'rejected'
    session.transitions[('rejected', 'summon_refresh_S')] = 'retry'
    session.transitions[('retry', TARGET)] = 'rejected' if repeat else 'room'
    original = session.recognize

    def recognize(name, image):
        if name == '玩法_summon_expired':
            hit = image == 'rejected' and expiry_hit(graph, text, score)
            return SimpleNamespace(hit=hit, box=[450, 225, 380, 65] if hit else None)
        return original(name, image)

    flow.recognize = recognize
    extra = ('summon_unlocked', 'filter_S_on', 'filter_SS+_off')
    return session, flow, journal, identity, counter, extra


@pytest.mark.parametrize('message', [FULL, STARTED])
def test_explicit_rejection_rescans_then_requires_a_separate_matching_room(graph, message):
    session, flow, journal, identity, counter, extra = rejection_scene(graph, message)
    found = flow.join('summon', (identity,), 8, counter, 7, extra)
    assert found == identity and session.scene == 'room'
    assert session.calls == [('lobby', TARGET), ('rejected', 'summon_refresh_S'), ('retry', TARGET)]
    assert flow.starts == flow.completed == 0 and not journal.receipts


@pytest.mark.parametrize('message,score', [('', .99), ('队伍人数已满', .99), (FULL, .799)])
def test_no_confirmed_rejection_waits_without_a_second_join_or_refresh(graph, message, score):
    session, flow, journal, identity, counter, extra = rejection_scene(graph, message, score)
    with pytest.raises(FlowStopped, match='限定等待'):
        flow.join('summon', (identity,), 8, counter, 7, extra)
    assert [name for _, name in session.calls if name == TARGET] == [TARGET]
    assert not any(name == 'summon_refresh_S' for _, name in session.calls)
    assert session.scene == 'home' and flow.starts == flow.completed == 0 and not journal.receipts
    assert 8 <= session.clock <= 11


def test_repeated_explicit_full_team_failures_keep_the_original_four_join_cap(graph):
    session, flow, journal, identity, counter, extra = rejection_scene(graph, FULL, repeat=True)
    with pytest.raises(FlowStopped, match='限定等待'):
        flow.join('summon', (identity,), 60, counter, 7, extra)
    assert sum(name == TARGET for _, name in session.calls) == 4
    queue = next(item for item in flow.evidence if item.get('kind') == 'queue')
    assert queue['joins'] == 4 and not queue['success'] and queue['refreshes'] <= 13
    assert session.clock <= 63 and session.scene == 'home'
    assert flow.starts == flow.completed == 0 and not journal.receipts
