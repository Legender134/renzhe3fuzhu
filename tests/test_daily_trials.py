import json
import os
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.daily_trials import DailyTrialFlow
from ninja_daily.catalog import load_catalog
from ninja_daily.policy import prepare_task
from ninja_daily.runtime import trial_task_cap
from ninja_daily.journal import Journal

REPO=Path(__file__).resolve().parents[1]; ROOT=REPO/'vendor/mr3a'
NAMES=['home_actor','home_gathering','back','gathering_bounty','daily_card','join_A','refresh','invite_collapse',
       'prepare','cancel_prepare','receipt_dismiss','ranking_button']
BOXES={name:(20+i*100,20,40,40) for i,name in enumerate(NAMES)}

class SceneSession:
    def __init__(self,scenes,transitions):
        self.scenes=scenes; self.transitions=transitions; self.scene='home'; self.calls=[]; self.failure=''; self.cancel=False
    def ready(self,gesture=False):
        if self.cancel: raise InterruptedError('用户停止')
        if self.failure: raise RuntimeError(self.failure)
    def capture(self): self.ready(); return self.scene
    def click(self,x,y):
        target=next((n for n,b in BOXES.items() if (x,y)==(b[0]+20,b[1]+20)),None)
        assert target is not None,('unrecognized target',x,y)
        key=(self.scene,target); assert key in self.transitions,('illegal transition',key)
        self.calls.append(key); self.scene=self.transitions[key]; return True
    def swipe(self,*args):
        if args==(80,340,80,340,50):
            key=(self.scene,'ultimate'); assert key in self.transitions,('illegal skill gesture',key)
            self.calls.append(key); self.scene=self.transitions[key]; return True
        key=(self.scene,'swipe_right' if args[0]>args[2] else 'swipe_left')
        assert key in self.transitions,('illegal swipe',key)
        self.calls.append(key); self.scene=self.transitions[key]; return True
    def block_gestures(self,reason): self.failure=reason

def scenes(count=4): return {
 'home':{'home','home_actor','home_gathering'}, 'actor':{'actor_weili_jianxin','back'},
 'gathering':{'gathering','left_endpoint','gathering_bounty','back'}, 'parent':{'bounty_parent','daily_card','back'},
 'lobby':{'bounty_lobby','remaining_%d'%count,'empty_lobby','refresh','back'},
 'list':{'bounty_lobby','remaining_%d'%count,'known_A_row','join_A','back'},
 'cooldown':{'bounty_lobby','remaining_%d'%count,'refresh_cooldown','back'},
 'cooldown_row':{'bounty_lobby','remaining_%d'%count,'refresh_cooldown','known_A_row','join_A','back'},
 'cooldown_expired':{'bounty_lobby','remaining_%d'%count,'refresh_cooldown','join_expired','known_A_row','join_A','back'},
 'room':{'room_not_ready','boss_A_80','prepare','back'}, 'expired':{'bounty_lobby','join_expired','refresh','back'},
 'right':{'gathering','right_endpoint','back'}, 'left':{'gathering','left_endpoint','gathering_bounty','back'},
 'invite':{'known_invite','friend_overlay','invite_collapse'},
 'unknown_invite':{'friend_overlay'},
}

def base_transitions(): return {
 ('home','home_actor'):'actor',('actor','back'):'home',('home','home_gathering'):'gathering',
 ('gathering','gathering_bounty'):'parent',('parent','daily_card'):'lobby',
 ('lobby','back'):'parent',('list','back'):'parent',('parent','back'):'gathering',('gathering','back'):'home',
}

def runner(extra=None,count=4,initial='home'):
    trans=base_transitions(); trans.update(extra or {}); session=SceneSession(scenes(count),trans); session.scene=initial
    def recognize(name,image):
        short=name.removeprefix('日常试炼_')
        if short not in session.scenes[image]: return SimpleNamespace(hit=False,box=None)
        return SimpleNamespace(hit=True,box=BOXES.get(short,(10,100,30,30)))
    return session,DailyTrialFlow(session,recognize,pause=lambda:None)

def opts(mode='readonly',runs=1,wait=60): return {'mode':mode,'max_runs':runs,'room_wait_seconds':wait}

def test_catalog_defaults_offer_explicit_bounded_public_pilot():
    item=prepare_task(ROOT,'bounty',{}, {})
    assert item['trial']==opts() and item['options']['最多完成局数']==['1','2','3','4']
    assert item['options']['执行方式']==['只检查次数','公开队伍试运行','加入公开队伍（实验）']
    assert item['options']['等待队伍秒数']==['60','30','120']

def test_treasure_catalog_reports_only_the_observed_finite_entry_check():
    item=next(item for item in load_catalog(ROOT) if item['id']=='treasure')
    assert item['emulator_verified'] is True
    assert item['verification_scope']=='MuMu 实测扫描集会所两端 6 个入口后未识别到藏宝图入口并返回主页；仅验证有限入口检查，公开队伍战斗尚未实测。'

def test_initial_home_gate_passively_waits_for_transient_transition():
    session,flow=runner()
    session.scenes['transient']=set()
    captures=iter(['transient','home'])
    session.capture=lambda: next(captures)
    assert flow._home()=='home'
    assert session.calls==[]

@pytest.mark.parametrize('initial',['invite','unknown_invite'])
def test_initial_home_gate_times_out_without_gestures_on_occluded_home(initial):
    session,flow=runner(initial=initial)
    flow.now=iter([0,0,9]).__next__
    with pytest.raises(RuntimeError,match='识别主页等待超时'):
        flow._home()
    assert session.calls==[]

def test_readonly_follows_actual_home_actor_gathering_lobby_and_full_return():
    session,flow=runner()
    result=flow.run_bounty(opts())
    assert result['state']=='checked_unverified' and result['remaining']==4 and session.scene=='home'
    assert session.calls==[("home","home_gathering"),
      ("gathering","gathering_bounty"),("parent","daily_card"),("lobby","back"),
      ("parent","back"),("gathering","back")]

