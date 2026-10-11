"""Only a proven solo captain room may select, match, or recover before queue."""
from types import SimpleNamespace
import pytest
from test_duel_modes import make,BOX
from ninja_daily.visual_flow import FlowStopped
from test_narrow_hud import SOURCE
from gameplay_graphs import gameplay_graphs

PARTS={'3v3_team_captain','3v3_empty_slot_1','3v3_empty_slot_2','3v3_join_text'}
GUARD_NODES={**{name:'pve_navigation_'+name for name in ('friend_overlay','pause_dialog','unknown_dialog')},
             'navigation_revive':'pve_navigation_pve_revive'}


def solo(returning=False):
    s,f,p,j,ledger=make('3v3',options={});s.scene='3v3';s.deadline=100.
    BOX['3v3_return_team']=(1080,500,20,20)
    s.scenes['match'].update(PARTS)
    if returning:
        s.scenes['3v3'].discard('3v3_mode');s.scenes['3v3'].add('3v3_return_team')
        s.transitions[('3v3','3v3_return_team')]='match'
    s.scenes['leave']={'3v3_leave_team_dialog','3v3_leave_team_confirm'}
    s.transitions.update({('3v3','back'):'leave',('leave','3v3_leave_team_confirm'):'duel'})
    old=s.recognize
    def reco(name,image):
        n=name.removeprefix('玩法_')
        if n=='3v3_solo_team' or n in ('3v3_join','3v3_difficulty_open') and '3v3_matching_page' in s.scenes[image]:
            yes=PARTS<=s.scenes[image]
            return SimpleNamespace(hit=yes,box=BOX.get(n,(10,10,20,20)) if yes else None)
        return old(name,image)
    f.recognize=reco
    ready=s.ready
    def checked(gesture=False):
        ready(gesture)
        if s.deadline is not None and s.clock>=s.deadline:raise RuntimeError('deadline')
    s.ready=checked
    return s,f,p,j,ledger


def test_return_team_button_reopens_only_for_fresh_solo_proof_then_matches():
    s,f,p,j,ledger=solo(returning=True)
    assert f.team_prepare(p)=='樱之谷'
    assert ('3v3','3v3_return_team') in s.calls and ('match','3v3_join') in s.calls
    assert f.starts==1 and not ledger.snapshot()['actions'] and not j.receipts


@pytest.mark.parametrize('part',sorted(PARTS))
def test_initial_non_solo_or_not_captain_cannot_join(part):
    s,f,p,j,ledger=solo();s.scenes['match'].remove(part)
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert not any(n=='3v3_join' for _,n in s.calls) and f.starts==0
    assert not f.three_v_three_team_known and not ledger.snapshot()['actions']


@pytest.mark.parametrize('part',sorted(PARTS))
def test_actual_join_frame_must_reprove_empty_slots_captain_and_solo_button(part):
    s,f,p,j,ledger=solo();act=f.act
    def changed(target,*a,**kw):
        if target=='3v3_join':s.scenes['match'].remove(part)
        return act(target,*a,**kw)
    f.act=changed
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert not any(n=='3v3_join' for _,n in s.calls) and f.starts==0


