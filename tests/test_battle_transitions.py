"""Current black loading and relay timeout: recognition never grants a tap."""
import pytest
from test_gameplay_visuals import native,frame,in_native_context
from test_duel_modes import make
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import FlowStopped

@pytest.mark.parametrize('file,loading,relay',[
 ('expanded_fix16_after_result.png',True,False),
 ('expanded_fix15_battle.png',False,False),
 ('expanded_fix15_battle_now.png',False,True),
 ('expanded_fix15_settlement_now.png',False,False),
 ('expanded_arena_fix9_paused.png',False,False),
 ('shop_d_dialog.png',False,False),
])
def test_recorded_loading_and_relay(native,file,loading,relay):
 img=frame(file)
 def check(reco):
  assert reco('玩法_loading_black',img).hit==loading
  assert reco('玩法_relay_selector',img).hit==relay
 in_native_context(native,img,check)

def test_black_loading_allows_only_small_top_overlay_and_spinner(native):
 img=frame('expanded_fix16_after_result.png');img[0:100,485:800]=150
 assert in_native_context(native,img,lambda r:r('玩法_loading_black',img).hit)
 for x,y in [(0,0),(840,0),(500,300)]:
  changed=img.copy();changed[y:y+60,x:x+120]=120
  assert not in_native_context(native,changed,lambda r:r('玩法_loading_black',changed).hit)

def test_relay_needs_both_labels_and_stops_fresh_combat(native):
 from ninja_daily.pve_modes import PveFlow
 img=frame('expanded_fix15_battle_now.png');calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 def check(reco):
  f=PveFlow(Session(),reco,pause=lambda:None)
  assert f.act('jump',('hud',),combat=True,priority_guard=(lambda:BattleFlow(f).priority('weekly_prepare'),'combat')) is False
  assert f.navigation_blocked()
 in_native_context(native,img,check)
 assert calls==[]
 for x,y,w,h in [(490,35,300,65),(535,100,225,45)]:
  masked=img.copy();masked[y:y+h,x:x+w]=0
  assert not in_native_context(native,masked,lambda r:r('玩法_relay_selector',masked).hit)

def test_actual_bottom_loading_text(native):
 img=frame('expanded_fix16_loading.png')
 assert in_native_context(native,img,lambda r:r('玩法_loading',img).hit)
 img[660:720,1120:1280]=0
 assert not in_native_context(native,img,lambda r:r('玩法_loading_bottom_text',img).hit)

def test_current_pve_combat_full_fresh_path_uses_light_stop_model(native):
 from ninja_daily.pve_modes import PveFlow
 img=frame('expanded_fix15_battle.png');calls=[];nodes=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 def check(reco):
  def record(name,image):nodes.append(name);return reco(name,image)
  f=PveFlow(Session(),record,pause=lambda:None)
  # Production navigation warms the selected stop model before battle entry.
  f.capture();f.navigation_blocked();nodes.clear()
  assert f.act('jump',('hud',),combat=True,priority_guard=(lambda:BattleFlow(f).priority('weekly_prepare'),'combat'))
 in_native_context(native,img,check)
 assert len(calls)==1
 assert all('玩法_pve_navigation_'+n in nodes for n in ('friend_overlay','pause_dialog','unknown_dialog','pve_revive'))
 assert not any('玩法_'+n in nodes for n in ('friend_overlay','pause_dialog','unknown_dialog','pve_revive'))

def test_known_loading_can_exceed_initial_unknown_grace_without_clicks():
 s,f,p,j,l=make();s.scene='loading';s.scenes['loading']={'loading'};old=s.pause
 def pause():
  old()
  if s.scene=='loading' and s.clock>20:s.scene='run'
 s.pause=pause;f.pause=pause
 BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and j.receipts

def test_loading_is_followed_by_a_separate_readonly_entry_grace():
 s,f,p,j,l=make();s.scene='loading';s.scenes['loading']={'loading'};s.scenes['entry']=set();old=f.pause
 def pause():
  old()
  if s.scene=='entry' and s.clock>=24:s.scene='run'
  elif s.scene=='loading' and s.clock>=20:s.scene='entry'
 f.pause=pause
 BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and len(j.receipts)==1 and s.clock>=24

@pytest.mark.parametrize('seconds',[28,60])
def test_entry_after_loading_still_has_local_and_total_deadlines(seconds):
 s,f,p,j,l=make();s.scene='loading';s.scenes['loading']={'loading'};s.scenes['entry']=set();old=f.pause
 def pause():
  old()
  if s.clock>=20:s.scene='entry'
 f.pause=pause
 with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=seconds)
 assert 20<s.clock<=min(seconds+.5,35.5) and not s.calls and not j.receipts

def test_loading_after_combat_does_not_grant_unknown_entry_grace():
 s,f,p,j,l=make();s.scene='run';s.transitions[('run','jump')]='loading'
 s.scenes['loading']={'loading'};s.scenes['entry']=set();old=f.pause
 def pause():
  old()
  if s.clock>=2:s.scene='entry'
 f.pause=pause
 with pytest.raises(FlowStopped,match='未知'):BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and 8<=s.clock<8.5 and not j.receipts

@pytest.mark.parametrize('pve',[False,True])
def test_disappearing_combat_button_replans_without_tapping_old_target(pve):
 if pve:
  from test_pve_modes import make as make_pve
  s,f,p,j,*_=make_pve();task='bounty';score='reward'
 else:s,f,p,j,l=make();task='arena';score='score'
 fallback='slide' if pve else 'weapon_left'
 s.scene='run';s.scenes['changed']={'hud',fallback}
 s.transitions[('run','jump')]='run'
 s.transitions[('changed',fallback)]=score;capture=s.capture;count=0
 def next_frame():
  nonlocal count
  count+=1
  if count==2:s.scene='changed'
  return capture()
 s.capture=next_frame
 BattleFlow(f).run(task,seconds=60)
 assert s.calls==[('run','jump'),('changed',fallback)] and len(j.receipts)==1
 assert f.evidence[0]['attempts']=={'jump':1,fallback:1}

