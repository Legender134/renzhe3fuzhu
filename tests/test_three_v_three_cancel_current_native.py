"""Recorded queue pixels; cancel ACK/solo transition are host fakes."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import graph,native,base_native
from test_gameplay_visuals import frame,in_native_context

POSITIVES=('goal_3v3_estimate_failure.png','goal_3v3_estimate_running.png',
           'goal_3v3_queue_reboot_failure.png')
TARGET='玩法_3v3_queue_cancel_estimate_beginner'
SOLO='goal_3v3_return_team_research.png'


@pytest.mark.parametrize('file',POSITIVES)
def test_native_current_cancel_requires_full_queue_and_returns_only_the_small_x_box(native,file):
 image=frame(file)
 def check(reco):
  for name in ('玩法_3v3_queue_cancel_red','玩法_3v3_queue_cancel_x',TARGET):
   result=reco(name,image)
   print('3v3-current-cancel',file,name,result.hit,result.raw_detail,flush=True)
   assert result.hit
  box=list(reco(TARGET,image).box)
  assert box==list(reco('玩法_3v3_queue_cancel_x',image).box)
  assert 1210<=box[0]<=1240 and 665<=box[1]<=700 and box[2]<=45 and box[3]<=45
  assert not reco('玩法_3v3_queue_cancel_estimate_difficult',image).hit
 in_native_context(native,image,check)


@pytest.mark.parametrize('leaf',['3v3_queue_red','3v3_matching_page','3v3_queue_estimate_selected_beginner',
 '3v3_queue_estimate_elapsed_text','3v3_queue_estimate_elapsed_time','3v3_queue_estimate_label',
 '3v3_queue_cancel_red','3v3_queue_cancel_x'])
def test_native_each_current_cancel_field_is_required(native,graph,leaf):
 image=frame(POSITIVES[0]);x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
 image[y:y+h,x:x+w]=(0,0,255) if leaf=='3v3_queue_cancel_x' else 0
 def check(reco):assert not reco(TARGET,image).hit
 in_native_context(native,image,check)


@pytest.mark.parametrize('file',['goal_3v3_estimate_timeout_now.png','goal_3v3_solo_fixed_failure.png',SOLO,
 'goal_3v3_title_live_queue_after.png','shop_d_dialog.png','prepare_live.png','duel_hall.png'])
def test_native_cooldown_solo_arrival_dialog_and_battle_pages_cannot_cancel(native,file):
 image=frame(file)
 def check(reco):
  assert not reco(TARGET,image).hit
  assert not reco('玩法_3v3_queue_cancel_estimate_difficult',image).hit
 in_native_context(native,image,check)


def test_native_only_x_on_a_red_tile_never_authorizes_current_cancel(native):
 image=frame(POSITIVES[0]);image[:660]=0;image[660:,:1200]=0
 def check(reco):assert not reco(TARGET,image).hit
 in_native_context(native,image,check)


def test_native_actual_current_cancel_fresh_act_is_one_x_ack_then_verified_solo(native):
 from ninja_daily.callbacks import GuardedContext
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.visual_flow import FlowStopped
 files=[POSITIVES[0],SOLO,'goal_3v3_team_exit_first_research.png',
  'goal_3v3_team_exit_lobby_stable.png','goal_3v3_team_leave_confirmation_research.png',
  'goal_3v3_team_left_home_research.png','goal_3v3_team_exit_final_home.png']
 pictures=[frame(file) for file in files];queue=pictures[0]
 def check(reco):
  calls=[];ages=[];rows=[];state=[0];counts={};deadline=time.monotonic()+15
  def measured(name,image):
   start=time.monotonic();result=reco(name,image)
   rows.append(dict(frame=state[0],name=name,hit=result.hit,seconds=round(time.monotonic()-start,6),
       age=round(time.monotonic()-flow.captured_at,6),box=list(result.box) if result.box else None,
       raw=repr(result.raw_detail)))
   return result
  def click(x,y):
   calls.append((state[0],x,y));ages.append(time.monotonic()-flow.captured_at)
   if state[0]==0:assert 1210<=x<=1260 and 665<=y<=715
   state[0]={0:1,1:2,3:4,4:5,5:6}[state[0]];return True
  def capture():
   counts[state[0]]=counts.get(state[0],0)+1
   if state[0]==2 and counts[2]>1:state[0]=3
   return pictures[state[0]]
  session=SimpleNamespace(capture=capture,ready=lambda *args:None,
      deadline=deadline,click=click,swipe=lambda *args:pytest.fail('cancel must not swipe'),block_gestures=lambda reason:None)
  context=GuardedContext(SimpleNamespace(run_recognition=measured),session)
  flow=GameplayFlow(session,context.run_recognition,pause=lambda:None)
  flow.starts=1;flow._three_v_three_queue_mode='beginner_public'
  start=time.monotonic()
  try:
   with pytest.raises(FlowStopped,match='已取消'):flow.queue('3v3',.01)
  finally:
   print('3v3-current-cancel-fresh',dict(seconds=time.monotonic()-start,calls=calls,ages=ages,final_frame=state[0],rows=rows),flush=True)
  assert [call[0] for call in calls]==[0,1,3,4,5] and max(ages)<=1.7 and state[0]==6
  assert not flow.three_v_three_team_known and not flow.three_v_three_return_safe
  assert not getattr(flow,'_three_v_three_cancel_return',False)
  assert flow.starts==1 and flow.completed==0 and not flow.evidence and session.deadline==deadline
 in_native_context(native,queue,check)
