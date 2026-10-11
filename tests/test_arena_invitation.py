"""Menu invitation recovery must never reuse a pre-overlay action frame."""
from types import SimpleNamespace

import pytest
from ninja_daily.visual_flow import FlowStopped
from test_arena_menu_cycle import menu


TAB=(1160,150,40,25)


def setup(*,sticky=False,proof=True):
    s,f,j,ledger,trace=menu('prep');original=f.recognize;capture=s.capture;click=s.click
    state={'invite':True,'proof':proof,'frames':0,'folds':0,'epoch':0,'tab':TAB}
    actions=[]
    def shot():
        state['frames']+=1;state['epoch']+=1
        return capture()
    def reco(name,image):
        if name=='玩法_pve_navigation_friend_overlay':
            return SimpleNamespace(hit=state['invite'],box=None)
        if name=='玩法_arena_invite_collapse':
            return SimpleNamespace(hit=state['proof'],box=state['tab'] if state['proof'] else None)
        return original(name,image)
    def dispatch(x,y):
        actions.append((state['epoch'],x,y))
        tx,ty,tw,th=state['tab']
        if (x,y)==(tx+tw//2,ty+th//2):
            state['folds']+=1
            if not sticky:state['invite']=False
            return True
        return click(x,y)
    s.capture=shot;s.click=dispatch;f.recognize=reco
    return s,f,j,ledger,state,actions


def start(f,ledger):
    return f._arena_menu_call(lambda:f._arena_action('arena_start',('arena_prep',),
        reserve=lambda:ledger.reserve('arena','rice',1)))


def test_invite_before_start_folds_then_reproves_and_reserves_once():
    s,f,j,l,state,actions=setup();capture=f.capture;recognize=f.recognize
    assert start(f,l)
    assert state['folds']==1 and len(actions)==2
    assert actions[1][0]>actions[0][0]  # New frame after the fold ACK.
    assert s.calls==[('prep','arena_start')] and len(l.snapshot()['actions'])==1
    assert not f.starts and not f.completed and not j.receipts
    assert f.capture==capture and f.recognize==recognize and s.deadline==100


def test_incomplete_invitation_does_not_click_anything():
    s,f,j,l,state,actions=setup(proof=False)
    with pytest.raises(FlowStopped):start(f,l)
    assert not actions and not l.snapshot()['actions']


@pytest.mark.parametrize('guard',['arena_menu_dialog_guard'])
@pytest.mark.parametrize('value',[True,None])
def test_other_dialog_on_invitation_frame_blocks_fold(guard,value):
    s,f,j,l,state,actions=setup();original=f.recognize
    def reco(name,image):
        if name=='玩法_'+guard:return SimpleNamespace(hit=value,box=None)
        return original(name,image)
    f.recognize=reco
    with pytest.raises(FlowStopped):start(f,l)
    assert not actions and not l.snapshot()['actions']


def test_persistent_invite_waits_without_duplicate_fold_or_reservation():
    s,f,j,l,state,actions=setup(sticky=True)
    with pytest.raises(FlowStopped):start(f,l)
    assert state['folds']==1 and len(actions)==1 and s.clock<=6.5
    assert not l.snapshot()['actions'] and s.deadline==100


def test_reappearing_invites_have_shared_cap_across_menu_calls():
    s,f,j,l,state,actions=setup()
    for _ in range(2):
        state['invite']=True;f._arena_menu_call(lambda:f.capture())
    state['invite']=True
    with pytest.raises(FlowStopped):f._arena_menu_call(lambda:f.capture())
    assert state['folds']==2 and len(actions)==2 and not l.snapshot()['actions']


@pytest.mark.parametrize('failure',['stale','cancel','failed_ack','late'])
def test_fold_failures_never_replay_start(failure):
    s,f,j,l,state,actions=setup();original=f.recognize
    def reco(name,image):
        detail=original(name,image)
        if name=='玩法_arena_invite_collapse':
            if failure=='stale':s.clock+=1.8
            elif failure=='cancel':s.cancel=True
            elif failure=='late':s.clock=101
        return detail
    f.recognize=reco
    if failure=='failed_ack':s.click=lambda *args:False
    with pytest.raises((FlowStopped,RuntimeError)):start(f,l)
    assert not s.calls and not l.snapshot()['actions'] and s.deadline==100


def test_menu_recovery_does_not_change_unscoped_capture():
    s,f,j,l,state,actions=setup()
    f.capture()
    assert not actions and not state['folds']


def test_invitation_cannot_extend_local_wait_deadline():
    s,f,j,l,state,actions=setup();original=f.recognize
    def reco(name,image):
        detail=original(name,image)
        if name=='玩法_arena_invite_collapse':s.clock+=.6
        return detail
    f.recognize=reco
    with pytest.raises(FlowStopped):
        f._arena_menu_call(lambda:f._arena_wait('arena_prep',.5))
    assert not actions and not l.snapshot()['actions'] and s.deadline==100


def test_invitation_after_start_ack_is_not_collapsed():
    s,f,j,l,state,actions=setup();f.starts=1
    with pytest.raises(FlowStopped):
        f._arena_menu_call(f._wait_arena_start)
    assert not actions and not l.snapshot()['actions']


def test_invitation_disappearing_on_fresh_proof_needs_no_fold():
    s,f,j,l,state,actions=setup();original=f.recognize
    def reco(name,image):
        if state['frames']>=2:state['invite']=False
        return original(name,image)
    f.recognize=reco
    assert start(f,l)
    assert not state['folds'] and len(actions)==1 and len(l.snapshot()['actions'])==1


def test_fold_uses_position_from_independent_fresh_proof():
    s,f,j,l,state,actions=setup();original=f.recognize
    def reco(name,image):
        if state['frames']>=2:state['tab']=(1170,150,40,25)
        return original(name,image)
    f.recognize=reco
    f._arena_menu_call(lambda:f.capture())
    assert actions==[(2,1190,162)]


def test_invitation_during_classic_action_resets_both_stable_frames():
    s,f,j,l,state,actions=setup();s.scene='arena';state['invite']=False
    original_act=f.act;original_reco=f.recognize;triggered=False;proved=[]
    def act(name,*args,**kwargs):
        nonlocal triggered
        if name=='arena_classic' and not triggered:
            triggered=True;state['invite']=True
        return original_act(name,*args,**kwargs)
    def reco(name,image):
        if name=='玩法_arena_classic':proved.append(state['epoch'])
        return original_reco(name,image)
    f.act=act;f.recognize=reco
    f._arena_menu_call(f._arena_open_classic)
    fold,classic=actions
    assert len(set(epoch for epoch in proved if fold[0]<epoch<classic[0]))>=2
    assert state['folds']==1 and s.calls==[('arena','arena_classic')]
    assert not l.snapshot()['actions']
