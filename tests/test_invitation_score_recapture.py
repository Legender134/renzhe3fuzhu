"""Invitation entry observes score animation without weakening confirmation proof."""
from types import SimpleNamespace
import pytest
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make

FIELDS=('arena_result_score_yellow','arena_result_total','arena_result_highest',
        'arena_result_distance','arena_result_coins','arena_result_score_button')

def partial(*,always=False,missing=None):
    s,f,r=make('final');original=f.recognize;capture=s.capture;frames=[]
    def shot():frames.append(True);return capture()
    def reco(name,image):
        n=name.removeprefix('玩法_')
        if n in ('arena_result_score','arena_result_classic_score') and (always or len(frames)==1):
            return SimpleNamespace(hit=False,box=None)
        if n in FIELDS:return SimpleNamespace(hit=n!=missing,box=[10,10,30,30] if n!=missing else None)
        return original(name,image)
    s.capture=shot;f.recognize=reco;f.starts=0;f.completed=0;f.capture()
    return s,f,r,frames

def test_transient_title_is_replaced_readonly_before_original_full_confirmation():
    s,f,r,frames=partial();ui=InvitationUI(f)
    assert ui.observe_arena_score() and len(frames)==2 and s.clock==.4
    assert not s.calls and not r and not ui.opened and not f.starts and not f.completed

def test_entry_recovery_uses_original_dismiss_and_never_creates_battle_or_reward():
    s,f,r,frames=partial();frames.clear();calls=[]
    def home(task):
        assert task=='arena' and s.scene=='lobby'
        s.scenes['home']={'home'};s.scene='home';calls.append('home')
    f.home=home;f._preproof=lambda operation:calls.append('settings')
    f._arena_menu_call=lambda operation:operation();f.wait=lambda *a,**kw:None
    ui=InvitationUI(f);ui.enter()
    assert s.calls==[('final','arena_dismiss')] and calls==['home','settings']
    assert not r and ui.opened and not f.starts and not f.completed
    assert any(e.get('new_battle') is False for e in f.evidence)

@pytest.mark.parametrize('missing',FIELDS)
def test_missing_numeric_or_button_field_never_selects_recapture(missing):
    s,f,r,frames=partial(always=True,missing=missing)
    assert InvitationUI(f).observe_arena_score() is False
    assert len(frames)==1 and s.clock==0 and not s.calls and not r

def test_three_partial_titles_stop_without_dispatch_or_receipt():
    s,f,r,frames=partial(always=True)
    with pytest.raises(FlowStopped,match='完整标题'):InvitationUI(f).observe_arena_score()
    assert len(frames)==3 and s.clock==.8 and not s.calls and not r

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','relay_selector'])
def test_danger_on_partial_frame_prevents_recapture_and_confirmation(danger):
    s,f,r,frames=partial(always=True);s.scenes['final'].add(danger)
    with pytest.raises(FlowStopped):InvitationUI(f).observe_arena_score()
    assert len(frames)==1 and not s.calls and not r

@pytest.mark.parametrize('problem',['cancel','deadline','local_timeout'])
def test_recapture_checks_cancellation_original_deadline_and_six_second_budget(problem):
    s,f,r,frames=partial(always=True);pause=f.pause
    def stop():
        pause()
        if problem=='cancel':s.cancel=True
        elif problem=='deadline':s.clock=101
        else:s.clock=6
    f.pause=stop
    with pytest.raises((FlowStopped,RuntimeError)):InvitationUI(f).observe_arena_score()
    assert len(frames)==1 and not s.calls and not r and s.deadline==100

def test_slow_full_proof_cannot_escape_local_observation_budget():
    s,f,r,frames=partial();original=f.recognize
    def slow(name,image):
        detail=original(name,image)
        if name=='玩法_arena_result_score':s.clock+=6
        return detail
    f.recognize=slow
    with pytest.raises(FlowStopped,match='超时'):InvitationUI(f).observe_arena_score()
    assert len(frames)==1 and not s.calls and not r

def test_partial_frame_followed_by_unknown_does_not_authorize_input():
    s,f,r,frames=partial(always=True);pause=f.pause
    def change():pause();s.scene='unknown'
    f.pause=change;original=f.recognize
    def unknown(name,image):
        if image=='unknown':return SimpleNamespace(hit=False,box=None)
        return original(name,image)
    f.recognize=unknown
    assert InvitationUI(f).observe_arena_score() is False
    assert len(frames)==2 and not s.calls and not r

@pytest.mark.parametrize('problem',['cancel','timeout'])
def test_partial_field_checks_stop_before_remaining_recognitions(problem):
    s,f,r,frames=partial(always=True);original=f.recognize;seen=[]
    def slow(name,image):
        seen.append(name);detail=original(name,image)
        if name=='玩法_arena_result_total':
            if problem=='cancel':s.cancel=True
            else:s.clock=6
        return detail
    f.recognize=slow
    with pytest.raises((FlowStopped,RuntimeError)):InvitationUI(f).observe_arena_score()
    assert '玩法_arena_result_highest' not in seen and not s.calls and not r

def test_non_score_routes_keep_original_interface_without_a_recapture_clock():
    f=SimpleNamespace(hit=lambda name:False)
    assert InvitationUI(f).observe_arena_score() is False
