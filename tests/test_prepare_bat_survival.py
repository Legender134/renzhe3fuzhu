"""The observed bat map's platform control must not authorize blind drops."""
import pytest

from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_prepare_runner_weapons import setup


def test_bat_map_repeats_proved_jumps_without_drop_or_slide():
    s,f,j=setup()
    s.scenes['run0'].difference_update(('weapon_left','weapon_right'))
    s.scenes['run0'].update(('drop','slide'))
    for target in ('jump','drop','slide'):
        s.transitions[('run0',target)]='run0'
    with pytest.raises(FlowStopped):
        BattleFlow(f).run('weekly_prepare',seconds=4,map_name='消灭蝙蝠')
    assert len(s.calls)>2 and all(target=='jump' for _,target in s.calls)
    assert not j.receipts


def test_missing_jump_cannot_fall_back_to_a_bat_platform_drop():
    s,f,j=setup()
    s.scenes['run0'].difference_update(('weapon_left','weapon_right','jump'))
    s.scenes['run0'].update(('drop','slide'))
    with pytest.raises(FlowStopped):
        BattleFlow(f).run('weekly_prepare',seconds=3,map_name='消灭蝙蝠')
    assert not s.calls and not j.receipts


@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','pve_revive'])
def test_bat_survival_controls_still_stop_for_dangers(hazard):
    s,f,j=setup()
    s.scenes['run0'].add(hazard)
    with pytest.raises(FlowStopped):
        BattleFlow(f).run('weekly_prepare',seconds=4,map_name='消灭蝙蝠')
    assert not s.calls and not j.receipts