def test_disappearing_combat_button_never_reuses_old_hud_or_ignores_pause():
 s,f,p,j,l=make();s.scene='run';s.scenes['changed']={'hud','slide'}
 s.transitions[('run','jump')]='run'
 s.scenes['paused']={'hud','slide','pause_dialog'};capture=s.capture;count=0
 def next_frame():
  nonlocal count
  count+=1
  if count==2:s.scene='paused'
  return capture()
 s.capture=next_frame
 with pytest.raises(FlowStopped):BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and not j.receipts

@pytest.mark.parametrize('always_stale',[False,True])
def test_combat_analysis_expiry_replans_fresh_with_a_three_attempt_limit(always_stale):
 s,f,p,j,l=make();s.scene='run';original=s.ready;checks=0;captures=0;capture=s.capture
 def ready(gesture=False):
  nonlocal checks
  original(gesture)
  if gesture:
   checks+=1
   if always_stale or checks==1:s.clock+=1.75
 def fresh_capture():
  nonlocal captures
  captures+=1
  return capture()
 s.ready=ready;s.capture=fresh_capture
 if always_stale:
  with pytest.raises(FlowStopped,match='截图已过期'):BattleFlow(f).run('arena',seconds=60)
  assert checks==3 and not s.calls and not j.receipts and s.clock<7
 else:
  BattleFlow(f).run('arena',seconds=60)
  # The locked arena result helper independently checks two terminal frames.
  assert s.calls==[('run','jump')] and len(j.receipts)==1 and captures==5

def test_combat_bridge_expiry_is_not_a_local_analysis_retry():
 s,f,p,j,l=make();s.scene='run';original=s.ready;checks=0
 def ready(gesture=False):
  nonlocal checks
  if gesture:
   checks+=1
   raise RuntimeError('桥接截图已过期')
  original(gesture)
 s.ready=ready
 with pytest.raises(RuntimeError,match='桥接'):BattleFlow(f).run('arena',seconds=60)
 assert checks==1 and not s.calls and not j.receipts

def test_combat_stale_window_expiring_before_next_action_forbids_gesture():
 s,f,p,j,l=make();s.scene='run';original=s.ready;checks=0
 def ready(gesture=False):
  nonlocal checks
  original(gesture)
  if gesture:
   checks+=1
   if checks==1:s.clock+=1.75
 s.ready=ready
 f.pause=lambda:setattr(s,'clock',s.clock+7)
 with pytest.raises(FlowStopped,match='截图'):BattleFlow(f).run('arena',seconds=60)
 assert checks==1 and not s.calls and not j.receipts

def test_family_relay_times_out_naturally_then_saves_actual_settlement():
 s,f,p,j,l=make('weekly_prepare');s.scene='run'
 s.transitions[('run','jump')]='relay';s.scenes['relay']={'relay_selector','hud','jump','death','revive'}
 old=f.pause
 def pause():
  old()
  if s.scene=='relay' and s.clock>10:s.scene='score'
 f.pause=pause
 BattleFlow(f).run('weekly_prepare',seconds=60)
 assert s.calls==[('run','jump')] and len(j.receipts)==1

def test_family_relay_exit_animation_waits_readonly_for_actual_settlement():
 s,f,p,j,l=make('weekly_prepare');s.scene='run';s.transitions[('run','jump')]='relay'
 s.scenes['relay']={'relay_selector'};s.scenes['exit']=set();old=f.pause
 def pause():
  old()
  if s.scene=='exit' and s.clock>4:s.scene='score'
  elif s.scene=='relay' and s.clock>2:s.scene='exit'
 f.pause=pause
 BattleFlow(f).run('weekly_prepare',seconds=60)
 assert s.calls==[('run','jump')] and len(j.receipts)==1

def test_family_relay_exit_animation_has_three_second_local_limit():
 s,f,p,j,l=make('weekly_prepare');s.scene='run';s.transitions[('run','jump')]='relay'
 s.scenes['relay']={'relay_selector'};s.scenes['exit']=set();old=f.pause
 def pause():
  old()
  if s.scene=='relay' and s.clock>2:s.scene='exit'
 f.pause=pause
 with pytest.raises(FlowStopped):BattleFlow(f).run('weekly_prepare',seconds=60)
 assert 5<=s.clock<6 and s.calls==[('run','jump')] and not j.receipts

@pytest.mark.parametrize('case',['timeout','no_prior_battle','other_task','unknown_after_relay','combat_after_relay','hazard'])
def test_relay_never_authorizes_control_or_unproven_completion(case):
 s,f,p,j,l=make();s.scene='run';s.transitions[('run','jump')]='relay'
 s.scenes['relay']={'relay_selector','hud','jump'};task='weekly_prepare'
 if case=='no_prior_battle':s.scene='relay'
 if case=='other_task':task='arena'
 if case=='hazard':s.scenes['relay'].add('unknown_dialog')
 if case in ('unknown_after_relay','combat_after_relay'):
  old=f.pause
  def pause():
   old()
   if s.clock>2:s.scene='unknown'
  f.pause=pause;s.scenes['unknown']={'hud','jump'} if case=='combat_after_relay' else set()
 with pytest.raises(FlowStopped):BattleFlow(f).run(task,seconds=60)
 assert not any(scene=='relay' for scene,_ in s.calls) and not j.receipts
 assert s.clock<31
