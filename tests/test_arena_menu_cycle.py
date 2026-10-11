"""Arena menu actions own fresh guards and acknowledged navigation waits."""
from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped, MissingProof, StalePreAction
from test_duel_modes import make, BOX


GUARDS=('friend_overlay','arena_menu_dialog_guard')
MAPPED={'pve_navigation_friend_overlay':'friend_overlay',
        'arena_menu_dialog_guard':'arena_menu_dialog_guard'}


def menu(scene='arena'):
    s,f,p,j,ledger=make();s.scene=scene;s.deadline=100
    trace=[];epoch=0;original=s.capture;reco=f.recognize;click=s.click
    def capture():
        nonlocal epoch
        image=original();epoch+=1;trace.append(('capture',epoch,image));return image
    def recognize(name,image):
        key=MAPPED.get(name.removeprefix('玩法_'),name.removeprefix('玩法_'))
        trace.append(('reco',epoch,key,image))
        if key in GUARDS:
            return SimpleNamespace(hit=key in s.scenes[image],box=None)
        return reco(name,image)
    def dispatch(x,y):
        target=next(n for n,b in BOX.items() if (x,y)==(b[0]+10,b[1]+10))
        trace.append(('act',epoch,target,s.scene,s.clock));return click(x,y)
    s.capture=capture;s.click=dispatch;f.recognize=recognize
    return s,f,j,ledger,trace


def delayed(s,source,target,destination,frames):
    """ACK once, expose the old source for N later independent captures."""
    s.transitions[(source,target)]=source
    original=s.capture;left=None
    def capture():
        nonlocal left
        if (source,target) in s.calls and s.scene==source:
            if left is None:left=frames
            if left==0:s.scene=destination
            else:left-=1
        return original()
    s.capture=capture


def test_classic_first_click_follows_two_independent_full_stable_frames():
    s,f,j,l,t=menu();f.arena_prepare()
    first=next(e for e in t if e[0]=='act' and e[2]=='arena_classic')
    proved={e[1] for e in t if e[0]=='reco' and e[2]=='arena_classic' and e[1]<first[1]}
    assert len(proved)>=2
    assert s.calls==[('arena','arena_classic'),('prep','arena_start')]
    assert f.starts==1 and len(l.snapshot()['actions'])==1


@pytest.mark.parametrize('scene,calls',[
    ('arena',[]),('duel',[('duel','arena_entry')]),('prep',[('prep','back')])])
def test_enter_resumes_a_known_menu_without_requiring_manual_home(scene,calls):
    s,f,j,l,t=menu(scene);s.transitions[('prep','back')]='arena'
    f.enter('arena')
    assert s.scene=='arena' and s.calls==calls
    assert not l.snapshot()['actions'] and not f.starts


def test_resume_stuck_preparation_does_not_repeat_back():
    s,f,j,l,t=menu('prep');s.transitions[('prep','back')]='prep'
    with pytest.raises(FlowStopped):f.enter('arena')
    assert s.calls==[('prep','back')] and not l.snapshot()['actions']


@pytest.mark.parametrize('frames',[2,12])
def test_acknowledged_classic_waits_through_source_arena_until_prep(frames):
    s,f,j,l,t=menu();delayed(s,'arena','arena_classic','prep',frames)
    f.arena_prepare()
    assert 1<=s.calls.count(('arena','arena_classic'))<=2
    assert s.calls.count(('prep','arena_start'))==1 and len(l.snapshot()['actions'])==1


def test_stable_same_source_has_at_most_one_nonconsumption_retry_inside_original_end():
    s,f,j,l,t=menu();s.transitions[('arena','arena_classic')]='arena'
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert s.calls==[('arena','arena_classic')]*2
    attempts=[e for e in t if e[0]=='act']
    assert attempts[1][4]-attempts[0][4]>=3 and s.clock<=25.5
    assert not l.snapshot()['actions'] and not f.starts and s.deadline==100


def test_old_selected_center_still_needs_only_second_nonconsumption_click():
    s,f,j,l,t=menu();s.scenes['selected']={'arena','arena_classic','arena_classic_selected'}
    s.transitions[('arena','arena_classic')]='selected'
    s.transitions[('selected','arena_classic')]='prep'
    f.arena_prepare()
    assert s.calls==[('arena','arena_classic'),('selected','arena_classic'),('prep','arena_start')]


