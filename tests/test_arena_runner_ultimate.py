"""Ready runner ninjutsu shares the bounded arena action scheduler."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_boss_control_schedule import case, EndOfFrames, targets

RUNNER={'hud','jump','weapon_left','weapon_right','ultimate'}


def test_ready_runner_skill_preserves_movement_and_twelve_second_cooldown():
    bridge, flow=case([RUNNER]*40,.8)
    with pytest.raises(EndOfFrames):BattleFlow(flow).run('arena',seconds=60)
    assert targets(bridge)[:3]==['ultimate','weapon_left','jump']
    times=[call[2] for call in bridge.calls if call[1]=='ultimate']
    assert len(times)>=2 and all(b-a>=12 for a,b in zip(times,times[1:]))
    streak=0
    for target in targets(bridge):
        streak=0 if target=='jump' else streak+1
        assert streak<=2
    assert len({call[0] for call in bridge.calls})==len(bridge.calls)
    assert not any(row.get('activated') for row in flow.evidence)


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','revive'])
def test_runner_skill_never_preempts_a_danger(danger):
    bridge,flow=case([RUNNER|{danger}])
    with pytest.raises(FlowStopped):BattleFlow(flow).run('arena',seconds=60)
    assert not bridge.calls


def test_missing_skill_readiness_and_stale_frame_do_not_dispatch_ultimate():
    bridge,flow=case([RUNNER,RUNNER-{'ultimate'}],[1.71,.8])
    with pytest.raises(EndOfFrames):BattleFlow(flow).run('arena',seconds=60)
    assert targets(bridge)==['weapon_left'] and bridge.calls[0][0]==2
