"""An acknowledged final return may settle; only full HOME completes it."""
import pytest
from test_quiz_weekly import make_weekly
from ninja_daily.visual_flow import FlowStopped


def delayed_home():
    s,f,j=make_weekly(first_open=True,second_open=True)
    s.scenes['transition']=set()
    s.transitions[('duel','back')]='transition'
    clicked=s.click;arrival=[]
    def click(*args):
        ok=clicked(*args)
        if s.scene=='transition':arrival.append(s.clock+1.0)
        return ok
    s.click=click;capture=s.capture
    def later():
        if arrival and s.clock>=arrival[0]:s.scene='home'
        return capture()
    s.capture=later
    return s,f,j,arrival


def test_one_final_back_settles_to_full_home_without_claiming_again():
    s,f,j,arrival=delayed_home()
    assert f.run()['state']=='completed' and s.scene=='home'
    assert s.calls==[('quiz','quiz_weekly_back'),('arena','back'),('duel','back')]
    assert not f.attempted and not j.receipts
    assert s.clock>=arrival[0]


@pytest.mark.parametrize('defect',['cancel','deadline'])
def test_cancel_or_session_deadline_during_settle_is_terminal(defect):
    s,f,j,arrival=delayed_home();pause=s.pause
    def stop():
        pause()
        if arrival and s.clock>=arrival[0]-.6:
            if defect=='cancel':s.cancel=True
            else:s.failure='deadline'
    f.pause=stop
    with pytest.raises(RuntimeError):f.run()
    assert s.calls[-1]==('duel','back') and len(s.calls)==3
    assert not j.receipts


def test_unknown_frame_after_settle_still_stops_without_retry():
    s,f,j=make_weekly(first_open=True,second_open=True)
    s.scenes['unknown']=set();s.transitions[('duel','back')]='unknown'
    with pytest.raises(FlowStopped,match='未知页面'):f.run()
    assert s.calls[-1]==('duel','back') and len(s.calls)==3


@pytest.mark.parametrize('node',['unknown_dialog','friend_overlay','pause_dialog','pve_revive','relay_selector'])
def test_full_home_with_unsafe_overlay_is_not_completion(node):
    s,f,j=make_weekly(first_open=True,second_open=True)
    s.scenes['home'].add(node)
    with pytest.raises(FlowStopped,match='弹窗'):f.run()
    assert len(s.calls)==3 and not j.receipts


def test_settle_does_not_restart_eight_second_budget():
    s,f,j=make_weekly(first_open=True,second_open=True)
    s.scene='duel';s.scenes['duel'].remove('back')
    with pytest.raises(FlowStopped,match='等待超时'):f.wait_return_home()
    assert s.clock<8.5 and not s.calls


def test_pause_exceeding_budget_never_captures_or_authorizes_home():
    s,f,j=make_weekly(first_open=True,second_open=True)
    captures=[];s.capture=lambda:captures.append(True) or 'home'
    f.pause=lambda:setattr(s,'clock',s.clock+8)
    with pytest.raises(FlowStopped,match='等待超时'):f.wait_return_home()
    assert not captures and not s.calls


def test_slow_final_home_capture_cannot_complete_past_budget():
    s,f,j=make_weekly(first_open=True,second_open=True)
    capture=s.capture
    def slow():
        s.clock+=8
        return capture()
    s.scene='home';s.capture=slow
    with pytest.raises(FlowStopped,match='等待超时'):f.wait_return_home()
    assert not s.calls


def test_final_safety_check_cannot_run_past_budget_or_ignore_cancellation():
    s,f,j=make_weekly(first_open=True,second_open=True);s.scene='home'
    f.safe=lambda:setattr(s,'clock',s.clock+7.3)
    with pytest.raises(FlowStopped,match='等待超时'):f.wait_return_home()
    assert not s.calls
    s.clock=0;f.safe=lambda:setattr(s,'cancel',True)
    with pytest.raises(RuntimeError):f.wait_return_home()
    assert not s.calls