def test_resume_known_plan_cancels_once_and_returns_to_arena_for_objective_check():
    s,f,j,l,t=menu();s.scene='plan';s.scenes['plan']={'plan_dialog','plan_cancel'}
    s.transitions.update({('plan','plan_cancel'):'prep',('prep','back'):'arena'})
    f.enter('arena')
    assert s.calls==[('plan','plan_cancel'),('prep','back')] and s.scene=='arena'
    assert not f.starts and not l.snapshot()['actions']


def test_classic_arrival_after_old_twelve_second_bound_does_not_start_twice():
    s,f,j,l,t=menu();delayed(s,'arena','arena_classic','prep',42)
    f.arena_prepare()
    assert s.clock>12 and s.clock<25
    assert s.calls.count(('prep','arena_start'))==1 and f.starts==1
    assert s.calls.count(('arena','arena_classic'))<=2


def test_classic_wait_keeps_earlier_session_deadline():
    s,f,j,l,t=menu();s.deadline=5;s.transitions[('arena','arena_classic')]='arena'
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert s.clock<=5.5 and s.deadline==5 and not f.starts


@pytest.mark.parametrize('route',['enter','prepare','home'])
def test_every_arena_action_rechecks_both_guard_regions_on_its_own_capture(route):
    s,f,j,l,t=menu('home' if route=='enter' else 'arena')
    {'enter':lambda:f.enter('arena'),'prepare':f.arena_prepare,'home':lambda:f.home('arena')}[route]()
    for event in (e for e in t if e[0]=='act'):
        keys=[e[2] for e in t if e[0]=='reco' and e[1]==event[1]]
        assert all(n in keys for n in GUARDS)
    assert s.deadline==100


def test_plan_cancel_and_extra_clear_reprove_both_guard_regions_before_start():
    s,f,j,l,t=menu()
    s.scenes['plan']={'plan_dialog','plan_cancel'}
    s.scenes['checked']=set(s.scenes['prep'])|{'extra_clear'}
    s.scenes['checked'].discard('extras_clear')
    s.transitions.update({('arena','arena_classic'):'plan',('plan','plan_cancel'):'checked',
                          ('checked','extra_clear'):'prep'})
    f.arena_prepare()
    assert s.calls==[('arena','arena_classic'),('plan','plan_cancel'),('checked','extra_clear'),('prep','arena_start')]
    for event in (e for e in t if e[0]=='act'):
        keys=[e[2] for e in t if e[0]=='reco' and e[1]==event[1]]
        assert all(n in keys for n in GUARDS)


def test_changed_classic_box_on_fresh_action_cannot_use_stable_old_target():
    s,f,j,l,t=menu();original=f.act;reco=f.recognize;active=False
    def action(name,*args,**kwargs):
        nonlocal active
        active=True
        try:return original(name,*args,**kwargs)
        finally:active=False
    def recognize(name,image):
        result=reco(name,image)
        if active and name=='玩法_arena_classic':
            return SimpleNamespace(hit=True,box=[900,600,20,20])
        return result
    f.act=action;f.recognize=recognize
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert not s.calls and not l.snapshot()['actions']


def test_intervening_unknown_resets_classic_two_frame_stability():
    s,f,j,l,t=menu();s.scenes['unknown']=set();original=s.capture
    frames=iter(['arena','unknown','arena','arena'])
    def capture():
        s.scene=next(frames,s.scene);return original()
    s.capture=capture;f.arena_prepare()
    first=next(e for e in t if e[0]=='act')
    prior=[e[2] for e in t if e[0]=='capture' and e[1]<first[1]]
    assert prior[-2:]==['arena','arena'] and 'unknown' in prior


