"""A visible down control does not prove a safe landing or an obstacle."""
import pytest
from ninja_daily.combat import BattleFlow
from test_boss_control_schedule import BOXES, case, EndOfFrames, targets


@pytest.fixture(autouse=True)
def down_control_geometry(monkeypatch):
    monkeypatch.setitem(BOXES, 'drop', (740, 580, 40, 40))


@pytest.mark.parametrize('down', ['drop', 'slide'])
def test_arena_runner_does_not_alternate_down_without_terrain_evidence(down):
    bridge, flow = case([{'hud', 'jump', down}] * 6, .8)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) == ['jump'] * 6


def test_arena_runner_without_jump_still_uses_ready_weapon_but_never_blind_down():
    bridge, flow = case([{'hud', 'drop', 'slide', 'weapon_left'}] * 6, .8)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('arena', seconds=60)
    assert targets(bridge) and set(targets(bridge)) == {'weapon_left'}
    times = [c[2] for c in bridge.calls]
    assert all(b - a >= 3 for a, b in zip(times, times[1:]))


def test_other_runner_modes_keep_their_existing_down_controls():
    bridge, flow = case([{'hud', 'jump', 'drop'}] * 4, .8)
    with pytest.raises(EndOfFrames):
        BattleFlow(flow).run('weekly_prepare', seconds=60)
    assert targets(bridge) == ['jump', 'drop', 'jump', 'drop']
