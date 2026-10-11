"""Whole-field fallback is limited to one missed fraction on the current frame."""
from types import SimpleNamespace
import pytest

from ninja_daily import arena_daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_objectives import make


def whole_only(session, text='4/8'):
    session.scene = 'after'
    row = session.scenes['after']
    row.pop('arena_daily_weapon_value')
    row['arena_daily_weapon_value_whole'] = text


def test_missing_detected_fraction_uses_complete_current_frame_whole_field(tmp_path):
    session, flow, journal = make(tmp_path)
    whole_only(session)
    result = arena_daily.read(flow)
    assert result['objectives'][1]['current'] == 4
    assert result['objectives'][1]['target'] == 8
    assert result['objectives'][1]['state'] == 'in_progress'
    assert len(journal.diagnostics) == 2 and not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('original', ['3/8', '4/9', ['3/8', '4/8'], 'D3/8'])
def test_detected_fraction_keeps_original_success_or_error_without_fallback(tmp_path, original):
    session, flow, journal = make(tmp_path)
    session.scenes['before']['arena_daily_weapon_value'] = original
    session.scenes['before']['arena_daily_weapon_value_whole'] = '4/8'
    def recognize(current, node, image):
        assert node != 'arena_daily_weapon_value_whole'
    session.recognition_hook = recognize
    if original == '3/8':
        assert arena_daily.read(flow)['objectives'][1]['current'] == 3
    else:
        with pytest.raises(FlowStopped):
            arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


def test_fallback_cannot_reuse_preceding_frame_fraction(tmp_path):
    session, flow, journal = make(tmp_path)
    whole_only(session)
    def frame_hook(current):
        if current.captures == 2:
            current.scenes['after'].pop('arena_daily_weapon_value_whole')
    session.frame_hook = frame_hook
    with pytest.raises(FlowStopped):
        arena_daily.read(flow)
    assert session.captures == 2 and not session.calls and not journal.data['receipts']


def test_missing_guard_execution_cannot_be_hidden_by_fraction_fallback(tmp_path):
    session, flow, journal = make(tmp_path)
    whole_only(session)
    def recognize(current, node, image):
        assert node != 'arena_daily_weapon_value_whole'
        if node == 'arena_daily_dialog_guard':
            return SimpleNamespace(hit=None, box=None)
    session.recognition_hook = recognize
    with pytest.raises(FlowStopped):
        arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('hit,box', [(None, None), (1, [900, 300, 20, 20]),
                                    (True, None), (True, [-1, 300, 20, 20])])
def test_only_strict_false_detection_may_select_fallback(tmp_path, hit, box):
    session, flow, journal = make(tmp_path)
    whole_only(session)
    def recognize(current, node, image):
        assert node != 'arena_daily_weapon_value_whole'
        if node == 'arena_daily_weapon_value':
            return SimpleNamespace(hit=hit, box=box)
    session.recognition_hook = recognize
    with pytest.raises(FlowStopped):
        arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


@pytest.mark.parametrize('text', ['4/9', '9/8', 'D4/8', None])
def test_whole_field_retains_fraction_and_goal_validation(tmp_path, text):
    session, flow, journal = make(tmp_path)
    whole_only(session, text)
    with pytest.raises(FlowStopped):
        arena_daily.read(flow)
    assert not session.calls and not journal.data['receipts']


def test_whole_fraction_graph_preserves_the_entire_original_contract():
    from test_arena_daily_graphs import graph
    nodes = graph()
    original = nodes['玩法_arena_daily_weapon_value']['recognition']
    assert original == {'type': 'OCR', 'param': {
        'roi': [962, 329, 123, 25], 'expected': [r'^\d{1,6}\s*/\s*\d{1,6}$'], 'threshold': .8}}
    whole = nodes['玩法_arena_daily_weapon_value_whole']['recognition']
    assert whole == dict(type='OCR', param=dict(original['param'], only_rec=True, model='pve_navigation'))
    assert not any(name.endswith('_value_whole') and name != '玩法_arena_daily_weapon_value_whole'
                   for name in nodes)