@pytest.mark.parametrize('target',['home_duel','arena_entry','arena_classic','arena_start','back'])
@pytest.mark.parametrize('guard',GUARDS)
def test_danger_appearing_only_on_action_capture_blocks_even_without_box(target,guard):
    s,f,j,l,t=menu('home' if target in ('home_duel','arena_entry') else 'arena')
    original=f.act;recognize=f.recognize;action=False
    def act(name,*args,**kwargs):
        nonlocal action
        action=name==target
        try:return original(name,*args,**kwargs)
        finally:action=False
    def reco(name,image):
        if action and MAPPED.get(name.removeprefix('玩法_'))==guard:
            return SimpleNamespace(hit=True,box=None)
        return recognize(name,image)
    f.act=act;f.recognize=reco
    operation=(lambda:f.enter('arena')) if target in ('home_duel','arena_entry') else (lambda:f.home('arena')) if target=='back' else f.arena_prepare
    with pytest.raises(FlowStopped):operation()
    assert not any(name==target for _,name in s.calls)
    assert not l.snapshot()['actions']


@pytest.mark.parametrize('bad',[None,0,1,'false'])
def test_nonboolean_fresh_guard_is_not_negative(bad):
    s,f,j,l,t=menu();original=f.recognize
    def reco(name,image):
        if name=='玩法_pve_navigation_friend_overlay':return SimpleNamespace(hit=bad,box=None)
        return original(name,image)
    f.recognize=reco
    with pytest.raises(FlowStopped):f.arena_prepare()
    assert not s.calls and not l.snapshot()['actions']


def test_start_target_missing_on_three_new_frames_never_reserves_or_dispatches():
    s,f,j,l,t=menu();original=f.recognize;queries=[]
    def recognize(name,image):
        if name=='玩法_arena_start':
            queries.append(image);return SimpleNamespace(hit=False,box=None)
        return original(name,image)
    f.recognize=recognize
    with pytest.raises(MissingProof):f.arena_prepare()
    assert queries==['prep']*3 and not l.snapshot()['actions']


@pytest.mark.parametrize('source,target,dest',[('arena','back','duel'),('duel','back','home'),('prep','back','arena')])
def test_home_acknowledged_back_waits_in_old_source_without_a_second_back(source,target,dest):
    s,f,j,l,t=menu(source);s.transitions[('prep','back')]='arena'
    delayed(s,source,target,dest,5)
    f.home('arena')
    assert s.scene=='home' and s.calls.count((source,target))==1
    assert not l.snapshot()['actions'] and not j.receipts


def test_home_stuck_source_times_out_with_one_back_and_does_not_restart_cleanup():
    s,f,j,l,t=menu();s.transitions[('arena','back')]='arena'
    with pytest.raises(FlowStopped):f.home('arena')
    assert s.calls==[('arena','back')] and s.clock<=8.5
    with pytest.raises(FlowStopped):f.home('arena')
    assert s.calls==[('arena','back')] and s.deadline==100


@pytest.mark.parametrize('kind,limit',[('unknown',3.7),('loading',8.5)])
def test_home_pending_unknown_or_loading_never_dispatches_another_back(kind,limit):
    s,f,j,l,t=menu();s.scenes[kind]={kind} if kind=='loading' else set()
    s.transitions[('arena','back')]=kind
    with pytest.raises(FlowStopped):f.home('arena')
    assert s.calls==[('arena','back')] and s.clock<=limit and s.deadline==100


@pytest.mark.parametrize('problem',['cancel','late','stale','gesture_failure'])
def test_menu_interruption_preserves_limits_scope_and_does_not_retry(problem):
    s,f,j,l,t=menu();original=f.recognize;act=f.act;active=False
    def action(name,*args,**kwargs):
        nonlocal active
        active=True
        try:return act(name,*args,**kwargs)
        finally:active=False
    def reco(name,image):
        result=original(name,image)
        if active and name=='玩法_arena_classic':
            if problem=='cancel':s.cancel=True
            elif problem=='late':s.clock=101
            elif problem=='stale':s.clock+=1.71
        return result
    f.act=action;f.recognize=reco
    if problem=='gesture_failure':s.click=lambda *args:False
    with pytest.raises((FlowStopped,RuntimeError)):f.arena_prepare()
    assert not s.calls and not l.snapshot()['actions']
    assert f.recognize is reco and not f.cache and not f.details and s.deadline==100
