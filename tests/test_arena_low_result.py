"""Observed initial-ninja revival timeout and a non-record classic score."""
import pytest
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped
from test_arena_result_flow import make
from test_arena_entry_layout import SOURCE
from gameplay_graphs import gameplay_graphs

def setup():
 s,f,r=make('revive_wait')
 s.scenes['revive_wait']={'arena_revive_wait','revive'}
 s.scenes['final']={'arena_result_classic_score','arena_settlement','arena_dismiss'}
 return s,f,r

def test_complete_initial_revive_wait_is_readonly_then_one_low_score_receipt():
 s,f,r=setup()
 def pause():
  s.clock+=.4
  if s.clock>=4 and s.scene=='revive_wait':s.scene='final'
 f.pause=pause
 BattleFlow(f)._arena_results(60,battle_seen=True)
 assert not s.calls and [x['label'] for x in r]==['settlement']
 BattleFlow(f).finish_arena_result()
 assert s.calls==[('final','arena_dismiss')] and len(r)==1 and s.scene=='lobby'

def test_initial_revive_wait_is_recognized_only_for_arena_and_never_receipts_without_hud():
 s,f,r=setup();f.capture()
 assert BattleFlow(f).priority('arena')=='arena_revive_wait'
 assert BattleFlow(f).priority('narrow')=='blocked'
 with pytest.raises(FlowStopped,match='本局战斗'):BattleFlow(f)._arena_results(60)
 assert not r and not s.calls

@pytest.mark.parametrize('danger',['pause_dialog','unknown_dialog','friend_overlay','card_shop'])
def test_complete_initial_revive_page_does_not_waive_other_dangers(danger):
 s,f,r=setup();s.scenes['revive_wait'].add(danger)
 with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(60,battle_seen=True)
 assert not r and not s.calls

@pytest.mark.parametrize('complete',[False,True])
def test_unknown_revive_stops_and_complete_revive_has_one_fixed_thirty_second_wait(complete):
 s,f,r=setup()
 if not complete:s.scenes['revive_wait'].remove('arena_revive_wait')
 with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
 assert (30<=s.clock<30.5) if complete else s.clock==0
 assert not r and not s.calls

def test_selector_to_initial_revive_does_not_restart_shared_relay_deadline():
 s,f,r=setup();s.scene='relay'
 def pause():
  s.clock+=.4
  if s.clock>=20:s.scene='revive_wait'
 f.pause=pause
 with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(80,battle_seen=True)
 assert 30<=s.clock<30.5 and not r and not s.calls

def test_initial_revive_wait_cannot_resume_controls_or_accept_final_with_revive():
 s,f,r=setup();s.scene='final';s.scenes['final'].add('revive')
 with pytest.raises(FlowStopped):BattleFlow(f)._arena_results(60,battle_seen=True)
 assert not s.calls and not r

def test_actual_battle_loop_ack_then_initial_revive_reaches_one_low_final_without_more_controls():
 s,f,r=setup();s.scene='combat';click=s.click
 def dispatch(x,y):
  result=click(x,y)
  if s.calls[-1][1]=='jump':s.scene='revive_wait'
  return result
 s.click=dispatch
 def pause():
  s.clock+=.4
  if s.clock>=2 and s.scene=='revive_wait':s.scene='final'
 f.pause=pause
 BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('combat','jump')] and len(r)==1 and r[0]['label']=='settlement'

def test_suspended_controls_new_revive_state_only_waits_and_saves_low_result():
 s,f,r=setup();b=BattleFlow(f)
 def pause():
  s.clock+=.4
  if s.clock>=2:s.scene='final'
 f.pause=pause
 b._readonly_settlement('arena',80,lambda:b.priority('arena'),{'jump':1},3,'stale',battle_seen=True)
 assert not s.calls and len(r)==1 and r[0]['label']=='settlement'
 suspension=next(e for e in f.evidence if e.get('kind')=='controls_suspended')
 assert suspension['actions_after_suspend']==0 and suspension['settlement_confirmed']

def test_low_score_requires_complete_classic_title_and_all_original_final_fields():
 g=gameplay_graphs(SOURCE)['扩展玩法']
 p=lambda n:g['玩法_'+n]['recognition']['param']
 assert p('arena_result_classic_score')==dict(all_of=['玩法_'+n for n in (
  'arena_result_score_yellow','arena_result_classic_title','arena_result_total','arena_result_highest',
  'arena_result_distance','arena_result_coins','arena_result_score_button')],box_index=6)
 assert p('arena_result_classic_title')['expected']==['^经典模式$']
 assert p('arena_result_classic_title')['threshold']==.8
 assert p('arena_revive_wait')['all_of']==['玩法_'+n for n in (
  'arena_revive_green','arena_revive_title','arena_revive_button','arena_revive_skip')]
 assert g['玩法_arena_revive_wait']['action']=={'type':'DoNothing'}
 assert '玩法_arena_result_classic_score' in p('arena_settlement')['any_of']
