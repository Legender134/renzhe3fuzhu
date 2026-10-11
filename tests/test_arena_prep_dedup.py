"""Prep targets retain all original leaves with no repeated title/start OCR."""
from collections import Counter
from itertools import product
from types import SimpleNamespace

import pytest
from test_quiz_return_home import graphs
from test_duel_modes import make
from ninja_daily.visual_flow import FlowStopped, StalePreAction

PREP = ('arena_prep_title', 'arena_start_text')
RICE = ('rice_body', 'rice_tip', 'rice_nori', 'start_green')
TOP = ('extra_row_top_0', 'blessing_free', *(
    n for i in (1, 2, 3) for n in (f'extra_row_top_{i}', f'extra_empty_top_{i}')))
BOTTOM = tuple(n for i in (1, 2, 3, 4)
               for n in (f'extra_row_bottom_{i}', f'extra_empty_bottom_{i}'))


def branches(graph, name):
    reco = graph['玩法_' + name]['recognition']
    if reco['type'] == 'And':
        children = [branches(graph, n.removeprefix('玩法_')) for n in reco['param']['all_of']]
        return [sum(parts, []) for parts in product(*children)]
    if reco['type'] == 'Or':
        return [b for n in reco['param']['any_of'] for b in branches(graph, n.removeprefix('玩法_'))]
    return [[name]]


@pytest.mark.parametrize('target,expected', [
    ('arena_scroll', [(*PREP, *TOP, 'arena_scroll_box'), (*PREP, *BOTTOM, 'arena_scroll_box')]),
    ('arena_start', [(*PREP, *RICE, *BOTTOM)]),
])
def test_complete_target_has_exact_original_leaf_sets_once(monkeypatch, target, expected):
    graph, _ = graphs(monkeypatch)
    actual = branches(graph, target)
    assert {frozenset(row) for row in actual} == {frozenset(row) for row in expected}
    assert all(max(Counter(row).values()) == 1 for row in actual)
    for row in actual:
        for name in row:
            reco = graph['玩法_' + name]['recognition']
            if reco['type'] == 'OCR': assert reco['param']['threshold'] == .8
    if target == 'arena_start':
        param = graph['玩法_arena_start']['recognition']['param']
        assert param['all_of'][param['box_index']] == '玩法_arena_start_text'


def test_prep_calls_use_complete_targets_without_repeating_their_authorizers():
    s, flow, _, journal, ledger = make()
    s.scene = 'arena'
    s.scenes['plan'] = {'plan_dialog', 'plan_cancel'}
    s.transitions[('arena', 'arena_classic')] = 'plan'
    s.transitions[('plan', 'plan_cancel')] = 'prep'
    s.scenes['prep'].discard('extras_bottom'); s.scenes['prep'].add('arena_scroll')
    s.scenes['bottom'] = {'arena_prep', 'arena_start', 'ordinary_rice', 'extras_bottom',
                          'extras_clear', 'arena_scroll_up'}
    s.transitions[('bottom', 'arena_start')] = 'run'
    def swipe(x, y, x2, y2, ms):
        s.scene = 'bottom' if y2 < y else 'prep'
        return True
    s.swipe = swipe
    observed, actions = [], []
    observe, action = flow.observe, flow._arena_action
    def read(*names): observed.append(names); return observe(*names)
    def act(target, authorizers=(), **kwargs):
        actions.append((target, authorizers)); return action(target, authorizers, **kwargs)
    flow.observe, flow._arena_action = read, act
    flow.arena_prepare()
    assert ('arena_prep', 'ordinary_rice') not in observed
    assert all(not authorizers for target, authorizers in actions
               if target in ('plan_cancel', 'arena_scroll', 'arena_scroll_up', 'arena_start'))
    assert [t for t, _ in actions].count('arena_scroll') == 2
    assert [t for t, _ in actions].count('arena_scroll_up') == 1
    assert flow.starts == 1 and len(ledger.snapshot()['actions']) == 1 and not journal.receipts


@pytest.mark.parametrize('target', ['plan_cancel', 'extra_clear', 'arena_scroll', 'arena_scroll_up', 'arena_start'])
@pytest.mark.parametrize('hazard', ['pve_navigation_friend_overlay', 'arena_menu_dialog_guard'])
def test_each_prep_action_rechecks_every_guard_before_reservation(target, hazard):
    s, flow, _, _, ledger = make(); s.scene = 'prep'
    original = flow.recognize
    def reco(name, image):
        if name == '玩法_' + hazard: return SimpleNamespace(hit=True, box=None)
        return original(name, image)
    flow.recognize = reco
    with pytest.raises(FlowStopped):
        flow._arena_menu_call(lambda: flow._arena_action(target, reserve=lambda: ledger.reserve('arena', 'rice', 1)))
    assert not s.calls and not ledger.snapshot()['actions']


def test_slow_complete_start_stops_after_bounded_recapture_without_reservation():
    s, flow, _, _, ledger = make(); s.scene = 'prep'; original = flow.recognize; captures = []
    capture = s.capture
    s.capture = lambda: (captures.append(s.scene), capture())[1]
    def reco(name, image):
        detail = original(name, image)
        if name == '玩法_arena_start': s.clock += 1.701
        return detail
    flow.recognize = reco
    with pytest.raises(StalePreAction):
        flow._arena_menu_call(lambda: flow._arena_action('arena_start', reserve=lambda: ledger.reserve('arena', 'rice', 1)))
    assert len(captures) == 3 and s.clock <= 6 and not s.calls and not ledger.snapshot()['actions']
