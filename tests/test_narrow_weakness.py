"""A score-covering status bubble authorizes waiting, never a gesture."""
import pytest
from test_narrow_hud import narrow
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped


def case():
    s,f,receipts,seen,original=narrow()
    s.scene='bubble';s.scenes['bubble']={'narrow_weakness_notice'}
    return s,f,receipts


def test_status_waits_for_a_new_complete_hud_before_controls_and_result():
    s,f,r=case();pause=f.pause
    def advance():
        pause()
        if s.scene=='bubble':s.scene='combat'
    f.pause=advance
    BattleFlow(f).run('narrow',seconds=60)
    assert s.calls[0]==('combat','jump') and len(r)==1
    assert all(scene!='bubble' for scene,_ in s.calls)


def test_status_takes_precedence_over_simultaneously_visible_hud():
    s,f,r=case();s.scenes['bubble'].update({'narrow_hud','narrow_jump'})
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=2)
    assert not s.calls and not r


@pytest.mark.parametrize('seconds',[2,60])
def test_persistent_status_has_a_bounded_zero_action_wait(seconds):
    s,f,r=case()
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=seconds)
    assert not s.calls and not r
    assert s.clock<min(seconds,45)+1


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','relay_selector','card_shop'])
def test_status_never_overrides_danger(danger):
    s,f,r=case();s.scenes['bubble'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert not s.calls and not r


@pytest.mark.parametrize('task',['arena','3v3','weekly_prepare','bounty'])
def test_status_is_narrow_only(task):
    s,f,r=case();f.capture()
    assert BattleFlow(f).priority(task)=='unknown'
    assert not s.calls and not r
