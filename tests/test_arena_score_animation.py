"""A complete classic bonus page permits only the existing result wait."""
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs
from test_arena_result_flow import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

PARTS=('arena_result_classic_title','arena_result_total','arena_result_distance',
       'arena_result_coins','arena_result_score_bonus')
CURRENT='goal_arena_small_green_failure.png'
FINAL='goal_arena_small_green_current.png'

@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']

def setup():
    s,f,r=make('bonus');s.scenes['bonus']={'arena_result_score_animation'}
    s.scenes['final']={'arena_result_classic_score','arena_settlement','arena_dismiss'}
    return s,f,r

def test_bonus_wait_needs_all_five_fields_without_weakening_final_or_actions(graph):
    assert graph['玩法_arena_result_score_bonus']['recognition']==dict(type='OCR',param=dict(
        roi=[195,285,335,55],expected=[r'^分数加成\s*[+＋]\s*[0-9]{1,12}$'],threshold=.8,model='pve_navigation'))
    assert graph['玩法_arena_result_score_animation']['recognition']==dict(type='And',param=dict(
        all_of=['玩法_'+n for n in PARTS],box_index=4))
    for name in ('arena_result_score_bonus','arena_result_score_animation'):
        n=graph['玩法_'+name];assert n['action']=={'type':'DoNothing'} and n['next']==n['on_error']==[]
    for target in ('arena_settlement','arena_dismiss'):
        assert '玩法_arena_result_score_animation' not in graph['玩法_'+target]['recognition']['param']['any_of']
    assert graph['玩法_arena_result_classic_score']['recognition']['param']['all_of']==[
        '玩法_'+n for n in ('arena_result_score_yellow','arena_result_classic_title','arena_result_total',
        'arena_result_highest','arena_result_distance','arena_result_coins','arena_result_score_button')]

def test_complete_bonus_can_last_over_three_seconds_then_two_final_frames_without_input():
    s,f,r=setup();captures=[];capture=s.capture;deadline=s.deadline
    s.capture=lambda:(captures.append(s.scene) or capture())
    def pause():
        s.clock+=.4
        if s.clock>=4:s.scene='final'
    f.pause=pause
    assert BattleFlow(f)._arena_results(80,battle_seen=True)==0
    assert s.clock>=4 and captures[-2:]==['final','final'] and len(r)==1
    assert r[0]['label']=='settlement' and not s.calls and s.deadline==deadline

@pytest.mark.parametrize('prior_relay,limit',[(False,45),(True,30)])
def test_persistent_bonus_preserves_step_and_shared_relay_limits(prior_relay,limit):
    s,f,r=setup();deadline=s.deadline
    if prior_relay:
        s.scene='relay'
        def pause():
            s.clock+=.4
            if s.clock>=2:s.scene='bonus'
        f.pause=pause
    with pytest.raises(FlowStopped,match='有界时限'):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert limit<=s.clock<limit+.5 and not s.calls and not r and s.deadline==deadline

def test_bonus_wait_obeys_original_session_deadline():
    s,f,r=setup();s.deadline=2
    with pytest.raises((FlowStopped,RuntimeError)):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert 2<=s.clock<2.5 and s.deadline==2 and not r and not s.calls

def test_bonus_ends_an_existing_unknown_interval_before_a_distinct_short_unknown():
    s,f,r=setup();s.scene='unknown'
    def pause():
        s.clock+=.4
        if s.clock<4:s.scene='bonus'
        elif s.clock<5.2:s.scene='unknown'
        else:s.scene='final'
    f.pause=pause
    assert BattleFlow(f)._arena_results(80,battle_seen=True)==0
    assert 5.2<=s.clock<5.7 and not s.calls and [x['label'] for x in r]==['settlement']

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','death','revive','card_shop','hud'])
def test_bonus_proof_does_not_waive_dialog_death_or_returned_hud(danger):
    s,f,r=setup();s.scenes['bonus'].add(danger)
    with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert s.clock==0 and not r and not s.calls

@pytest.mark.parametrize('prior',['chest','rank','rank_animation'])
def test_bonus_cannot_restart_an_earlier_stage_after_chest_or_rank(prior):
    s,f,r=setup();s.scene=prior
    if prior=='rank_animation':
        s.scenes[prior]={'arena_result_rank_animation'}
        def pause():s.clock+=.4;s.scene='bonus'
        f.pause=pause
    else:
        click=s.click
        def backward(*a):value=click(*a);s.scene='bonus';return value
        s.click=backward
    with pytest.raises(FlowStopped,match='退回加分动画'):BattleFlow(f)._arena_results(80,battle_seen=True)
    assert len(s.calls)==(0 if prior=='rank_animation' else 1)
    assert not any(x['label']=='settlement' for x in r)

def test_bonus_without_this_run_battle_proof_cannot_enter_results():
    s,f,r=setup()
    with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f)._arena_results(80)
    assert not r and not s.calls