def test_readonly_and_treasure_do_not_require_or_open_bounty_actor_scope():
    session,flow=runner(); session.scenes['actor']=set()
    assert flow.run_bounty(opts())['state']=='checked_unverified'
    assert all(target!='home_actor' for _,target in session.calls)

def test_public_attempts_one_ultimate_after_full_hud_and_accepts_delayed_cut_in():
    extra={('lobby','refresh'):'list',('list','join_A'):'room',('room','prepare'):'prepared',
           ('hud','ultimate'):'cutin',('receipt','receipt_dismiss'):'ranking',
           ('ranking','ranking_button'):'done',('done','back'):'parent'}
    session,flow=runner(extra)
    session.scenes.update({'prepared':{'battle_intro'},'hud':{'battle_hud_ready'},
      'cutin':{'ultimate_cut_in','ultimate_ready'},'postult':{'boss_hud_A_80'},
      'receipt':{'reward_receipt','receipt_dismiss'},
      'ranking':{'ranking_A','ranking_button'},
      'done':{'bounty_lobby','remaining_3','back'}})
    captures={'prepared':0,'cutin':0}
    original=session.capture
    def capture():
        if session.scene=='prepared':
            captures['prepared']+=1
            if captures['prepared']>=2: session.scene='hud'
        elif session.scene=='cutin':
            captures['cutin']+=1
            if captures['cutin']>=2: session.scene='postult'
        elif session.scene=='postult': session.scene='receipt'
        return original()
    session.capture=capture
    class Journal:
        def record_receipt(self,*args): return 'receipt.json'
    flow.journal=Journal()
    flow.now=lambda:100 if session.scene in ('cutin','postult','receipt','ranking','done') else 0
    result=flow.run_bounty(opts('public'))
    assert result['state']=='completed' and result['completed_runs']==1
    assert result['skill_activation']==[{'ultimate_attempted':True,'ultimate_activated':True}]
    assert [call for call in session.calls if call[1]=='ultimate']==[('hud','ultimate')]

def test_real_public_flow_result_round_trips_through_journal_dashboard(tmp_path):
    extra={('lobby','refresh'):'list',('list','join_A'):'room',('room','prepare'):'prepared',
           ('hud','ultimate'):'cutin',('receipt','receipt_dismiss'):'ranking',
           ('ranking','ranking_button'):'done',('done','back'):'parent'}
    session,flow=runner(extra)
    session.scenes.update({'prepared':{'battle_intro'},'hud':{'battle_hud_ready'},
      'cutin':{'ultimate_cut_in','ultimate_ready'},'postult':{'boss_hud_A_80'},
      'receipt':{'reward_receipt','receipt_dismiss'},'ranking':{'ranking_A','ranking_button'},
      'done':{'bounty_lobby','remaining_3','back'}})
    journal=Journal(tmp_path); run=journal.start_run({'tasks':['bounty']})
    class ReceiptAdapter:
        def record_receipt(self,task_id,image,label): return journal.record_receipt(task_id,b'reward-frame',label)
    flow.journal=ReceiptAdapter(); captures={'prepared':0,'cutin':0}; original=session.capture
    def capture():
        if session.scene=='prepared':
            captures['prepared']+=1
            if captures['prepared']>=2: session.scene='hud'
        elif session.scene=='cutin':
            captures['cutin']+=1
            if captures['cutin']>=2: session.scene='postult'
        elif session.scene=='postult': session.scene='receipt'
        return original()
    session.capture=capture; flow.now=lambda:100 if session.scene in ('cutin','postult','receipt','ranking','done') else 0
    result=flow.run_bounty(opts('public'))
    journal.finish_run(run['run_id'],[dict(id='bounty',name='每日悬赏',**result)])
    row=Journal(tmp_path,recover=False).dashboard([{'id':'bounty','name':'每日悬赏'}])['recent_runs'][-1]
    assert row['results'][0]['completed_runs']==1
    assert row['results'][0]['skill_activation']==[{'ultimate_attempted':True,'ultimate_activated':True}]
    assert len(row['receipts'])==1 and row['receipts'][0]['label']=='reward'

def test_public_phase_budget_covers_queue_start_combat_and_receipt_per_run():
    assert trial_task_cap({'mode':'readonly','max_runs':1,'room_wait_seconds':60}) == 180
    assert trial_task_cap({'mode':'public','max_runs':1,'room_wait_seconds':60}) >= 60+60+180+30
    assert trial_task_cap({'mode':'public','max_runs':4,'room_wait_seconds':120}) >= 4*(120+60+180+30)

def test_gathering_entry_uses_endpoint_compound_without_duplicate_page_authorizer():
    session,flow=runner()
    flow._enter_lobby(flow._enter_gathering(flow._home()))
    # The endpoint compound itself includes the gathering-page predicate.
    assert session.calls[:3]==[('home','home_gathering'),('gathering','gathering_bounty'),('parent','daily_card')]

def test_prepared_timeout_cancels_then_verifies_not_ready_before_back():
    extra={('lobby','refresh'):'list',('list','join_A'):'room',('room','prepare'):'prepared',
           ('prepared','cancel_prepare'):'room',('room','back'):'parent'}
    session,flow=runner(extra); session.scenes['prepared']={'room_prepared','boss_A_80','cancel_prepare'}
    clock=[0]
    def now():
        if session.scene=='prepared': clock[0]+=20
        return clock[0]
    flow.now=now
    result=flow.run_bounty(opts('public'))
    assert result['state']=='checked_unverified' and session.scene=='home'
    assert ('prepared','cancel_prepare') in session.calls and ('room','back') in session.calls

def test_expired_join_is_closed_then_refreshed_before_second_join():
    extra={('lobby','refresh'):'list',('list','join_A'):'expired',('expired','refresh'):'lobby',
           ('expired','back'):'parent'}
    session,flow=runner(extra)
    result=flow.run_bounty(opts('public'))
    assert result['state']=='checked_unverified' and session.scene=='home'
    assert ('expired','refresh') in session.calls

