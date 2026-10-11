import pytest
from test_arena_invitation import setup
from ninja_daily.visual_flow import FlowStopped


def test_narrow_entry_folds_exact_invitation_then_passes_a_new_frame_and_restores_scope():
    s,f,j,l,state,actions=setup();s.scene='home';capture=f.capture;recognize=f.recognize
    f.enter('narrow')
    assert len(actions)==3 and state['folds']==1
    assert actions[1][0]>actions[0][0] and not state['invite']
    assert s.calls==[('home','home_duel'),('duel','narrow_entry')] and s.scene=='narrow'
    assert f.capture==capture and f.recognize==recognize and s.deadline==100
    assert not l.snapshot()['actions'] and not j.receipts and f.starts==f.completed==0


@pytest.mark.parametrize('problem',['incomplete','other_dialog','after_start','sticky'])
def test_narrow_entry_does_not_fold_unproved_or_active_battle_invitation(problem):
    s,f,j,l,state,actions=setup(proof=problem!='incomplete',sticky=problem=='sticky')
    if problem=='other_dialog':
        original=f.recognize
        from types import SimpleNamespace
        f.recognize=lambda n,im:SimpleNamespace(hit=True,box=None) if n=='玩法_arena_menu_dialog_guard' else original(n,im)
    if problem=='after_start':f.starts=1
    s.scene='home'
    with pytest.raises(FlowStopped):f.enter('narrow')
    assert len(actions)==(1 if problem=='sticky' else 0)
    assert not l.snapshot()['actions'] and not j.receipts


@pytest.mark.parametrize('phase',['home','duel','narrow'])
def test_real_narrow_entry_invitation_cannot_extend_navigation_deadline(phase):
    s,f,j,l,state,actions=setup();s.scene='home';state['invite']=False
    original=f.recognize;late=[]
    def recognize(name,image):
        if name=='玩法_pve_navigation_friend_overlay' and s.scene==phase:
            state['invite']=True
            if not late:
                s.clock=s.deadline-.1;late.append(True)
        detail=original(name,image)
        if name=='玩法_arena_invite_collapse':s.clock+=.2
        return detail
    f.recognize=recognize
    with pytest.raises(FlowStopped):f.enter('narrow')
    assert not state['folds']
    assert len(actions)=={'home':0,'duel':1,'narrow':2}[phase]
    assert s.deadline==100 and f.recognize is recognize
    assert not l.snapshot()['actions'] and not j.receipts
