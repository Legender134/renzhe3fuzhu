"""Observed tier16 row identity; fake progress variants are explicit logic fixtures."""
from types import SimpleNamespace

import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make
from test_arena_daily_graphs import graph


def setup(tmp_path, progress='8/16', target=16):
    session, flow, journal = make(tmp_path)
    session.scene = 'after'
    page = session.scenes['after']
    page['arena_daily_weapon_goal'] = '释放%d次武器技能' % target
    page['arena_daily_weapon_value'] = progress
    page.pop('arena_daily_weapon_active')
    page['arena_daily_weapon_tier16_active'] = True
    return session, flow, journal


@pytest.mark.parametrize('progress,state', [('8/16', 'in_progress'), ('9/16', 'in_progress'), ('15/16', 'in_progress'), ('16/16', 'tier_claimable')])
def test_positive_tier16_identity_preserves_dynamic_progress_and_is_never_terminal(tmp_path, progress, state):
    session, flow, journal = setup(tmp_path, progress)
    result = arena_daily.read(flow)
    assert result['objectives'][1]['state'] == state
    assert result['objectives'][1]['current'] == int(progress.split('/')[0])
    assert not result['all_terminal'] and len(result['diagnostics']) == 2
    assert session.captures == 2 and not session.calls and not journal.data['receipts']


def test_unobserved_target_does_not_use_tier16_identity(tmp_path):
    session, flow, journal = setup(tmp_path, '8/32', 32)

    def no_new_leaf(current, node, image):
        assert node != 'arena_daily_weapon_tier16_active'

    session.recognition_hook = no_new_leaf
    with pytest.raises(FlowStopped): arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('problem', ['missing', 'bad_hit', 'bad_box', 'second_frame', 'terminal_conflict', 'denominator', 'overflow'])
def test_missing_positive_identity_or_conflict_never_proves_active(tmp_path, problem):
    session, flow, journal = setup(tmp_path)
    page = session.scenes['after']
    if problem == 'missing': page.pop('arena_daily_weapon_tier16_active')
    if problem == 'terminal_conflict':
        page['arena_daily_weapon_value'] = '16/16'
        page['arena_daily_weapon_terminal'] = True
    if problem == 'denominator': page['arena_daily_weapon_value'] = '8/8'
    if problem == 'overflow': page['arena_daily_weapon_value'] = '17/16'

    def fail(current, node, image):
        if node == 'arena_daily_weapon_tier16_active':
            if problem == 'bad_hit': return SimpleNamespace(hit=None, box=None)
            if problem == 'bad_box': return SimpleNamespace(hit=True, box=None)

    def lose(current):
        if problem == 'second_frame' and current.captures == 2:
            page.pop('arena_daily_weapon_tier16_active')

    session.recognition_hook = fail
    session.frame_hook = lose
    with pytest.raises(FlowStopped): arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('part', ['title', 'goal', 'value'])
def test_new_identity_cannot_replace_any_complete_row_field(tmp_path, part):
    session, flow, journal = setup(tmp_path)
    session.scenes['after'].pop('arena_daily_weapon_' + part)
    with pytest.raises(FlowStopped): arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


def test_tier16_terminal_still_needs_existing_terminal_proof_and_equal_count(tmp_path):
    session, flow, journal = setup(tmp_path, '16/16')
    page = session.scenes['after']
    page.pop('arena_daily_weapon_tier16_active')
    page['arena_daily_weapon_terminal'] = True
    result = arena_daily.read(flow)
    assert result['all_terminal'] and result['objectives'][1]['state'] == 'terminal'
    assert not session.calls and not journal.data['receipts']


def test_tier16_graph_has_conjunctive_positive_proofs_without_action_or_threshold_relaxation():
    nodes = graph()
    active = nodes['玩法_arena_daily_weapon_tier16_active']
    assert active['recognition'] == {'type': 'And', 'param': {
        'all_of': ['玩法_arena_daily_weapon_tier16_icon', '玩法_arena_daily_weapon_tier16_amount',
                   '玩法_arena_daily_weapon_tier16_bright'], 'box_index': 0}}
    assert active['action'] == {'type': 'DoNothing'} and not active['next']
    icon = nodes['玩法_arena_daily_weapon_tier16_icon']['recognition']
    assert icon == {'type': 'TemplateMatch', 'param': {'roi': [1170, 274, 58, 61],
        'template': ['local-arena-weapon-tier16-star.png'], 'threshold': .94}}
    amount = nodes['玩法_arena_daily_weapon_tier16_amount']['recognition']
    assert amount == {'type': 'OCR', 'param': {'roi': [1170, 336, 72, 23],
        'expected': [r'^[xX×]\s*(?:500|550)$'], 'threshold': .8}}
    assert nodes['玩法_arena_daily_weapon_tier16_bright']['recognition'] == {'type': 'ColorMatch', 'param': {
        'roi': [1153, 274, 14, 77], 'lower': [[170, 195, 215]], 'upper': [[205, 232, 250]],
        'count': 1000, 'connected': False}}
    assert nodes['玩法_arena_daily_weapon_active']['recognition']['type'] == 'ColorMatch'
    assert nodes['玩法_arena_daily_weapon_terminal']['recognition']['type'] == 'And'