def test_refresh_cooldown_wait_does_not_consume_action_attempts_before_refresh_and_join():
    session,flow=runner({('lobby','refresh'):'list',('list','join_A'):'room'},initial='cooldown')
    waits=[0]
    def pause():
        waits[0]+=1
        if waits[0]==6: session.scene='lobby'
    flow.pause=pause; flow.now=lambda:0
    assert flow._join('cooldown',30)=='room'
    assert session.calls==[('lobby','refresh'),('list','join_A')]

def test_join_waits_through_cooldown_until_delayed_supported_room_arrives():
    session,flow=runner({('list','join_A'):'cooldown'},initial='list'); waits=[0]
    def pause():
        if session.scene=='cooldown':
            waits[0]+=1
            if waits[0]==2: session.scene='room'
    flow.pause=pause; flow.now=lambda:0
    assert flow._join('list',30)=='room'
    assert session.calls==[('list','join_A')]

def test_fourth_join_can_receive_delayed_room_without_dispatching_fifth_join():
    session,flow=runner(initial='list'); waits=[0]
    for index in range(1,5):
        name='list_%d'%index; session.scenes[name]=set(session.scenes['list'])
        session.transitions[(name,'join_A')]='cooldown' if index==4 else 'list_%d'%(index+1)
    session.scene='list_1'
    def pause():
        if session.scene=='cooldown':
            waits[0]+=1
            if waits[0]==2: session.scene='room'
    flow.pause=pause; flow.now=lambda:0
    assert flow._join('list_1',30)=='room'
    assert [target for _,target in session.calls]==['join_A']*4

def test_fourth_join_cooldown_returning_to_list_never_dispatches_fifth_join():
    session,flow=runner(initial='list'); waits=[0]
    for index in range(1,6): session.scenes['list_%d'%index]=set(session.scenes['list'])
    for index in range(1,5):
        session.transitions[('list_%d'%index,'join_A')]='cooldown' if index==4 else 'list_%d'%(index+1)
    session.scene='list_1'
    def pause():
        if session.scene=='cooldown':
            waits[0]+=1
            if waits[0]==2: session.scene='list_5'
    flow.pause=pause; flow.now=lambda:0
    assert flow._join('list_1',30) is None
    assert [target for _,target in session.calls]==['join_A']*4

def test_delayed_room_already_captured_at_deadline_is_classified_before_timeout():
    session,flow=runner({('list','join_A'):'cooldown'},initial='list'); clock=[0]; waits=[0]
    def pause():
        if session.scene=='cooldown':
            waits[0]+=1; clock[0]+=1
            if waits[0]==2: session.scene='room'
    flow.pause=pause; flow.now=lambda:clock[0]
    assert flow._join('list',2)=='room'
    assert session.calls==[('list','join_A')]

def test_cooldown_pause_crossing_deadline_does_not_start_new_capture():
    session,flow=runner(initial='cooldown'); clock=[0]; starts=[]; original=session.capture
    def capture(): starts.append(clock[0]); return original()
    session.capture=capture; flow.now=lambda:clock[0]; flow.pause=lambda:clock.__setitem__(0,2)
    assert flow._join('cooldown',1) is None
    assert starts==[] and session.calls==[]

def test_pending_join_cooldown_crossing_deadline_does_not_start_another_capture():
    session,flow=runner({('list','join_A'):'cooldown'},initial='list')
    clock=[0]; waits=[0]; starts=[]; original=session.capture
    def capture(): starts.append(clock[0]); return original()
    def pause():
        if session.scene=='cooldown':
            waits[0]+=1
            if waits[0]==2: clock[0]=2
    session.capture=capture; flow.now=lambda:clock[0]; flow.pause=pause
    assert flow._join('list',1) is None
    assert starts==[0,0] and session.calls==[('list','join_A')]

def test_post_action_pause_crossing_deadline_does_not_start_result_capture():
    session,flow=runner({('list','join_A'):'cooldown'},initial='list')
    clock=[0]; starts=[]; original=session.capture
    def capture(): starts.append(clock[0]); return original()
    session.capture=capture; flow.now=lambda:clock[0]
    flow.pause=lambda:clock.__setitem__(0,2) if session.scene=='cooldown' else None
    assert flow._join('list',1) is None
    assert starts==[0] and session.calls==[('list','join_A')]

def test_capture_started_within_deadline_accepts_supported_room_after_capture_finishes_late():
    session,flow=runner(initial='cooldown'); clock=[0]; starts=[]
    def capture():
        starts.append(clock[0]); session.scene='room'; clock[0]=2; return session.scene
    session.capture=capture; flow.now=lambda:clock[0]; flow.pause=lambda:clock.__setitem__(0,1)
    assert flow._join('cooldown',1)=='room'
    assert starts==[1] and session.calls==[]

@pytest.mark.parametrize('scene,tokens',[('wrong_room',{'room_not_ready','wrong_boss'}),
                                         ('unknown_room',{'boss_A_80'})])
def test_wrong_boss_or_unknown_room_at_loop_entry_stops_without_gesture(scene,tokens):
    session,flow=runner(initial=scene); session.scenes[scene]=tokens
    with pytest.raises(RuntimeError,match='未知'):
        flow._join(scene,30)
    assert session.calls==[]


def test_empty_refreshes_do_not_use_up_join_attempts_before_a_room_appears():
    session,flow=runner({('list','join_A'):'room'},initial='lobby')
    for i in range(5):
        current='lobby' if i==0 else 'empty_%d'%i
        following='list' if i==4 else 'empty_%d'%(i+1)
        session.scenes[current]=set(session.scenes['lobby'])
        session.transitions[(current,'refresh')]=following
    flow.now=lambda:0
    assert flow._join('lobby',60)=='room'
    assert [target for _,target in session.calls]==['refresh']*5+['join_A']


def test_repeated_expired_rooms_stop_after_four_join_attempts():
    session,flow=runner({('list','join_A'):'expired',('expired','refresh'):'list'},initial='list')
    flow.now=lambda:0
    assert flow._join('list',60) is None
    assert sum(target=='join_A' for _,target in session.calls)==4


def test_empty_lobby_refreshes_have_a_finite_secondary_bound():
    session,flow=runner({('lobby','refresh'):'lobby'},initial='lobby')
    flow.now=lambda:0
    assert flow._join('lobby',30) is None
    assert 4<len(session.calls)<=7


