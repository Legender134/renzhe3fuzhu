"""A proved arena weapon stays independent from temporarily gray movement."""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'tests'), str(ROOT / 'scripts')]
from gameplay_graphs import gameplay_graphs
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped, StalePreAction

SOURCE = ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'


def gray_case(*, start='combat', gray='gray_left', weapon_actions=1):
    session, flow, receipts = make(start)
    session.scenes['combat'].add('arena_surface')
    session.scenes['gray_left'] = {
        'arena_surface', 'arena_weapon_left_surface_ready', 'arena_jump_ready'}
    session.scenes['gray_right_cooldown'] = {'arena_surface'}
    calls = []
    reads = []
    original = flow.recognize

    def recognize(name, image):
        key = name.removeprefix('玩法_')
        reads.append((image, key))
        if key in ('arena_weapon_left_surface_ready', 'arena_weapon_right_surface_ready'):
            hit = key in session.scenes[image]
            box = [345, 592, 45, 45] if key.endswith('left_surface_ready') else [878, 592, 45, 45]
            return SimpleNamespace(hit=hit, box=box if hit else None)
        return original(name, image)

    flow.recognize = recognize

    def click(x, y):
        session.ready(True)
        if session.scene == 'combat' and (x, y) == (1125, 625):
            calls.append(('combat', 'jump', session.clock))
            session.scene = gray
        elif session.scene == 'gray_left' and (x, y) == (367, 614):
            calls.append(('gray_left', 'weapon_left', session.clock))
            if sum(target == 'weapon_left' for _, target, _ in calls) >= weapon_actions:
                session.scene = 'final'
        else:
            raise AssertionError(('unauthorized action', session.scene, x, y))
        return True

    session.click = click
    session.calls = calls
    return session, flow, receipts, reads


def test_complete_white_hud_then_gray_surface_can_dispatch_one_independent_left_weapon():
    session, flow, receipts, reads = gray_case()
    BattleFlow(flow).run('arena', seconds=70)
    assert [(scene, target) for scene, target, _ in session.calls] == [
        ('combat', 'jump'), ('gray_left', 'weapon_left')]
    assert not any(scene == 'gray_left' and name in ('arena_jump_ready', 'jump')
                   for scene, name in reads)
    assert len(receipts) == 1 and receipts[0]['label'] == 'settlement'
    attempts = next(row['attempts'] for row in flow.evidence if row.get('kind') == 'basic_attempts')
    assert attempts == {'jump': 1, 'weapon_left': 1}


def test_repeated_gray_left_readiness_keeps_the_original_three_second_cadence():
    session, flow, receipts, _ = gray_case()
    calls = session.calls

    def click(x, y):
        session.ready(True)
        if session.scene == 'combat' and (x, y) == (1125, 625):
            calls.append(('combat', 'jump', session.clock))
            session.scene = 'gray_left'
        elif session.scene == 'gray_left' and (x, y) == (367, 614):
            calls.append(('gray_left', 'weapon_left', session.clock))
            if sum(target == 'weapon_left' for _, target, _ in calls) == 2:
                session.scene = 'final'
        else:
            raise AssertionError(('unauthorized action', session.scene, x, y))
        return True

    session.click = click
    BattleFlow(flow).run('arena', seconds=70)
    times = [when for _, target, when in calls if target == 'weapon_left']
    assert len(times) == 2 and times[1] - times[0] >= 3
    assert len(receipts) == 1


def test_initial_gray_ready_weapon_never_establishes_this_runs_battle_authority():
    session, flow, receipts, _ = gray_case(start='gray_left')
    with pytest.raises(FlowStopped, match='过场或对手结束等待超时'):
        BattleFlow(flow).run('arena', seconds=70)
    assert not session.calls and not receipts and 45 <= session.clock < 45.5


def test_gray_right_cooldown_stays_readonly_and_reaches_natural_result():
    session, flow, receipts, reads = gray_case(gray='gray_right_cooldown')
    pause = flow.pause

    def advance():
        pause()
        if session.scene == 'gray_right_cooldown' and session.clock >= .8:
            session.scene = 'final'

    flow.pause = advance
    BattleFlow(flow).run('arena', seconds=70)
    assert [(scene, target) for scene, target, _ in session.calls] == [('combat', 'jump')]
    assert len(receipts) == 1


def test_gray_weapon_keeps_the_existing_three_second_per_slot_cadence():
    session, flow, receipts, _ = gray_case(weapon_actions=2)
    BattleFlow(flow).run('arena', seconds=70)
    times = [at for scene, target, at in session.calls if target == 'weapon_left']
    assert len(times) == 2 and times[1] - times[0] >= 3
    assert len(receipts) == 1


@pytest.mark.parametrize('danger', [
    'pause_dialog', 'unknown_dialog', 'friend_overlay', 'death', 'revive',
    'card_shop', 'relay_selector', 'loading', 'cut_in'])
def test_every_existing_priority_still_wins_before_gray_weapon(danger):
    session, flow, receipts, _ = gray_case()
    session.scenes['gray_left'].add(danger)
    with pytest.raises(FlowStopped):
        BattleFlow(flow).run('arena', seconds=70)
    assert [(scene, target) for scene, target, _ in session.calls] == [('combat', 'jump')]
    assert not receipts


