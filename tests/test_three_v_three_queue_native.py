"""Current red queue ribbon is read-only; no current cancel UI is assumed."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

FILE='goal_3v3_title_live_failure.png'

def leaves(graph,name):
 node=graph[name]['recognition']
 if node['type']=='And':return [leaf for child in node['param']['all_of'] for leaf in leaves(graph,child)]
 return [name]

def test_native_current_beginner_queue_complete_raw_table(native,graph):
 image=frame(FILE)
 def check(reco):
  rows=[]
  for name in leaves(graph,'玩法_3v3_queue_current_beginner'):
   r=reco(name,image);rows.append((name,r.hit));print('3v3-queue-current-leaf',name,r.hit,r.raw_detail,flush=True)
  assert all(hit for _,hit in rows),rows
  assert reco('玩法_3v3_queue_beginner',image).hit
  for name in ('3v3_queue_difficult','3v3_queue_legacy','queue_cancel'):
   r=reco('玩法_'+name,image);print('3v3-queue-current-negative',name,r.hit,r.raw_detail,flush=True)
   assert not r.hit,name
 in_native_context(native,image,check)

def test_native_current_queue_requires_each_component_and_rejects_nonqueue_pages(native,graph):
 image=frame(FILE)
 def check(reco):
  for name in leaves(graph,'玩法_3v3_queue_current_beginner'):
   x,y,w,h=graph[name]['recognition']['param']['roi'];masked=image.copy();masked[y:y+h,x:x+w]=0
   assert not reco('玩法_3v3_queue_beginner',masked).hit,name
  for filename in ('goal_3v3_title_live_queue_after.png','goal_3v3_solo_fixed_failure.png','shop_d_dialog.png','duel_hall.png'):
   assert not reco('玩法_3v3_queue_beginner',frame(filename)).hit,filename
 in_native_context(native,image,check)

def test_native_current_queue_timeout_never_clicks_red_strip_and_preserves_start(native):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.callbacks import GuardedContext
 from ninja_daily.visual_flow import FlowStopped
 image=frame(FILE)
 def check(reco):
  clock=[0.];calls=[]
  s=SimpleNamespace(capture=lambda:image,ready=lambda *args:None,deadline=100,
      click=lambda *args:calls.append(args),block_gestures=lambda reason:None)
  ctx=GuardedContext(SimpleNamespace(run_recognition=reco),s)
  def pause():clock[0]+=.4
  f=GameplayFlow(s,ctx.run_recognition,now=lambda:clock[0],pause=pause)
  f._three_v_three_queue_mode='beginner_public';f.starts=1
  start=time.monotonic()
  with pytest.raises(FlowStopped,match='匹配等待超时'):f.queue('3v3',.4)
  print('3v3-current-queue-readonly-timeout',time.monotonic()-start,clock[0],calls,flush=True)
  assert not calls and f.starts==1 and f.completed==0 and not f.evidence and s.deadline==100
 in_native_context(native,image,check)
