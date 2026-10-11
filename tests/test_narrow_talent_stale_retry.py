"""Only a refused pre-dispatch free draft can be recaptured."""
import pytest
from test_narrow_talent_arrival import setup
from ninja_daily.visual_flow import FlowStopped, StalePreAction


def age_next_actions(s,f,count):
    original=f.recognize;seen={'frames':set()}
    def recognize(name,image):
        value=original(name,image)
        if name=='玩法_talent_name' and image=='talents' and f.frame_epoch not in seen['frames']:
            seen['frames'].add(f.frame_epoch)
            # Loop inspection is frame 3; action frames begin at epoch 4.
            if f.frame_epoch>=4 and len([e for e in seen['frames'] if e>=4])<=count:s.clock+=1.71
        return value
    f.recognize=recognize
    return seen


@pytest.mark.parametrize('stale',[1,2])
def test_zero_dispatch_stale_frames_then_exactly_one_choice(stale):
    s,f,p,j,l,c=setup(0);age_next_actions(s,f,stale)
    f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents'),('talents','talent_select'),('narrow','narrow_start')]
    assert len([e for e in f.evidence if e.get('kind')=='free_initial_talent'])==1
    assert not j.receipts and not l.snapshot()['actions']


def test_three_stale_action_frames_stop_without_choice_or_start():
    s,f,p,j,l,c=setup(0);seen=age_next_actions(s,f,3)
    with pytest.raises(StalePreAction):f.narrow_prepare(p)
    assert len([e for e in seen['frames'] if e>=4])==3
    assert s.calls==[('narrow','narrow_talents')] and f.starts==0


@pytest.mark.parametrize('error',[RuntimeError('动作结果不确定'),FlowStopped('身份变化')])
def test_other_failures_are_never_retried(error):
    s,f,p,j,l,c=setup(0);original=f.act;attempts=[]
    def act(target,*args,**kwargs):
        if target=='talent_select':attempts.append(target);raise error
        return original(target,*args,**kwargs)
    f.act=act
    with pytest.raises(type(error)):f.narrow_prepare(p)
    assert attempts==['talent_select'] and s.calls==[('narrow','narrow_talents')]


def test_new_frame_changed_identity_after_stale_cannot_be_selected():
    s,f,p,j,l,c=setup(0);age_next_actions(s,f,1);original=f.recognize
    def recognize(name,image):
        value=original(name,image)
        if name=='玩法_talent_name' and image=='talents' and f.frame_epoch>=5:
            value.filtered_results[0].text='changed'
        return value
    f.recognize=recognize
    with pytest.raises(FlowStopped,match='身份'):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')]


def test_original_deadline_still_blocks_recapture_after_stale():
    s,f,p,j,l,c=setup(0);age_next_actions(s,f,1);s.deadline=2
    with pytest.raises(RuntimeError,match='预算'):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')] and s.deadline==2


@pytest.mark.parametrize('node',['pve_navigation_pause_dialog','talent_free'])
def test_new_frame_rechecks_danger_and_free_proof(node):
    s,f,p,j,l,c=setup(0);age_next_actions(s,f,1);original=f.recognize
    def recognize(name,image):
        value=original(name,image)
        if image=='talents' and f.frame_epoch>=5 and name=='玩法_'+node:
            value.hit=node!='talent_free';value.box=(10,10,20,20) if value.hit else None
        return value
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')] and not l.snapshot()['actions']


def test_uncertain_dispatch_blocks_retry_and_success_evidence():
    s,f,p,j,l,c=setup(0);original=s.click;attempts=[]
    def click(x,y):
        if s.scene=='talents':attempts.append((x,y));return False
        return original(x,y)
    s.click=click
    with pytest.raises(RuntimeError,match='不确定'):f.narrow_prepare(p)
    assert len(attempts)==1 and s.failure
    assert not [e for e in f.evidence if e.get('kind')=='free_initial_talent']


def test_cancellation_after_stale_is_final():
    s,f,p,j,l,c=setup(0);age_next_actions(s,f,1);original=f.act
    def act(target,*args,**kwargs):
        try:return original(target,*args,**kwargs)
        except StalePreAction:s.cancel=True;raise
    f.act=act
    with pytest.raises(RuntimeError,match='已停止'):f.narrow_prepare(p)
    assert s.calls==[('narrow','narrow_talents')]
