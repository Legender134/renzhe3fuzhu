"""An owned leave prompt may animate; incomplete buttons never authorize input."""
from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_3v3_solo_team import solo,GUARD_NODES

def fading(*,stuck=False,extra=None):
    s,f,p,j,ledger=solo();s.scene='match'
    s.scenes['fade']={'3v3_lobby','3v3_leave_team_transition','unknown_dialog'}
    s.transitions[('3v3','back')]='fade'
    previous=s.capture;count=[0]
    def capture():
        if s.scene=='fade':
            count[0]+=1
            if count[0]>2 and not stuck:s.scene='leave'
        return previous()
    s.capture=capture;reco=f.recognize
    def recognize(name,image):
        if image=='fade' and name=='玩法_'+GUARD_NODES['unknown_dialog']:
            return SimpleNamespace(hit=True,box=None,filtered_results=[SimpleNamespace(text=t) for t in ['提示',*([extra] if extra else [])]])
        return reco(name,image)
    f.recognize=recognize
    return s,f,count

def test_owned_prompt_waits_for_buttons_then_confirms_once():
    s,f,count=fading();f.home('3v3')
    assert count[0]>=2 and s.scene=='home'
    assert s.calls==[('match','back'),('3v3','back'),('leave','3v3_leave_team_confirm'),('duel','back')]

def test_stuck_prompt_keeps_original_six_second_bound_without_click():
    s,f,count=fading(stuck=True)
    with pytest.raises(FlowStopped,match='按钮'):f.home('3v3')
    assert s.clock<=7 and s.calls==[('match','back'),('3v3','back')]

def test_unowned_incomplete_prompt_is_not_recovered():
    s,f,count=fading(stuck=True);s.scene='fade';f.three_v_three_return_safe=True
    with pytest.raises(FlowStopped):f.home('3v3')
    assert not s.calls

def test_owned_prompt_does_not_hide_an_additional_purchase_warning():
    s,f,count=fading(extra='购买')
    with pytest.raises(FlowStopped):f.home('3v3')
    assert s.calls==[('match','back'),('3v3','back')]
