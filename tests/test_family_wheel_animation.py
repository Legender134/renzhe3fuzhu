"""Family camera animation allows observation, never an unproved wheel click."""
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_family_blessing import make

def test_missing_wheel_waits_for_two_complete_frames_and_one_new_action_frame():
    s,f,_=make(start='family');old=f.recognize
    f.recognize=lambda n,i: type(old(n,i))(hit=False) if n=='玩法_family_blessing_wheel' and s.captures<3 else old(n,i)
    f.enter_wheel()
    assert s.calls==[('family','family_blessing_wheel')]
    assert s.captures>=5 and not f.attempted

@pytest.mark.parametrize('defect',['missing_wheel','wrong_page','guard','cancelled'])
def test_family_animation_never_dispatches_when_page_or_wheel_remains_unproved(defect):
    s,f,_=make(start='family');old=f.recognize
    if defect=='missing_wheel':s.proofs['family'].remove('family_blessing_wheel')
    elif defect=='wrong_page':s.proofs['family'].remove('family_home')
    elif defect=='guard':
        f.recognize=lambda n,i:type(old(n,i))(hit=True) if n=='玩法_pve_navigation_guard' else old(n,i)
    else:s.cancel=True
    with pytest.raises((FlowStopped,RuntimeError)):f.enter_wheel()
    assert not s.calls and not f.attempted and s.captures<=24

def test_wheel_after_timeout_does_not_extend_observation_or_dispatch():
    s,f,_=make(start='family');old=f.recognize
    def recognize(n,i):
        if n=='玩法_family_blessing_wheel':
            s.clock=6.1
        return old(n,i)
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.enter_wheel()
    assert not s.calls and not f.attempted

def test_complete_checks_with_live_like_latency_can_settle_before_six_seconds():
    s,f,_=make(start='family');old=f.recognize
    def recognize(n,i):
        if n in ('玩法_pve_navigation_guard','玩法_family_blessing_player_overlay','玩法_family_home'):
            s.clock+=.3
        return old(n,i)
    f.recognize=recognize
    f.enter_wheel()
    assert s.calls==[('family','family_blessing_wheel')] and not f.attempted and s.clock<6

def test_new_action_frame_consuming_observation_deadline_never_dispatches():
    s,f,_=make(start='family');old=f.recognize
    def recognize(n,i):
        if n=='玩法_family_blessing_wheel' and s.captures>=3:s.clock=6.1
        return old(n,i)
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.enter_wheel()
    assert not s.calls and not f.attempted