@pytest.mark.parametrize('danger',['friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_actual_join_frame_raw_danger_hit_without_box_blocks(danger):
    s,f,p,j,ledger=solo();act=f.act;reco=f.recognize;active=[False]
    def recognition(name,image):
        if active[0] and name in ('玩法_'+danger,'玩法_'+GUARD_NODES[danger]):return SimpleNamespace(hit=True,box=None)
        return reco(name,image)
    def changed(target,*a,**kw):
        if target=='3v3_join':active[0]=True
        return act(target,*a,**kw)
    f.recognize=recognition;f.act=changed
    with pytest.raises(FlowStopped):f.team_prepare(p)
    assert not any(n=='3v3_join' for _,n in s.calls) and f.starts==0


def test_solo_exit_waits_for_departing_team_page_without_duplicate_back():
    s,f,p,j,ledger=solo(returning=True);s.scene='match'
    f.three_v_three_team_known=True;f.three_v_three_return_safe=True
    capture=s.capture;old_frame=[True]
    def lag():
        if s.scene=='3v3' and old_frame[0]:old_frame[0]=False;return 'match'
        return capture()
    s.capture=lag
    f.home('3v3')
    assert s.scene=='home'
    assert s.calls==[('match','back'),('3v3','back'),('leave','3v3_leave_team_confirm'),('duel','back')]
    assert not f.three_v_three_team_known and not f.three_v_three_return_safe
    assert not ledger.snapshot()['actions'] and not j.receipts


def test_existing_return_team_hall_does_not_assume_other_people_can_be_left():
    s,f,p,j,ledger=solo(returning=True);s.scenes['match'].discard('3v3_empty_slot_2')
    with pytest.raises(FlowStopped):f.home('3v3')
    assert s.calls==[('3v3','3v3_return_team')]
    assert not any(n in ('back','3v3_leave_team_confirm','3v3_join') for _,n in s.calls)


def test_initial_return_team_hall_can_reprove_solo_then_exit_completely():
    s,f,p,j,ledger=solo(returning=True)
    f.home('3v3')
    assert s.scene=='home' and s.calls==[('3v3','3v3_return_team'),('match','back'),
        ('3v3','back'),('leave','3v3_leave_team_confirm'),('duel','back')]
    assert f.starts==0 and not j.receipts


def test_unfinished_queue_cannot_reenter_or_leave_team():
    s,f,p,j,ledger=solo(returning=True);f.three_v_three_team_known=True
    f.three_v_three_return_safe=False;f.starts=1
    with pytest.raises(FlowStopped):f.home('3v3')
    assert not s.calls


def test_unknown_prompt_cannot_use_leave_confirmation():
    s,f,p,j,ledger=solo();s.scene='leave';s.scenes['leave'].discard('3v3_leave_team_dialog')
    s.scenes['leave'].add('unknown_dialog');f.three_v_three_return_safe=True
    with pytest.raises(FlowStopped):f.home('3v3')
    assert not s.calls


def test_known_leave_prompt_does_not_hide_another_unknown_purchase():
    s,f,p,j,ledger=solo();s.scene='leave';f.three_v_three_return_safe=True;reco=f.recognize
    def conflict(name,image):
        if name in ('玩法_unknown_dialog','玩法_'+GUARD_NODES['unknown_dialog']):return SimpleNamespace(hit=True,box=None,
            filtered_results=[SimpleNamespace(text='提示'),SimpleNamespace(text='购买')])
        return reco(name,image)
    f.recognize=conflict
    with pytest.raises(FlowStopped):f.home('3v3')
    assert not s.calls


def test_acknowledged_leave_requires_actual_destination_not_just_another_click():
    s,f,p,j,ledger=solo();s.scene='leave';f.three_v_three_return_safe=True
    s.transitions[('leave','3v3_leave_team_confirm')]='leave'
    with pytest.raises(FlowStopped):f.home('3v3')
    assert s.calls==[('leave','3v3_leave_team_confirm')] and s.clock<=7


def test_outer_run_cannot_restart_failed_home_and_repeat_acknowledged_leave():
    s,f,p,j,ledger=solo();s.scene='home'
    s.transitions[('leave','3v3_leave_team_confirm')]='leave'
    result=f.run(p)
    assert result['state']=='checked_unverified'
    assert [call for call in s.calls if call[1]=='3v3_leave_team_confirm']==[
        ('leave','3v3_leave_team_confirm')]
    assert s.deadline==100. and len(j.receipts)==1 and not ledger.snapshot()['actions']


def test_failed_home_second_call_is_readonly_and_does_not_reset_transition_limit():
    s,f,p,j,ledger=solo();s.scene='leave';f.three_v_three_return_safe=True
    s.transitions[('leave','3v3_leave_team_confirm')]='leave'
    with pytest.raises(FlowStopped):f.home('3v3')
    calls=list(s.calls);clock=s.clock
    def forbidden_capture():raise AssertionError('cleanup reentry captured another frame')
    s.capture=forbidden_capture
    with pytest.raises(FlowStopped):f.home('3v3')
    assert s.calls==calls and s.clock==clock and s.deadline==100.


@pytest.mark.parametrize('danger',['friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_leave_confirm_fresh_frame_cannot_hide_a_raw_danger(danger):
    s,f,p,j,ledger=solo();s.scene='leave';f.three_v_three_return_safe=True
    act=f.act;reco=f.recognize;active=[False]
    def recognition(name,image):
        if active[0] and name in ('玩法_'+danger,'玩法_'+GUARD_NODES[danger]):return SimpleNamespace(hit=True,box=None)
        return reco(name,image)
    def changed(target,*a,**kw):
        active[0]=True
        return act(target,*a,**kw)
    f.act=changed;f.recognize=recognition
    with pytest.raises(FlowStopped):f.home('3v3')
    assert not s.calls and not j.receipts and not ledger.snapshot()['actions']
    assert s.deadline==100.


def test_home_final_ready_deadline_is_checked_before_claiming_arrival():
    s,f,p,j,ledger=solo();s.scene='home';s.deadline=1.;reco=f.recognize
    def delayed(name,image):
        result=reco(name,image)
        if name=='玩法_home':s.clock=1.
        return result
    f.recognize=delayed
    with pytest.raises(RuntimeError,match='deadline'):f.home('3v3')
    assert not s.calls and s.deadline==1. and not j.receipts


@pytest.mark.parametrize('value',[None,1,'false'])
def test_non_boolean_navigation_guard_cannot_authorize_join(value):
    s,f,p,j,ledger=solo();reco=f.recognize
    f.recognize=lambda name,image:(SimpleNamespace(hit=value,box=None)
        if name in ('玩法_friend_overlay','玩法_'+GUARD_NODES['friend_overlay']) else reco(name,image))
    with pytest.raises(FlowStopped,match='识别未能执行'):f.team_prepare(p)
    assert not s.calls and not f.starts and not ledger.snapshot()['actions']


def test_graph_solo_action_entails_full_empty_team_and_observed_literal_word():
    graph=gameplay_graphs(SOURCE)['扩展玩法']
    assert graph['玩法_3v3_join_text']['recognition']['param']['expected']==['^[单単]人匹配$']
    assert graph['玩法_3v3_join']['recognition']['param']==dict(all_of=['玩法_3v3_solo_team'],box_index=0)
    assert graph['玩法_3v3_solo_team']['recognition']['param']['all_of']==[
        '玩法_3v3_matching_page','玩法_3v3_team_captain','玩法_3v3_empty_slot_1',
        '玩法_3v3_empty_slot_2','玩法_3v3_join_text']
    assert graph['玩法_3v3_return_team']['recognition']['param']['all_of']==[
        '玩法_3v3_lobby','玩法_3v3_return_team_text']
    assert graph['玩法_3v3_current_selection']['recognition']['param']['roi']==[290,612,100,40]