@pytest.mark.parametrize('value', [None, SimpleNamespace(hit=None), SimpleNamespace(hit=1)])
def test_malformed_gray_priority_guard_never_becomes_safe(value):
    session, flow, receipts, _ = gray_case()
    original = flow.recognize

    def malformed(name, image):
        if name == '玩法_pve_navigation_pause_dialog' and image == 'gray_left':
            return value
        return original(name, image)

    flow.recognize = malformed
    with pytest.raises(FlowStopped, match='未能执行'):
        BattleFlow(flow).run('arena', seconds=70)
    assert [(scene, target) for scene, target, _ in session.calls] == [('combat', 'jump')]
    assert not receipts


def primitive_case():
    state = SimpleNamespace(clock=0., deadline=20., cancel=False, calls=[])
    visible = {'arena_surface', 'weapon_left'}

    def ready(gesture=False):
        if state.cancel:
            raise RuntimeError('cancelled')
        if state.clock >= state.deadline:
            raise RuntimeError('deadline')

    def recognize(name, image):
        key = name.removeprefix('玩法_')
        hit = key in visible
        return SimpleNamespace(hit=hit, box=[345, 592, 45, 45] if hit else None)

    session = SimpleNamespace(ready=ready, capture=lambda: 'gray',
        click=lambda *point: state.calls.append(point) or True,
        block_gestures=lambda reason: None)
    flow = GuardedVisualFlow(session, recognize, pause=lambda: None, now=lambda: state.clock)
    flow.capture()
    flow.battle_active = True
    return state, visible, flow


@pytest.mark.parametrize('defect', [
    'wrong_target', 'not_established', 'inactive', 'consumed', 'old_epoch',
    'missing_surface', 'missing_slot', 'stale', 'cancel', 'deadline'])
def test_gray_weapon_primitive_rejects_every_missing_authority(defect):
    state, visible, flow = primitive_case()
    target = 'weapon_left'
    epoch = flow.frame_epoch
    classify = lambda: 'arena_controls_wait'
    established = True
    deadline = 10
    if defect == 'wrong_target': target = 'jump'
    elif defect == 'not_established': established = False
    elif defect == 'inactive': flow.battle_active = False
    elif defect == 'consumed': flow.frame_consumed = True
    elif defect == 'old_epoch': epoch -= 1
    elif defect == 'missing_surface': visible.remove('arena_surface')
    elif defect == 'missing_slot': visible.remove('weapon_left')
    elif defect == 'stale': state.clock = 1.71
    elif defect == 'cancel': state.cancel = True
    elif defect == 'deadline': deadline = state.clock
    expected = StalePreAction if defect == 'stale' else (RuntimeError if defect == 'cancel' else FlowStopped)
    with pytest.raises(expected):
        flow._act_arena_weapon_frame(target, epoch, classify,
            hud_established=established, deadline=deadline)
    assert not state.calls


def test_changed_final_priority_reuses_frame_without_dispatch():
    state, _, flow = primitive_case()
    assert flow._act_arena_weapon_frame('weapon_left', flow.frame_epoch,
        lambda: 'blocked', hud_established=True, deadline=10) is False
    assert not state.calls and not flow.frame_consumed


def test_selected_slot_reuses_its_strict_proof_from_the_same_unconsumed_epoch():
    state, _, flow = primitive_case()
    reads = 0
    original = flow.recognize

    def counted(name, image):
        nonlocal reads
        if name == '玩法_weapon_left':
            reads += 1
        return original(name, image)

    flow.recognize = counted
    assert flow.hit('weapon_left')
    assert flow._act_arena_weapon_frame('weapon_left', flow.frame_epoch,
        lambda: 'arena_controls_wait', hud_established=True, deadline=10)
    assert reads == 1 and len(state.calls) == 1 and flow.frame_consumed


def test_expired_gray_replan_window_after_an_ack_suspends_without_another_gesture():
    session, flow, _, _ = gray_case()
    session.scenes['gray_none'] = {'arena_surface'}
    original_capture = session.capture
    captures = 0

    def capture():
        nonlocal captures
        captures += 1
        if 3 <= captures <= 18:
            session.scene = 'gray_none'
        elif captures > 18:
            session.scene = 'gray_left'
        image = original_capture()
        if captures == 2:
            session.clock += 1.71
        return image

    session.capture = capture
    battle = BattleFlow(flow)
    suspended = []

    def readonly(task, end, classify, attempts, stale_attempts, error, battle_seen=False):
        suspended.append((task, dict(attempts), stale_attempts, str(error), battle_seen))

    battle._readonly_settlement = readonly
    battle.run('arena', seconds=70)
    assert [(scene, target) for scene, target, _ in session.calls] == [('combat', 'jump')]
    assert suspended == [('arena', {'jump': 1}, 1, '玩法截图已过期', True)]


def test_gray_weapon_primitive_consumes_one_epoch_before_single_dispatch():
    state, _, flow = primitive_case()
    epoch = flow.frame_epoch
    assert flow._act_arena_weapon_frame('weapon_left', epoch,
        lambda: 'arena_controls_wait', hud_established=True, deadline=10)
    with pytest.raises(FlowStopped):
        flow._act_arena_weapon_frame('weapon_left', epoch,
            lambda: 'arena_controls_wait', hud_established=True, deadline=10)
    assert len(state.calls) == 1


def test_graph_keeps_each_surface_weapon_closure_in_its_own_slot():
    graph = gameplay_graphs(SOURCE)['扩展玩法']
    for side in ('left', 'right'):
        node = graph['玩法_arena_weapon_' + side + '_surface_ready']
        assert node['recognition'] == {'type': 'And', 'param': {
            'all_of': ['玩法_arena_surface', '玩法_arena_weapon_' + side + '_ready'],
            'box_index': 1}}
        assert node['action'] == {'type': 'DoNothing'} and node['next'] == node['on_error'] == []
