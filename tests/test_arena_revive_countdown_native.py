"""Real 1/5 countdown pixels; host replay does not prove Android execution."""
import time
from types import SimpleNamespace
import pytest
from test_arena_revive_countdown import graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context

ONE='goal_arena_loading_45_failure.png'
FIVE='goal_arena_right_classic_failure.png'
FINAL='goal_arena_right_classic_observe_01.png'


@pytest.mark.parametrize('file,digit',[(ONE,'1'),(FIVE,'5')])
def test_native_actual_countdown_one_and_five_keep_the_full_wait_proof(native,file,digit):
 image=frame(file)
 def check(reco):
  result=reco('玩法_arena_revive_countdown',image)
  print('arena-countdown-only-rec',file,result.hit,result.raw_detail,flush=True)
  assert result.hit and [r.text for r in result.filtered_results]==[digit]
  assert reco('玩法_arena_revive_wait',image).hit
 in_native_context(native,image,check)


@pytest.mark.parametrize('missing',['blank','countdown'])
def test_native_blank_stops_but_missing_countdown_keeps_complete_static_wait(native,missing):
 image=frame(ONE)
 if missing=='blank':image[:]=0
 else:image[95:185,595:690]=0
 def check(reco):
  assert not reco('玩法_arena_revive_countdown',image).hit
  assert reco('玩法_arena_revive_wait',image).hit is (missing=='countdown')
 in_native_context(native,image,check)


@pytest.mark.parametrize('file',[FINAL,'shop_d_dialog.png','goal_arena_hud_fixed_entry_failure.png'])
def test_native_countdown_wait_rejects_score_shop_and_arena_lobby(native,file):
 image=frame(file)
 def check(reco):assert not reco('玩法_arena_revive_wait',image).hit
 in_native_context(native,image,check)


def test_native_countdown_one_waits_without_actions_then_saves_one_final_score(native):
 from ninja_daily.combat import BattleFlow
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.callbacks import GuardedContext
 image=frame(ONE);final=frame(FINAL)
 def check(reco):
  pictures=iter((image,final,final));receipts=[];calls=[]
  deadline=time.monotonic()+15
  s=SimpleNamespace(capture=lambda:next(pictures),ready=lambda *args:None,deadline=deadline,
      click=lambda *args:calls.append(args),swipe=lambda *args:calls.append(args),
      block_gestures=lambda reason:None)
  journal=SimpleNamespace(record_receipt=lambda task,picture,label:(receipts.append((task,label)) or {'label':label}))
  ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
  flow=GameplayFlow(s,ctx.run_recognition,journal=journal,pause=lambda:None)
  flow.starts=1
  BattleFlow(flow)._arena_results(s.deadline,battle_seen=True)
  print('arena-countdown-one-readonly',calls,receipts,flush=True)
  assert calls==[] and receipts==[('arena','settlement')]
  assert flow.starts==1 and flow.completed==0 and s.deadline==deadline
 in_native_context(native,image,check)
