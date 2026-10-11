import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_narrow_hud import narrow


def case(duration=1.2,after='combat'):
    s,f,r,_,_=narrow();original=s.capture
    s.frames=[];s.unknown_at=None
    def capture():
        if s.scene=='unknown':
            if s.unknown_at is None:s.unknown_at=s.clock
            elif s.clock-s.unknown_at>=duration:s.scene=after
        s.frames.append((s.clock,s.scene));return original()
    click=s.click
    def gesture(*a):
        value=click(*a)
        if len(s.calls)==1:s.scene='unknown'
        return value
    s.capture=capture;s.click=gesture
    return s,f,r


def test_unknown_cut_in_waits_without_controls_and_resumes_only_new_complete_hud():
    s,f,r=case();BattleFlow(f).run('narrow',seconds=20)
    assert s.calls[:2]==[('combat','jump'),('combat','jump')]
    assert all(scene!='unknown' for scene,_ in s.calls)
    assert len([scene for _,scene in s.frames if scene=='unknown'])>=3
    assert len(r)==1


def test_unknown_wait_expires_without_any_additional_gesture():
    s,f,r=case(duration=100)
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert s.unknown_at+3<=s.clock<s.unknown_at+3.5
    assert len(s.calls)==1 and not r
    assert all(t<s.unknown_at+3 for t,scene in s.frames if scene=='unknown')


@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','relay_selector','card_shop'])
def test_unknown_recovery_rechecks_dangers_even_if_hud_is_visible(danger):
    s,f,r=case(.4,'danger');s.scenes['danger']={'hud','jump',danger}
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert len(s.calls)==1 and not r


@pytest.mark.parametrize('scope',['session','battle','cancel'])
def test_shorter_deadlines_and_stop_still_win(scope):
    s,f,r=case(duration=100)
    if scope=='session':s.deadline=2
    if scope=='cancel':
        pause=f.pause
        def stop():
            pause()
            if s.clock>=2:s.cancel=True
        f.pause=stop
    with pytest.raises((FlowStopped,RuntimeError)):
        BattleFlow(f).run('narrow',seconds=2 if scope=='battle' else 20)
    assert len(s.calls)==1 and not r and 2<=s.clock<2.5


def test_slow_recovered_target_cannot_outlive_unknown_deadline():
    s,f,r=case();original=f.recognize
    def recognize(name,image):
        result=original(name,image)
        if s.unknown_at is not None and image=='combat' and name=='玩法_narrow_jump_ready':
            s.clock=s.unknown_at+3.1
        return result
    f.recognize=recognize
    with pytest.raises(FlowStopped):BattleFlow(f).run('narrow',seconds=20)
    assert len(s.calls)==1 and not r