def test_room_search_deadline_stops_even_with_refresh_attempts_remaining():
    session,flow=runner({('lobby','refresh'):'lobby'},initial='lobby')
    clock=[0]
    flow.now=lambda:clock[0]
    flow.pause=lambda:clock.__setitem__(0,clock[0]+16)
    assert flow._join('lobby',30) is None
    assert session.calls==[('lobby','refresh')]*2

def test_known_A_row_can_be_joined_while_refresh_is_cooling_down():
    session,flow=runner({('cooldown_row','join_A'):'room'},initial='cooldown_row')
    assert flow._join('cooldown_row',30)=='room'
    assert session.calls==[('cooldown_row','join_A')]

def test_expired_A_row_is_not_rejoined_during_refresh_cooldown():
    extra={('cooldown_expired','join_A'):'room',('expired','refresh'):'list',('list','join_A'):'room'}
    session,flow=runner(extra,initial='cooldown_expired')
    waits=[0]
    def pause():
        waits[0]+=1
        if waits[0]==1: session.scene='expired'
    flow.pause=pause; flow.now=lambda:0
    assert flow._join('cooldown_expired',30)=='room'
    assert session.calls==[('expired','refresh'),('list','join_A')]

def test_refresh_cooldown_timeout_returns_without_join_or_refresh_gesture():
    session,flow=runner(initial='cooldown'); clock=[0]
    def now():
        clock[0]+=1
        return clock[0]
    flow.now=now
    assert flow._join('cooldown',3) is None
    assert session.calls==[]

def test_stop_during_refresh_cooldown_prevents_gestures():
    session,flow=runner(initial='cooldown')
    def cancel(): session.cancel=True
    flow.pause=cancel; flow.now=lambda:0
    with pytest.raises(InterruptedError): flow._join('cooldown',30)
    assert session.calls==[]

def test_foreground_gate_during_refresh_cooldown_prevents_gestures():
    session,flow=runner(initial='cooldown')
    def leave_foreground(): session.failure='游戏不在前台'
    flow.pause=leave_foreground; flow.now=lambda:0
    with pytest.raises(RuntimeError,match='不在前台'): flow._join('cooldown',30)
    assert session.calls==[]

def test_unknown_page_during_refresh_cooldown_prevents_gestures():
    session,flow=runner(initial='cooldown'); session.scenes['unknown']=set()
    flow.pause=lambda:setattr(session,'scene','unknown'); flow.now=lambda:0
    with pytest.raises(RuntimeError,match='状态未知'):
        flow._join('cooldown',30)
    assert session.calls==[]

def test_refresh_cooldown_reacquires_row_authorization_before_join():
    session,flow=runner({('cooldown_row','join_A'):'room'},initial='cooldown')
    reads=[0]
    def capture():
        reads[0]+=1
        if reads[0]==1: session.scene='cooldown_row'
        elif reads[0]==2: session.scenes['cooldown_row'].discard('known_A_row')
        return session.scene
    session.capture=capture; flow.now=lambda:0
    with pytest.raises(RuntimeError,match='授权画面'):
        flow._join('cooldown',30)
    assert session.calls==[]

@pytest.mark.parametrize('missing',['bounty_lobby','join_expired','refresh'])
def test_expired_refresh_requires_fresh_lobby_state_and_target(missing):
    session,flow=runner({('expired','refresh'):'list'},initial='expired')
    session.scenes['changed']=session.scenes['expired']-{missing}
    session.capture=lambda:'changed'
    with pytest.raises(RuntimeError,match='授权画面|操作目标'):
        flow._join('expired',30)
    assert session.calls==[]

def test_unknown_actor_or_boss_stops_before_room_action():
    session,flow=runner(); session.scenes['actor']={'back'}
    with pytest.raises(RuntimeError,match='忍者页面'): flow.run_bounty(opts('public'))
    assert all(scene!='room' for scene,_ in session.calls)
    session,flow=runner({('lobby','refresh'):'list',('list','join_A'):'room'}); session.scenes['room'].remove('boss_A_80')
    with pytest.raises(RuntimeError,match='页面未知'): flow.run_bounty(opts('public'))
    assert ('room','back') not in session.calls

@pytest.mark.parametrize('scene,tokens',[('prepared',{'room_prepared','boss_A_80','back'}),
    ('intro',{'battle_intro'}),('running',{'battle_running_no_boss'})])
def test_prepared_intro_and_running_states_never_guess_exit_prepare_or_combat(scene,tokens):
    extra={('lobby','refresh'):'list',('list','join_A'):scene}
    session,flow=runner(extra); session.scenes[scene]=tokens
    with pytest.raises(RuntimeError,match='页面未知'): flow.run_bounty(opts('public'))
    assert all(call[0]!=scene for call in session.calls)

def test_known_invite_is_collapsed_before_background_action_and_unknown_invite_stops():
    session,flow=runner({('invite','invite_collapse'):'home'},initial='invite')
    # Overlay handling after home qualification; the initial home gate stays passive.
    assert flow._image()=='home'
    flow.run_bounty(opts()); assert session.calls[0]==('invite','invite_collapse')
    session,flow=runner(initial='unknown_invite')
    with pytest.raises(RuntimeError,match='未支持'): flow._image()
    assert session.calls==[]

def test_persistent_or_replaced_invite_never_allows_background_action():
    session,flow=runner({('invite','invite_collapse'):'invite'},initial='invite')
    with pytest.raises(RuntimeError,match='仍存在'): flow._image()
    assert all(target=='invite_collapse' for _,target in session.calls)
    session,flow=runner({('invite','invite_collapse'):'unknown_invite'},initial='invite')
    with pytest.raises(RuntimeError,match='未支持'): flow._image()
    assert session.calls==[('invite','invite_collapse')]
    session,flow=runner({('invite','invite_collapse'):'home'}); original=session.capture; home_reads=[0]
    def invite_on_final_capture():
        if session.scene=='home':
            home_reads[0]+=1
            if home_reads[0]==2: session.scene='invite'
        return original()
    session.capture=invite_on_final_capture
    flow.run_bounty(opts())
    assert session.calls[:2]==[('invite','invite_collapse'),('home','home_gathering')]

