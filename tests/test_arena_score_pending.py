"""Complete classic score cards can wait for their still-absent final button."""
import pytest
from test_arena_score_animation import graph
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

PARTS=('arena_result_classic_title','arena_result_total','arena_result_distance','arena_result_coins')
CURRENT='goal_arena_overlay_blood_failure.png'
FINAL='goal_arena_small_green_current.png'

def setup():
    s,f,r=make('pending');s.scenes['pending']={'arena_result_score_pending'}
    s.scenes['final']={'arena_result_classic_score','arena_settlement','arena_dismiss'}
    return s,f,r

def test_complete_card_is_readonly_and_never_part_of_final_or_click_targets(graph):
    node=graph['玩法_arena_result_score_pending']
    assert node['recognition']==dict(type='And',param=dict(all_of=['玩法_'+n for n in PARTS],box_index=0))
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
    assert all('玩法_arena_result_score_pending' not in str(graph['玩法_'+n])
               for n in ('arena_settlement','arena_dismiss','arena_result_classic_score',
                         'arena_result_score_animation','arena_result_rank_confirm','arena_result_chest_confirm'))

def test_unknown_then_complete_card_waits_without_input_until_two_new_final_frames():
    s,f,r=setup();s.scene='unknown';captures=[];capture=s.capture;deadline=s.deadline
    s.capture=lambda:(captures.append(s.scene) or capture())
    def pause():
        s.clock+=.4;s.scene='pending' if s.clock<4 else 'final'
    f.pause=pause
    assert BattleFlow(f)._arena_results(80,battle_seen=True)==0
    assert s.clock>=4 and captures[-2:]==['final','final'] and len(r)==1
    assert r[0]['label']=='settlement' and not s.calls and s.deadline==deadline

@pytest.mark.parametrize('session_end,prior_relay,limit',[(100,False,45),(100,True,30),(2,False,2)])
def test_card_cannot_renew_any_original_deadline(session_end,prior_relay,limit):
    s,f,r=setup();s.deadline=session_end
    if prior_relay:
        s.scene='relay'
        def pause():s.clock+=.4;s.scene='pending'
        f.pause=pause
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert limit<=s.clock<limit+.5 and not s.calls and not r and s.deadline==session_end

def test_card_resets_only_the_previous_unknown_interval_then_new_unknown_still_stops():
    s,f,r=setup();s.scene='unknown'
    def pause():s.clock+=.4;s.scene='pending' if s.clock<4 else 'unknown'
    f.pause=pause
    with pytest.raises(FlowStopped,match='过渡后仍未知'):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert 7<=s.clock<7.7 and not s.calls and not r

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','hud'])
def test_complete_card_cannot_waive_danger_or_returned_combat(danger):
    s,f,r=setup();s.scenes['pending'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert not s.calls and not r and s.clock==0

@pytest.mark.parametrize('prior',['chest','rank','rank_animation'])
def test_later_acknowledged_step_cannot_regress_to_pending_card(prior):
    s,f,r=setup();s.scene=prior
    if prior=='rank_animation':
        s.scenes[prior]={'arena_result_rank_animation'}
        def pause():s.clock+=.4;s.scene='pending'
        f.pause=pause
    else:
        click=s.click
        def backward(*a):value=click(*a);s.scene='pending';return value
        s.click=backward
    with pytest.raises(FlowStopped,match='退回加分动画'):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert len(s.calls)==(0 if prior=='rank_animation' else 1)
    assert not any(x['label']=='settlement' for x in r)

def test_pending_card_without_current_run_battle_proof_cannot_enter_results():
    s,f,r=setup()
    with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f)._arena_results(80)
    assert not r and not s.calls

def test_first_final_frame_followed_by_pending_card_cannot_save_receipt():
    s,f,r=setup();s.scene='final';capture=s.capture;seen=[]
    def changed():
        image=capture();seen.append(image);s.scene='pending';return image
    s.capture=changed
    with pytest.raises(FlowStopped,match='新截图已变化'):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert seen==['final','pending'] and not r and not s.calls
