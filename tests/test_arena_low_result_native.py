"""Read-only replay of actual initial-revive and non-record score frames."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

REVIVE='goal_arena_right_classic_failure.png'
FINAL='goal_arena_right_classic_observe_01.png'

def test_native_actual_low_result_and_initial_revive_complete_leaf_table(native,graph):
 def check(reco):
  rows=[]
  for filename,target in [(REVIVE,'arena_revive_wait'),(FINAL,'arena_result_classic_score')]:
   image=frame(filename)
   for name in graph['玩法_'+target]['recognition']['param']['all_of']:
    r=reco(name,image);rows.append((name,r.hit))
    print('arena-low-result-leaf',name,r.hit,r.box,r.raw_detail,flush=True)
   rows.append((target,reco('玩法_'+target,image).hit))
  assert all(hit for _,hit in rows),rows
 in_native_context(native,frame(REVIVE),check)

def test_native_actual_low_result_and_initial_revive_each_component_mask_and_wrong_page(native,graph):
 def check(reco):
  for filename,target in [(REVIVE,'arena_revive_wait'),(FINAL,'arena_result_classic_score')]:
   image=frame(filename)
   for name in graph['玩法_'+target]['recognition']['param']['all_of']:
    x,y,w,h=graph[name]['recognition']['param']['roi'];mask=image.copy();mask[y:y+h,x:x+w]=0
    assert not reco('玩法_'+target,mask).hit,name
  assert not reco('玩法_arena_result_classic_score',frame(REVIVE)).hit
  assert not reco('玩法_arena_revive_wait',frame(FINAL)).hit
  for filename in ('shop_d_dialog.png','goal_arena_hud_fixed_entry_failure.png','goal_narrow_final_result_stable.png'):
   assert not reco('玩法_arena_revive_wait',frame(filename)).hit
   assert not reco('玩法_arena_result_classic_score',frame(filename)).hit
 in_native_context(native,frame(REVIVE),check)

def test_native_actual_initial_revive_is_readonly_then_current_score_once_and_exact_fresh_confirm(native):
 from ninja_daily.combat import BattleFlow
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.callbacks import GuardedContext
 revive=frame(REVIVE);final=frame(FINAL);lobby=frame('goal_arena_hud_fixed_entry_failure.png')
 def check(reco):
  pictures=iter((revive,final,final,final,lobby));receipts=[];calls=[];ages=[]
  def dispatch(*args):calls.append(args);ages.append(time.monotonic()-f.captured_at);return True
  s=SimpleNamespace(capture=lambda:next(pictures),ready=lambda *args:None,
      deadline=time.monotonic()+20,click=dispatch,block_gestures=lambda reason:None)
  journal=SimpleNamespace(record_receipt=lambda task,image,label:(receipts.append((task,label,image)) or {'label':label}))
  ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
  f=GameplayFlow(s,ctx.run_recognition,journal=journal,pause=lambda:None)
  b=BattleFlow(f);b._arena_results(s.deadline,battle_seen=True)
  assert len(receipts)==1 and receipts[0][1]=='settlement' and not calls
  b.finish_arena_result()
  print('arena-low-result-current-full-chain','calls',calls,'ages',ages,'receipts',len(receipts),flush=True)
  assert len(calls)==1 and ages[0]<=1.7 and 895<=calls[0][0]<1175 and calls[0][1]>625
 in_native_context(native,revive,check)
