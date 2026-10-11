"""Actual classic-menu evidence; host capture/input are fake, not Android proof."""
import time
from types import SimpleNamespace
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_arena_entry_layout import MAP

FILE='goal_arena_hud_fixed_entry_failure.png'

def test_native_current_right_classic_leaves_and_real_action_box(native):
 image=frame(FILE)
 def check(reco):
  results={}
  for n in ('arena','classic_right_green','classic_right_text','classic_right_mode','classic_right','arena_classic'):
   start=time.monotonic();r=reco('玩法_'+n,image);results[n]=r.hit
   print('arena-entry-leaf',n,r.hit,r.box,r.raw_detail,'seconds',time.monotonic()-start,flush=True)
  assert all(results.values()),results
  box=reco('玩法_arena_classic',image).box
  assert 990<=box[0]<1138 and 584<=box[1]<669
 in_native_context(native,image,check)

def test_native_current_classic_rejects_each_missing_component_and_wrong_pages(native):
 image=frame(FILE)
 def check(reco):
  for name,roi in [('classic_right_green',[995,590,210,75]),
                   ('classic_right_text',[990,584,148,85]),('classic_right_mode',[1130,613,65,50])]:
   masked=image.copy();x,y,w,h=roi;masked[y:y+h,x:x+w]=0
   assert not reco('玩法_'+name,masked).hit,name
   assert not reco('玩法_arena_classic',masked).hit,name
  for filename in ('arena_plan_cancelled.png','duel_hall.png','shop_d_dialog.png'):
   assert not reco('玩法_classic_right',frame(filename)).hit,filename
 in_native_context(native,image,check)

@pytest.mark.parametrize('filename,positive',[
 ('expanded_arena_fix9_paused.png','pause_dialog'),
 ('expanded_closed_duels_fix10_after.png','friend_overlay'),
 ('expanded_fix10_arena_exit_dialog.png','unknown_dialog'),
 (FILE,None)])
def test_native_menu_guard_original_and_tiny_agree_on_recorded_evidence(native,filename,positive):
 image=frame(filename)
 def check(reco):
  for name,mapped in MAP.items():
   old=reco('玩法_'+name,image);new=reco('玩法_'+mapped,image)
   print('arena-menu-guard-parity',filename,name,old.hit,new.hit,flush=True)
   assert old.hit is new.hit,(filename,name,old.raw_detail,new.raw_detail)
   if name==positive:assert new.hit
 in_native_context(native,image,check)

def test_native_menu_navigation_revive_full_positive_label_stops(native):
 from PIL import Image,ImageDraw,ImageFont
 import numpy as np
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.visual_flow import FlowStopped
 page=Image.new('RGB',(1280,720),(220,210,180))
 ImageDraw.Draw(page).text((320,350),'是否复活',font=ImageFont.truetype('C:/Windows/Fonts/msyh.ttc',28),fill=(20,20,20))
 image=np.asarray(page)[:,:,::-1].copy()
 def check(reco):
  assert reco('玩法_navigation_revive',image).hit
  assert reco('玩法_pve_navigation_pve_revive',image).hit
  s=SimpleNamespace(capture=lambda:image,ready=lambda *args:None)
  f=GameplayFlow(s,reco)
  with pytest.raises(FlowStopped):f._arena_menu_call(lambda:(f.capture(),f.hit('navigation_revive')))
 in_native_context(native,image,check)

@pytest.mark.parametrize('filename',[FILE,'goal_arena_home_node_failure.png'])
def test_native_current_arena_prepare_dispatches_exact_classic_once_then_waits(native,filename):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.callbacks import GuardedContext
 image=frame(filename)
 class AfterClassic(RuntimeError):pass
 def check(reco):
  calls=[];ages=[];timings=[]
  def dispatch(x,y):calls.append((x,y));ages.append(time.monotonic()-f.captured_at);return True
  s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,click=dispatch,
      block_gestures=lambda reason:None,deadline=time.monotonic()+15)
  def recognize(n,picture):
   start=time.monotonic();r=reco(n,picture);timings.append((n,time.monotonic()-start,r.hit));return r
  ctx=GuardedContext(SimpleNamespace(run_recognition=recognize),s)
  f=GameplayFlow(s,ctx.run_recognition,pause=lambda:None)
  # Exercise the actual read-only menu wait and actual arena_prepare first act.
  f._arena_menu_call(lambda:f.wait('arena',2))
  # Stop on the first post-ACK capture, independent of the internal wait helper.
  s.capture=lambda:(_ for _ in ()).throw(AfterClassic()) if calls else image
  original=f.recognize
  with pytest.raises(AfterClassic):f.arena_prepare()
  print('arena-entry-full-path','ages',ages,'calls',calls,'timings',timings,flush=True)
  assert len(calls)==1 and ages[0]<=1.7 and 990<=calls[0][0]<=1138
  assert f.recognize is original and not f.cache and not f.details
 in_native_context(native,image,check)
