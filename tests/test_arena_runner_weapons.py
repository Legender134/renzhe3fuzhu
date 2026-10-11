"""Arena weapon dailies require ready weapon use outside the boss phase too."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_boss_control_schedule import case, EndOfFrames, targets

RUNNER = {'hud', 'jump', 'slide', 'weapon_left', 'weapon_right'}


def test_arena_runner_uses_ready_weapons_and_keeps_moving_during_cooldown():
    bridge, flow = case([RUNNER] * 12, .8)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge)[:3] == ['weapon_left', 'weapon_right', 'jump']
    assert 'jump' in targets(bridge) and 'slide' not in targets(bridge)
    assert 'ultimate' not in targets(bridge)
    for weapon in ('weapon_left', 'weapon_right'):
        times = [call[2] for call in bridge.calls if call[1] == weapon]
        assert len(times) >= 2
        assert all(after - before >= 3 for before, after in zip(times, times[1:]))
    assert len({call[0] for call in bridge.calls}) == len(bridge.calls)


@pytest.mark.parametrize('task', ['3v3', 'weekly_prepare'])
def test_3v3_uses_jump_while_weekly_keeps_its_existing_runner_schedule(task):
    bridge, flow = case([RUNNER] * 4)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run(task, seconds=60)
    assert targets(bridge) == (['jump'] * 4 if task=='3v3' else ['jump', 'slide', 'jump', 'slide'])


def test_missing_weapon_readiness_only_uses_movement():
    bridge, flow = case([RUNNER - {'weapon_left', 'weapon_right'}] * 4)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) == ['jump'] * 4


def test_new_danger_stops_before_a_pending_runner_weapon():
    bridge, flow = case([RUNNER | {'pause_dialog'}])
    with pytest.raises(FlowStopped):
        BattleFlow(flow).run('arena', seconds=60)
    assert not bridge.calls


def test_stale_ready_runner_weapon_never_dispatches_on_expired_frame():
    bridge, flow = case([RUNNER] * 2, [1.71, .8])
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) == ['weapon_left']
    assert bridge.calls[0][0] == 2


@pytest.mark.parametrize('delay', [.8, 1.2, 1.6])
def test_slow_fresh_frames_do_not_starve_ready_movement(delay):
    bridge, flow = case([RUNNER] * 12, delay)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    streak = 0
    for name in targets(bridge):
        streak = streak + 1 if name.startswith('weapon_') else 0
        assert streak <= 2
    assert sum(name in ('jump', 'slide') for name in targets(bridge)) >= 3