def test_final_recapture_must_keep_row_and_not_ready_room_authorizers():
    session,flow=runner({('lobby','refresh'):'list',('list','join_A'):'room'})
    original=session.capture; captures=[0]
    def capture():
        captures[0]+=1
        if session.scene=='list' and captures[0]>13: session.scenes['list'].discard('known_A_row')
        return original()
    session.capture=capture
    with pytest.raises(RuntimeError,match='授权画面'): flow.run_bounty(opts('public'))
    assert ('list','join_A') not in session.calls
    session,flow=runner({('lobby','refresh'):'list',('list','join_A'):'room'})
    original=session.capture; room_reads=[0]
    def room_change():
        if session.scene=='room':
            room_reads[0]+=1
            if room_reads[0]>=2:
                session.scenes['room'].discard('room_not_ready'); session.scenes['room'].add('room_prepared')
        return original()
    session.capture=room_change
    with pytest.raises(RuntimeError,match='授权画面'): flow.run_bounty(opts('public'))
    assert ('room','back') not in session.calls

def test_treasure_scans_both_ends_and_returns_home_without_entry_click():
    extra={('gathering','swipe_right'):'right',('right','swipe_left'):'left',('left','back'):'home'}
    session,flow=runner(extra)
    result=flow.run_treasure()
    assert result['state']=='checked_unverified' and not result['available'] and session.scene=='home'
    assert ('gathering','swipe_right') in session.calls and ('right','swipe_left') in session.calls

def test_real_trial_results_round_trip_through_journal_and_dashboard(tmp_path):
    extra={('gathering','swipe_right'):'right',('right','swipe_left'):'left',('left','back'):'home'}
    session,flow=runner(extra); treasure=flow.run_treasure()
    journal=Journal(tmp_path); run=journal.start_run({'tasks':['treasure']})
    journal.finish_run(run['run_id'],[dict(id='treasure',name='藏宝图入口检查',**treasure)])
    recent=Journal(tmp_path,recover=False).dashboard([{'id':'treasure','name':'藏宝图入口检查'}])['recent_runs']
    assert recent[-1]['results'][0]['available'] is False

    session,flow=runner(); bounty=flow.run_bounty(opts())
    journal=Journal(tmp_path,recover=False); run=journal.start_run({'tasks':['bounty']})
    journal.finish_run(run['run_id'],[dict(id='bounty',name='每日悬赏',**bounty)])
    assert Journal(tmp_path,recover=False).data['recent_runs'][-1]['results'][0]['remaining']==4

def test_treasure_noop_swipe_is_incomplete_and_alternate_panel_entry_is_found():
    session,flow=runner({('gathering','swipe_right'):'gathering'})
    with pytest.raises(RuntimeError,match='right_endpoint'): flow.run_treasure()
    session,flow=runner({('gathering','swipe_right'):'right',('right','swipe_left'):'left',('left','back'):'home'})
    session.scenes['right'].add('treasure_entry')
    assert flow.run_treasure()['available'] is True

def test_treasure_detects_entry_on_final_left_endpoint_frame():
    session,flow=runner({('gathering','swipe_right'):'right',('right','swipe_left'):'left',('left','back'):'home'})
    session.scenes['left'].add('treasure_entry')
    result=flow.run_treasure()
    assert result['state']=='checked_unverified' and result['available'] is True and session.scene=='home'

def test_treasure_intermediate_frame_checks_endpoint_and_entry_at_most_once():
    extra={
        ('gathering','swipe_right'):'mid_right',
        ('mid_right','swipe_right'):'right',
        ('right','swipe_left'):'mid_left',
        ('mid_left','swipe_left'):'left',
        ('left','back'):'home',
    }
    session,flow=runner(extra)
    session.scenes['mid_right']={'gathering','back'}
    session.scenes['mid_left']={'gathering','back'}
    counts={}
    original=flow.recognize
    def spy(name,image):
        counts[(image,name)]=counts.get((image,name),0)+1
        return original(name,image)
    flow.recognize=spy
    result=flow.run_treasure()
    assert result['state']=='checked_unverified' and result['available'] is False
    for frame in ('mid_right','right','mid_left','left'):
        assert counts.get((frame,'日常试炼_treasure_entry'),0)==1
        assert counts.get((frame,'日常试炼_right_endpoint'),0)<=1
        assert counts.get((frame,'日常试炼_left_endpoint'),0)<=1

@pytest.mark.parametrize('bad_result',[None, SimpleNamespace(hit=None,box=None), SimpleNamespace(hit=1,box=None), SimpleNamespace(hit='false',box=None)])
def test_unexecuted_or_invalid_guard_recognition_blocks_all_gestures(bad_result):
    session,flow=runner({('gathering','swipe_right'):'right',('right','swipe_left'):'left',('left','back'):'home'})
    original=flow.recognize
    def broken_guard(name,image):
        if name=='日常试炼_friend_overlay': return bad_result
        return original(name,image)
    flow.recognize=broken_guard
    with pytest.raises(RuntimeError,match='日常试炼识别未能执行：friend_overlay'):
        flow.run_treasure()
    assert session.calls==[] and '日常试炼识别未能执行' in session.failure

