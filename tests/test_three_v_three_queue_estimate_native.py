"""Private recorded queue replay; this is not Android execution evidence."""
import time
from types import SimpleNamespace
import pytest
from test_three_v_three_queue_estimate import graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context

FILES=('goal_3v3_queue_reboot_failure.png','goal_3v3_queue_reboot_running.png')
LEAVES=('3v3_queue_red','3v3_matching_page','3v3_queue_estimate_selected_beginner',
        '3v3_queue_estimate_elapsed_text','3v3_queue_estimate_elapsed_time','3v3_queue_estimate_label')


@pytest.mark.parametrize('file',FILES)
def test_native_estimated_queue_is_recognized_by_the_bound_public_wrapper(native,file):
 image=frame(file)
 def check(reco):
  result=reco('玩法_3v3_queue_beginner',image)
  print('3v3-queue-estimate-wrapper',file,result.hit,result.raw_detail,flush=True)
  assert result.hit
  assert not reco('玩法_3v3_queue_difficult',image).hit
 in_native_context(native,image,check)


@pytest.mark.parametrize('file',FILES)
def test_native_estimated_queue_complete_leaf_table(native,file):
 image=frame(file)
 def check(reco):
  rows=[]
  for name in LEAVES:
   result=reco('玩法_'+name,image);rows.append((name,result.hit))
   print('3v3-queue-estimate-leaf',file,name,result.hit,result.raw_detail,flush=True)
  assert all(hit for _,hit in rows),rows
 in_native_context(native,image,check)


@pytest.mark.parametrize('name',LEAVES)
def test_native_estimated_queue_requires_each_recorded_field(native,graph,name):
 image=frame(FILES[0]);x,y,w,h=graph['玩法_'+name]['recognition']['param']['roi']
 image[y:y+h,x:x+w]=0
 def check(reco):
  result=reco('玩法_3v3_queue_beginner',image)
  print('3v3-queue-estimate-mask',name,result.hit,result.raw_detail,flush=True)
  assert not result.hit
 in_native_context(native,image,check)


@pytest.mark.parametrize('file',[
 'goal_3v3_title_live_queue_after.png','goal_3v3_solo_fixed_failure.png','shop_d_dialog.png','duel_hall.png'])
def test_native_estimated_queue_rejects_nonqueue_pages(native,file):
 image=frame(file)
 def check(reco):
  assert not reco('玩法_3v3_queue_estimate_beginner',image).hit
  assert not reco('玩法_3v3_queue_estimate_difficult',image).hit
 in_native_context(native,image,check)


def test_native_estimated_queue_preserves_original_current_layout(native):
 image=frame('goal_3v3_title_live_failure.png')
 def check(reco):
  assert reco('玩法_3v3_queue_current_beginner',image).hit
  assert reco('玩法_3v3_queue_beginner',image).hit
  assert not reco('玩法_3v3_queue_estimate_beginner',image).hit
 in_native_context(native,image,check)


def test_native_estimated_queue_without_x_timeout_keeps_start_and_never_touches_strip(native):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.callbacks import GuardedContext
 from ninja_daily.visual_flow import FlowStopped
 image=frame(FILES[0])
 image[670:710,1216:1254]=(0,0,255)
 def check(reco):
  clock=[0.];calls=[]
  s=SimpleNamespace(capture=lambda:image,ready=lambda *args:None,deadline=100,
      click=lambda *args:calls.append(args),swipe=lambda *args:calls.append(args),
      block_gestures=lambda reason:None)
  ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
  def pause():clock[0]+=.4
  flow=GameplayFlow(s,ctx.run_recognition,now=lambda:clock[0],pause=pause)
  flow._three_v_three_queue_mode='beginner_public';flow.starts=1
  start=time.monotonic()
  with pytest.raises(FlowStopped,match='匹配等待超时'):flow.queue('3v3',.4)
  print('3v3-queue-estimate-readonly-timeout',time.monotonic()-start,clock[0],calls,flush=True)
  assert not calls and flow.starts==1 and flow.completed==0 and not flow.evidence and s.deadline==100
 in_native_context(native,image,check)
