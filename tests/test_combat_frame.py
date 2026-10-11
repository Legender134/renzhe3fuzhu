"""Single-use fresh battle frames and native failure/deadline boundaries."""
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_gameplay_visuals import native,frame,in_native_context

def test_black_capture_is_replaced_before_any_recognition_or_gesture():
 import numpy as np
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='run'
 blank=np.zeros((720,1280,3),np.uint8);capture=s.capture;calls=[]
 def take():
  calls.append(True)
  return blank if len(calls)==1 else capture()
 s.capture=take;f.cache={'jump':[1,2,3,4]}
 assert f.capture()=='run'
 assert len(calls)==2 and not f.cache and not s.calls
 assert f.captured_at==s.clock and not f.frame_consumed

def test_repeated_black_captures_stop_boundedly_and_preserve_diagnostic():
 import numpy as np
 from test_duel_modes import make
 s,f,p,j,l=make();blank=np.zeros((720,1280,3),np.uint8);calls=[]
 def take():calls.append(True);return blank
 s.capture=take
 with pytest.raises(FlowStopped,match='空白'):f.capture()
 assert len(calls)==3 and f.image is blank and f.frame_consumed
 assert not s.calls and not j.receipts and s.clock<2

def test_black_capture_retry_checks_cancellation_before_next_capture():
 import numpy as np
 from test_duel_modes import make
 s,f,p,j,l=make();calls=[]
 def take():calls.append(True);return np.zeros((720,1280,3),np.uint8)
 s.capture=take
 def stop():s.cancel=True
 f.pause=stop
 with pytest.raises(RuntimeError,match='停止'):f.capture()
 assert len(calls)==1 and not s.calls and f.frame_consumed

def test_dark_nonblank_frame_is_not_silently_skipped():
 import numpy as np
 from test_duel_modes import make
 s,f,p,j,l=make();img=np.zeros((720,1280,3),np.uint8);img[0,0,0]=1;calls=[]
 def take():calls.append(True);return img
 s.capture=take
 assert f.capture() is img and len(calls)==1

def test_classifier_and_new_action_frame_both_obey_battle_deadline():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 for delay_at in ('loop','target'):
  s,f,p,j,l=make();s.scene='run';original=f.recognize;captures=0
  capture=s.capture
  def take():
   nonlocal captures
   captures+=1;return capture()
  def recognize(name,image):
   if delay_at=='loop' and captures==1:s.clock+=.11
   if delay_at=='target' and name in ('玩法_jump','玩法_arena_jump_ready'):s.clock+=1.1
   return original(name,image)
  s.capture=take;f.recognize=recognize
  with pytest.raises(FlowStopped,match='有界时长'):BattleFlow(f).run('arena',seconds=1)
  assert not s.calls and not j.receipts and not f.battle_active

def test_native_failure_never_silently_clears_a_battle_guard():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';original=f.recognize
 f.recognize=lambda name,image:None if name in ('玩法_pause_dialog','玩法_pve_navigation_pause_dialog') else original(name,image)
 with pytest.raises(FlowStopped,match='未能执行'):BattleFlow(f).run('arena')
 assert not s.calls and not j.receipts

def test_combat_consumes_one_new_fully_classified_frame_for_each_action():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';count=0;capture=s.capture
 def take():
  nonlocal count
  count+=1;return capture()
 s.capture=take;BattleFlow(f).run('arena')
 # One combat capture, one result classification, then two locked result proofs.
 assert count==4 and s.calls==[('run','jump')] and len(j.receipts)==1

def test_current_frame_commit_is_one_use_and_never_accepts_a_resource_target():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';b=BattleFlow(f);f.capture()
 assert b.priority('arena')=='combat'
 token=f.frame_epoch
 with pytest.raises(FlowStopped):f._act_battle_frame('arena_start',token,lambda:'combat')
 assert not s.calls
 assert f._act_battle_frame('jump',token,lambda:b.priority('arena'))
 with pytest.raises(FlowStopped):f._act_battle_frame('jump',token,lambda:'combat')
 assert s.calls==[('run','jump')]

@pytest.mark.parametrize('state',['blocked','settlement','relay','death','shop','transient','unknown'])
def test_current_frame_commit_requires_full_combat_priority(state):
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='run';f.capture();f.battle_active=True
 assert f._act_battle_frame('jump',f.frame_epoch,lambda:state) is False
 assert not s.calls

def test_last_bridge_readiness_check_cannot_cross_the_battle_deadline():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';original=s.ready
 def ready(gesture=False):
  original(gesture)
  if gesture:s.clock=1.1
 s.ready=ready
 with pytest.raises(FlowStopped,match='有界时长'):BattleFlow(f).run('arena',seconds=1)
 assert not s.calls and not j.receipts

def test_expired_frame_and_previous_epoch_never_dispatch():
 from test_duel_modes import make
 from ninja_daily.combat import BattleFlow
 from ninja_daily.visual_flow import StalePreAction
 s,f,p,j,l=make();s.scene='run';b=BattleFlow(f);f.capture();old=f.frame_epoch
 f.capture();b.priority('arena')
 with pytest.raises(FlowStopped):f._act_battle_frame('jump',old,lambda:'combat')
 s.clock=1.75
 with pytest.raises(StalePreAction):f._act_battle_frame('jump',f.frame_epoch,lambda:'combat')
 assert not s.calls

@pytest.mark.parametrize('file,target',[
 ('prepare_live.png','jump'),('expanded_fix15_battle.png','jump'),
 ('../daily-core-device/skill-contract-1788692311/frame-048.png','ultimate'),
])
def test_native_single_frame_classify_control_and_commit_stays_fresh(native,file,target):
 import time
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.combat import BattleFlow
 img=frame(file);calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 def check(reco):
  f=PveFlow(Session(),reco,pause=lambda:None);b=BattleFlow(f)
  classify=lambda:b.priority('weekly_prepare',('prepare_intro',))
  f.capture();assert classify()=='combat'
  started=time.monotonic();f.capture();assert classify()=='combat'
  assert f.hit(target)
  assert f._act_battle_frame(target,f.frame_epoch,classify)
  assert time.monotonic()-started<1.7
 in_native_context(native,img,check)
 assert len(calls)==1

def test_native_result_save_recaptures_the_actual_black_buffer(native):
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Journal
 blank=frame('goal_settlement_diagnostic.png');result=frame('goal_family_result_live.png')
 assert not blank.any()
 frames=iter((blank,result));calls=[];j=Journal()
 class Session:
  def ready(self,*a):pass
  def capture(self):calls.append(True);return next(frames)
 def check(reco):
  f=PveFlow(Session(),reco,journal=j,pause=lambda:None)
  f.save('weekly_prepare','weekly_prepare_settlement')
  assert f.number('prepare_contribution')==11
 in_native_context(native,result,check)
 assert len(calls)==2 and len(j.receipts)==1 and j.receipts[0]['image'] is result