def test_trial_action_rejects_unknown_task_without_gestures(monkeypatch):
    import sys, types
    import ninja_daily
    from ninja_daily import callbacks
    class FakeCustomAction:
        class RunResult:
            def __init__(self,success): self.success=success
        def __init__(self): pass
    class FakeCustomRecognition:
        class AnalyzeResult:
            def __init__(self,box,detail): self.box=box; self.detail=detail
        def __init__(self): pass
    fake_ca=types.SimpleNamespace(CustomAction=FakeCustomAction)
    fake_cr=types.SimpleNamespace(CustomRecognition=FakeCustomRecognition)
    fake_upstream=types.SimpleNamespace(Count=types.SimpleNamespace(reset_count=lambda:None))
    maa_pkg=types.ModuleType('maa'); maa_pkg.__path__=[]
    monkeypatch.setitem(sys.modules,'maa',maa_pkg)
    monkeypatch.setitem(sys.modules,'maa.custom_action',fake_ca)
    monkeypatch.setitem(sys.modules,'maa.custom_recognition',fake_cr)
    monkeypatch.setitem(sys.modules,'maa.define',types.SimpleNamespace(OCRResult=object))
    monkeypatch.setitem(sys.modules,'maa.pipeline',types.SimpleNamespace(JOCR=object))
    from mr3a_registry import Registry
    monkeypatch.setitem(Registry.recognitions,'Count',lambda:SimpleNamespace())
    monkeypatch.setitem(Registry.actions,'ResetCount',lambda:SimpleNamespace())
    monkeypatch.setitem(sys.modules,'ninja_daily.upstream_callbacks',fake_upstream)
    monkeypatch.setattr(ninja_daily,'upstream_callbacks',fake_upstream,raising=False)
    actions={}
    class FakeResource:
        def register_custom_recognition(self,name,inst): return True
        def register_custom_action(self,name,inst): actions[name]=inst; return True
    session=SceneSession(scenes(),base_transitions())
    callbacks.register_callbacks(FakeResource(),session,ROOT,None,None)
    ctx=SimpleNamespace(run_recognition=lambda *a,**kw: SimpleNamespace(hit=False,box=None))
    res=actions['DailyTrialFlow'].run(ctx,SimpleNamespace(custom_action_param='{"task":"unknown_mode"}'))
    assert res.success is False
    assert session.calls==[] and '未知日常试炼任务' in session.failure

def test_stop_before_join_never_dispatches_join():
    session,flow=runner({('lobby','refresh'):'list'})
    original=session.click
    def click(x,y):
        ok=original(x,y)
        if session.scene=='list': session.cancel=True
        return ok
    session.click=click
    with pytest.raises(InterruptedError): flow.run_bounty(opts('public'))
    assert ('list','join_A') not in session.calls

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
@pytest.mark.parametrize('file,node',[
 ('home.png','日常试炼_home_actor'),('home.png','日常试炼_home_gathering'),
 ('current_roster_probe.png','日常试炼_actor_weili_jianxin'),
 ('candidate4_actor_failed.png','日常试炼_actor_weili_jianxin'),('gathering.png','日常试炼_gathering_bounty'),
 ('candidate5_actor_split.png','日常试炼_actor_weili_jianxin'),
 ('gathering.png','日常试炼_left_endpoint'),('gathering_right.png','日常试炼_right_endpoint'),
 ('bounty_menu.png','日常试炼_daily_card'),('bounty_join.png','日常试炼_join_A'),
 ('bounty_reopen.png','日常试炼_join_expired'),
 ('candidate6_lobby_failed.png','日常试炼_bounty_lobby'),
 ('candidate6_lobby_failed.png','日常试炼_join_expired'),
 ('bounty_quick2.png','日常试炼_boss_A_80'),('bounty_quick2.png','日常试炼_room_not_ready'),
 ('prepared-exit-1788691930/frame-02.png','日常试炼_room_prepared'),
 ('skill-contract-1788692311/frame-048.png','日常试炼_battle_hud_ready'),
 ('skill-contract-1788692311/frame-050.png','日常试炼_ultimate_cut_in'),
 ('bounty_wait3.png','日常试炼_reward_receipt'),('bounty_wait3.png','日常试炼_receipt_dismiss'),
 ('bounty_result2.png','日常试炼_ranking_A'),('bounty_result2.png','日常试炼_ranking_button'),
 ('bounty_daily_ready.png','日常试炼_remaining_4'),('bounty_collapse_invite.png','日常试炼_remaining_3'),
 ('candidate7_counter_failed.png','日常试炼_remaining_1'),
 ('skill_probe_remaining1_stable.png','日常试炼_remaining_1'),
 ('readonly_2ca_frames/frame-005.png','日常试炼_remaining_1'),
 ('bounty_return_ready.png','日常试炼_known_invite'),
 ('readonly_2ca_frames/frame-007.png','日常试炼_bounty_parent')])
def test_native_private_positive_predicates(tmp_path,file,node):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd,JOr,JOCR,JTemplateMatch,JColorMatch,JDirectHit
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*a): pytest.fail('recognition cannot gesture')
        def swipe(self,*a): pytest.fail('recognition cannot gesture')
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-core-device'/file).read_bytes(),np.uint8),1); image=cv2.resize(image,(1280,720))
    data=engine.resource.get_node_data(node); kind=data['recognition']['type']; cls={'And':JAnd,'Or':JOr,'OCR':JOCR,'TemplateMatch':JTemplateMatch,'ColorMatch':JColorMatch,'DirectHit':JDirectHit}[kind]
    detail=bounded(engine.tasker.post_recognition(kind,cls(**data['recognition']['param']),image),20,require_success=False).get()
    hits=[n.recognition for n in detail.nodes if n.recognition and n.recognition.hit]
    assert hits,node
    if node=='日常试炼_receipt_dismiss':
        assert 0 <= hits[0].box.x < 420 and 610 <= hits[0].box.y < 710
    if node=='日常试炼_ranking_button':
        assert 585 <= hits[0].box.x < 715 and 645 <= hits[0].box.y < 710

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_expired_text_outside_left_card_cannot_authorize_refresh(tmp_path):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JOr,JOCR
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-core-device/candidate6_lobby_failed.png').read_bytes(),np.uint8),1)
    image=cv2.resize(image,(1280,720))
    data=engine.resource.get_node_data('日常试炼_join_expired')['recognition']
    kind=data['type']; recognition={'Or':JOr,'OCR':JOCR}[kind](**data['param'])
    def hit(frame):
        detail=bounded(engine.tasker.post_recognition(kind,recognition,frame),20,require_success=False).get()
        return any(n.recognition and n.recognition.hit for n in detail.nodes)
    assert hit(image)
    # Same actual text in another card must not authorize refreshing the first card.
    moved=image.copy(); patch=image[280:335,350:455].copy()
    moved[280:335,350:455]=0; moved[450:505,800:905]=patch
    assert not hit(moved)
    assert not hit(np.zeros_like(image))

def test_daily_lobby_and_expired_toast_match_only_observed_complete_text():
    import re
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    title=re.compile(nodes['日常试炼_bounty_lobby']['recognition']['param']['expected'][0])
    assert title.fullmatch('每日悬赏') and title.fullmatch('每日悬賞')
    assert not title.fullmatch('每日悬赏任务') and not title.fullmatch('悬赏')
    toast=re.compile(nodes['日常试炼_join_expired_toast']['recognition']['param']['expected'][0])
    assert toast.fullmatch('加入失败，队伍已经开始战斗')
    for text in ('加入失败','队伍已经开始战斗','加入失败，未知原因','已失效'):
        assert not toast.fullmatch(text)

def test_bounty_parent_title_excludes_adjacent_info_icon_and_keeps_exact_compound():
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    title=nodes['日常试炼_bounty_parent_title']['recognition']['param']
    assert title['roi']==[60,0,244,105]
    assert title['expected']==[r'^悬赏[令合]$'] and title['threshold']==.8
    parent=nodes['日常试炼_bounty_parent']['recognition']
    assert parent['type']=='And'
    assert parent['param']['all_of']==['日常试炼_bounty_parent_title','日常试炼_daily_card']

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_old_and_stopped_bounty_parent_require_title_and_daily_card(tmp_path):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*a): pytest.fail('recognition cannot gesture')
        def swipe(self,*a): pytest.fail('recognition cannot gesture')
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    data=engine.resource.get_node_data('日常试炼_bounty_parent')['recognition']
    recognition=JAnd(**data['param'])
    def hit(frame):
        detail=bounded(engine.tasker.post_recognition('And',recognition,frame),20,require_success=False).get()
        return any(node.recognition and node.recognition.hit for node in detail.nodes)
    paths=[REPO/'.local/daily-core-device/bounty_menu.png',
           REPO/'.local/daily-bounty-20260907/final_bounty120-frames/006.png']
    for path in paths:
        image=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1); image=cv2.resize(image,(1280,720))
        assert hit(image),path.name
        missing_title=image.copy(); missing_title[0:105,60:304]=0
        missing_card=image.copy(); missing_card[420:540,220:500]=0
        assert not hit(missing_title),path.name
        assert not hit(missing_card),path.name

def test_refresh_cooldown_requires_lobby_and_only_observed_two_digit_seconds():
    import re
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    text=nodes['日常试炼_refresh_cooldown_text']['recognition']['param']
    assert text['roi']==[1135,145,80,55]
    pattern=re.compile(text['expected'][0])
    assert all(pattern.fullmatch('0%d秒'%value) for value in range(6))
    assert not any(pattern.fullmatch(value) for value in ('06秒','5秒','05','刷新','15秒','504秒'))
    cooldown=nodes['日常试炼_refresh_cooldown']['recognition']
    assert cooldown['type']=='And'
    assert cooldown['param']['all_of']==['日常试炼_bounty_lobby','日常试炼_refresh_cooldown_text']

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_current_refresh_cooldown_requires_same_frame_lobby_and_timer(tmp_path):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*a): pytest.fail('recognition cannot gesture')
        def swipe(self,*a): pytest.fail('recognition cannot gesture')
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    data=engine.resource.get_node_data('日常试炼_refresh_cooldown')['recognition']
    recognition=JAnd(**data['param'])
    def hit(frame):
        detail=bounded(engine.tasker.post_recognition('And',recognition,frame),20,require_success=False).get()
        return any(node.recognition and node.recognition.hit for node in detail.nodes)
    def frame(name):
        image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-bounty-20260907'/name).read_bytes(),np.uint8),1)
        return cv2.resize(image,(1280,720))
    animation=frame('cooldown.png')
    assert hit(animation)
    for name in ('countdown_0.png','countdown_1.png','countdown_2.png','countdown_3.png'):
        assert hit(frame(name)),name
    assert not hit(frame('countdown_4.png'))
    known_data=engine.resource.get_node_data('日常试炼_known_A_row')['recognition']
    known=JAnd(**known_data['param'])
    detail=bounded(engine.tasker.post_recognition('And',known,frame('countdown_0.png')),20,require_success=False).get()
    assert any(node.recognition and node.recognition.hit for node in detail.nodes)
    missing_lobby=animation.copy(); missing_lobby[0:105,70:370]=0
    missing_timer=animation.copy(); missing_timer[145:200,1135:1215]=0
    assert not hit(missing_lobby)
    assert not hit(missing_timer)

def test_remaining_counter_requires_complete_label_and_one_exact_digit():
    import re
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    patterns=[re.compile(nodes['日常试炼_remaining_%d'%count]['recognition']['param']['expected'][0]) for count in range(5)]
    for count in range(5):
        for colon in (':','：'):
            assert [i for i,p in enumerate(patterns) if p.fullmatch('今日奖励剩余次数%s%d'%(colon,count))]==[count]
    for text in ('今日奖励剩余次数：','1','今日奖励剩余次数：11','今日奖励剩余次数：10',
                 '今日奖励剩余次数：14','今日奖励剩余次数：5','今日奖励剩余次数：1（','奖励剩余次数：1'):
        assert not any(p.fullmatch(text) for p in patterns),text

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_counter_rejects_missing_relocated_and_multidigit_text(tmp_path):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JOCR
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
        def tap(self,*a): pytest.fail('recognition cannot gesture')
        def swipe(self,*a): pytest.fail('recognition cannot gesture')
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-core-device/candidate7_counter_failed.png').read_bytes(),np.uint8),1)
    image=cv2.resize(image,(1280,720))
    recognitions=[JOCR(**engine.resource.get_node_data('日常试炼_remaining_%d'%count)['recognition']['param']) for count in range(5)]
    def counts(frame):
        hits=[]
        for count,reco in enumerate(recognitions):
            detail=bounded(engine.tasker.post_recognition('OCR',reco,frame),20,require_success=False).get()
            if any(n.recognition and n.recognition.hit for n in detail.nodes): hits.append(count)
        return hits
    assert counts(image)==[1]
    missing=image.copy(); missing[145:205,85:315]=0
    moved=missing.copy(); moved[445:505,785:1015]=image[145:205,85:315]
    # Duplicate the actual digit beside itself. Keep both digits inside the
    # counter area so cropping cannot turn this unsupported 11 into a valid 1.
    multiple=image.copy(); multiple[150:195,288:315]=image[195:196,288:315]
    digit=image[150:195,294:309].copy()
    multiple[150:195,288:300]=cv2.resize(digit,(12,45))
    multiple[150:195,302:314]=cv2.resize(digit,(12,45))
    # Prove the negative fixture is readable 11, not merely damaged text.
    probe=JOCR(roi=[85,145,230,60],expected=[r'^今日奖励剩余次数[:：]11$'],threshold=.8)
    detail=bounded(engine.tasker.post_recognition('OCR',probe,multiple),20,require_success=False).get()
    assert any(n.recognition and n.recognition.hit for n in detail.nodes)
    for frame in (missing,moved,multiple): assert counts(frame)==[]

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_actor_compound_rejects_missing_actor_level_or_style(tmp_path):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-core-device/candidate4_actor_failed.png').read_bytes(),np.uint8),1)
    image=cv2.resize(image,(1280,720))
    data=engine.resource.get_node_data('日常试炼_actor_weili_jianxin')
    recognition=JAnd(**data['recognition']['param'])
    def hit(frame):
        detail=bounded(engine.tasker.post_recognition('And',recognition,frame),20,require_success=False).get()
        return any(n.recognition and n.recognition.hit for n in detail.nodes)
    assert hit(image)
    # Mutate each independent authorizer while preserving the other two.
    missing_actor=image.copy(); cv2.rectangle(missing_actor,(790,90),(900,129),(0,0,0),-1)
    missing_level=image.copy(); cv2.rectangle(missing_level,(940,90),(1140,129),(0,0,0),-1)
    missing_style=image.copy(); cv2.rectangle(missing_style,(900,130),(1120,195),(0,0,0),-1)
    assert not hit(missing_actor)
    assert not hit(missing_level)
    assert not hit(missing_style)

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
def test_native_predicates_reject_blank_and_wrong_scope(tmp_path):
    # Positive test above proves the path; this catches broad recognizers accepting blank input.
    import numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd,JOCR,JTemplateMatch,JColorMatch,JDirectHit
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    for node in ('日常试炼_actor_weili_jianxin','日常试炼_join_A','日常试炼_known_invite','日常试炼_bounty_parent',
                 '日常试炼_reward_receipt','日常试炼_battle_hud_ready','日常试炼_ultimate_cut_in'):
        data=engine.resource.get_node_data(node); kind=data['recognition']['type']; cls={'And':JAnd,'OCR':JOCR,'TemplateMatch':JTemplateMatch,'ColorMatch':JColorMatch,'DirectHit':JDirectHit}[kind]
        detail=bounded(engine.tasker.post_recognition(kind,cls(**data['recognition']['param']),np.zeros((720,1280,3),np.uint8)),20,require_success=False).get()
        assert not any(n.recognition and n.recognition.hit for n in detail.nodes),node

@pytest.mark.skipif(not os.environ.get('MAA_NATIVE_DIR'),reason='MAA native opt-in required')
@pytest.mark.parametrize('file',['gathering.png','bounty_daily_ready.png'])
def test_bounty_parent_rejects_other_daily_pages(tmp_path,file):
    import cv2,numpy as np
    from ninja_daily.runtime import Engine,bounded
    from maa.pipeline import JAnd
    class Bridge:
        def isReady(self): return True
        def isStopped(self): return False
        def isGameForeground(self): return True
    engine=Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path/'logs')
    image=cv2.imdecode(np.frombuffer((REPO/'.local/daily-core-device'/file).read_bytes(),np.uint8),1); image=cv2.resize(image,(1280,720))
    data=engine.resource.get_node_data('日常试炼_bounty_parent')
    result=bounded(engine.tasker.post_recognition('And',JAnd(**data['recognition']['param']),image),20,require_success=False).get()
    assert not any(n.recognition and n.recognition.hit for n in result.nodes),file

def test_gathering_endpoint_headings_use_bounded_card_rois():
    import json
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    for name in ('left_one','left_two','left_three','right_one','right_two','right_three'):
        roi=nodes['日常试炼_'+name]['recognition']['param']['roi']
        assert roi[2] <= 320 and roi[3] <= 150

    assert nodes['日常试炼_home']['recognition']['param']['roi']==[0,380,160,120]
    assert nodes['日常试炼_home_gathering_visual']['recognition']['param']['roi']==[700,540,260,150]

def test_bounty_parent_requires_scoped_title_and_daily_card():
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    parent=nodes['日常试炼_bounty_parent']['recognition']
    assert parent['type']=='And'
    assert parent['param']['all_of']==['日常试炼_bounty_parent_title','日常试炼_daily_card']
    title=nodes['日常试炼_bounty_parent_title']['recognition']['param']
    assert title['roi']==[60,0,244,105]
    assert title['expected']==['^悬赏[令合]$']

def test_actor_ocr_components_keep_exact_actor_and_full_level_boundary():
    import json,re
    nodes=json.loads((REPO/'vendor/mr3a/resource/pipeline/日常试炼.json').read_text('utf-8'))
    compound=nodes['日常试炼_actor_weili_jianxin']['recognition']['param']['all_of']
    assert compound==['日常试炼_actor_name','日常试炼_actor_level','日常试炼_actor_style']
    actor=nodes['日常试炼_actor_name']['recognition']['param']
    level=nodes['日常试炼_actor_level']['recognition']['param']
    assert actor['roi']==[790,90,160,95] and level['roi']==[900,90,240,75]
    actor_pattern=re.compile(actor['expected'][0]); level_pattern=re.compile(level['expected'][0])
    assert actor_pattern.fullmatch('卫鲤') and not actor_pattern.fullmatch('卫鲤鱼')
    for value in ('Lv.120/120','Ly.120/120','V.120/120'): assert level_pattern.fullmatch(value)
    assert not level_pattern.fullmatch('Lv.119/120')
