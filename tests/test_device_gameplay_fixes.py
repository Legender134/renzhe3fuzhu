from types import SimpleNamespace
import pytest

def test_duel_return_waits_for_home_instead_of_repeating_back_on_departing_hall():
 from test_duel_modes import make
 s,f,p,j,l=make('narrow');s.scene='duel';capture=s.capture;remaining=3
 def delayed():
  nonlocal remaining
  if s.calls and remaining:
   remaining-=1;return 'duel'
  return capture()
 s.capture=delayed
 f.home('narrow')
 assert s.calls==[('duel','back')] and f.image=='home'

@pytest.mark.parametrize('hazard',[None,'friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_duel_return_does_not_repeat_back_when_home_never_arrives_or_overlay_appears(hazard):
 from test_duel_modes import make
 s,f,p,j,l=make('narrow');s.scene='duel';capture=s.capture
 s.scenes['blocked']={'duel',hazard} if hazard else {'duel'}
 s.capture=lambda:'blocked' if s.calls else capture()
 with pytest.raises(Exception,match='等待|弹窗|邀请'):f.home('narrow')
 assert s.calls==[('duel','back')] and s.clock<=8.8

@pytest.mark.parametrize('value',[None,SimpleNamespace(),SimpleNamespace(hit=None),SimpleNamespace(hit='false')])
@pytest.mark.parametrize('method',['act','wait'])
def test_missing_native_guard_result_prevents_navigation(value,method):
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family'}}
 def recognize(name,image):
  return value if name=='玩法_pve_navigation_guard' else s.recognize(name,image)
 f=PveFlow(s,recognize,pause=lambda:None,now=lambda:s.clock)
 with pytest.raises(Exception,match='弹窗'):getattr(f,method)('home_family')
 assert s.calls==[]

def test_readonly_wait_loads_navigation_model_before_fresh_action():
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family'},'family':{'family_home'}}
 s.transitions={('home','home_family'):'family'};loaded=False
 def recognize(name,image):
  nonlocal loaded
  if name=='玩法_pve_navigation_guard' and not loaded:
   loaded=True;s.clock+=2  # Cold model setup must not age the later action frame.
  return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=lambda:None,now=lambda:s.clock)
 f.wait('home');f.act('home_family')
 assert s.calls==[('home','home_family')]

@pytest.mark.parametrize('slow_attempts',[1,2,3])
def test_pve_slow_pre_action_frame_is_discarded_before_any_click(slow_attempts):
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family'},'family':{'family_home'}}
 s.transitions={('home','home_family'):'family'};scans=[]
 def recognize(name,image):
  if name=='玩法_pve_navigation_guard':
   scans.append(image)
   s.clock+=1.8 if len(scans)<=slow_attempts else .1
  return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=s.pause,now=lambda:s.clock)
 if slow_attempts==3:
  with pytest.raises(RuntimeError,match='过期'):f.act('home_family')
  assert not s.calls
 else:
  assert f.act('home_family') and s.calls==[('home','home_family')]
 assert len(scans)==min(3,slow_attempts+1)

@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','pve_revive'])
def test_pve_stale_retry_rechecks_new_overlay_before_action(hazard):
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family'},'blocked':{'home','home_family',hazard}};scans=[]
 def recognize(name,image):
  if name=='玩法_pve_navigation_guard':
   scans.append(image)
   if len(scans)==1:s.clock+=1.8;s.scene='blocked'
  return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=s.pause,now=lambda:s.clock)
 with pytest.raises(Exception,match='弹窗|邀请'):f.act('home_family')
 assert scans==['home','blocked'] and not s.calls

@pytest.mark.parametrize('mode',['combat','reserve','cancel','uncertain'])
def test_pve_stale_retry_does_not_repeat_combat_reservation_or_failed_gesture(mode):
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family','hud'}};scans=[];reserved=[];clicks=[]
 def recognize(name,image):
  scans.append(name)
  if name=='玩法_home_family':
   if mode in ('combat','reserve'):s.clock+=1.8
   if mode=='cancel':s.cancel=True;s.clock+=1.8
  return s.recognize(name,image)
 def click(*args):clicks.append(args);return False
 s.click=click
 f=PveFlow(s,recognize,pause=s.pause,now=lambda:s.clock)
 kwargs={'combat':True} if mode=='combat' else {'reserve':lambda:reserved.append(True)} if mode=='reserve' else {}
 with pytest.raises(RuntimeError):f.act('home_family',**kwargs)
 assert scans.count('玩法_home_family')==1 and not reserved
 assert len(clicks)==(1 if mode=='uncertain' else 0)

@pytest.mark.parametrize('pre_action',[False,True])
def test_freshness_includes_time_spent_in_bridge_readiness(pre_action):
 from ninja_daily.visual_flow import GuardedVisualFlow,StalePreAction
 from test_pve_modes import Session
 s=Session();s.clock=1.69;original=s.ready
 def ready(gesture=False):
  original(gesture)
  if gesture:s.clock+=.06
 s.ready=ready
 f=GuardedVisualFlow(s,lambda *_:None,now=lambda:s.clock);f.captured_at=0
 with pytest.raises(RuntimeError,match='过期') as error:f.fresh_ready(pre_action=pre_action)
 assert isinstance(error.value,StalePreAction)==pre_action

def test_combat_target_implications_are_native_conjunctions_not_bare_coordinates():
 import json
 from pathlib import Path
 from ninja_daily.pve_modes import COMBAT_HUD_TARGETS
 graph=json.loads(Path('vendor/mr3a/resource/pipeline/扩展玩法.json').read_text('utf8'))
 branches=set(graph['玩法_hud']['recognition']['param']['any_of'])|{'玩法_hud'}
 for name in COMBAT_HUD_TARGETS:
  proof=graph['玩法_'+name]['recognition']
  assert proof['type']=='And' and branches.intersection(proof['param']['all_of']),name

@pytest.mark.parametrize('state',['bounty_settlement','death','relay_selector','pve_revive','pause_dialog','unknown_dialog','friend_overlay','card_shop','loading'])
def test_preproved_control_never_bypasses_fresh_priority_states(state):
 from test_pve_modes import make
 from ninja_daily.combat import BattleFlow
 from ninja_daily.visual_flow import FlowStopped
 s,f,*_=make();s.scene='run';s.scenes['run'].add(state)
 try:
  assert not f.act('jump',('hud',),combat=True,priority_guard=(lambda:BattleFlow(f).priority('bounty'),'combat'))
 except FlowStopped:pass
 assert not s.calls

def test_control_implication_is_cleared_on_every_capture():
 from test_pve_modes import make
 s,f,*_=make();s.scene='run';f.capture();assert f.hit('jump') and f.hit('hud')
 s.scenes['empty']=set();s.scene='empty';f.capture()
 assert not f.hit('hud')

def test_missing_navigation_proof_can_settle_to_a_fresh_proved_page():
 from test_pve_modes import Session
 from ninja_daily.pve_modes import PveFlow
 s=Session();s.scene='transition';s.scenes={'transition':set(),'home':{'home','home_family'}}
 s.transitions[('home','home_family')]='home';frames=[]
 def pause():s.pause();s.scene='home'
 def recognize(name,image):frames.append((name,image));return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=pause,now=lambda:s.clock)
 assert f.act('home_family',('home',))
 assert s.calls==[('home','home_family')]
 assert [img for n,img in frames if n=='玩法_pve_navigation_guard']==['transition','home']

def test_missing_navigation_proof_exhausts_three_attempts_without_gesture():
 from test_pve_modes import Session
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.visual_flow import MissingProof
 s=Session();s.scenes={'home':set()};frames=[]
 def recognize(name,image):frames.append(name);return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=s.pause,now=lambda:s.clock)
 with pytest.raises(MissingProof):f.act('home_family')
 assert frames.count('玩法_pve_navigation_guard')==3 and not s.calls

@pytest.mark.parametrize('mode',['combat','priority','reserve'])
def test_missing_proof_retry_excludes_combat_priority_and_reservations(mode):
 from test_pve_modes import Session
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.visual_flow import MissingProof
 s=Session();s.scenes={'home':{'hud'}};frames=[];reserved=[]
 def recognize(name,image):frames.append(name);return s.recognize(name,image)
 kwargs={'combat':True} if mode=='combat' else {'priority_guard':(lambda:'safe','safe')} if mode=='priority' else {'reserve':lambda:reserved.append(1)}
 f=PveFlow(s,recognize,pause=s.pause,now=lambda:s.clock)
 with pytest.raises(MissingProof):f.act('home_family',**kwargs)
 assert frames.count('玩法_home_family')==1 and not s.calls and not reserved

def test_missing_proof_after_gesture_is_never_retried():
 from test_pve_modes import Session
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.visual_flow import MissingProof
 s=Session();s.scenes={'home':{'home_family'}};attempts=[]
 def click(*args):attempts.append(args);raise MissingProof('post-gesture failure')
 s.click=click;f=PveFlow(s,s.recognize,pause=s.pause,now=lambda:s.clock)
 with pytest.raises(MissingProof,match='post-gesture'):f.act('home_family')
 assert len(attempts)==1

def test_pve_guard_cache_is_only_current_frame_and_overlay_prevents_action():
 from ninja_daily.pve_modes import PveFlow
 from test_pve_modes import Session
 s=Session();s.scenes={'home':{'home','home_family'},'blocked':{'home','home_family','pause_dialog'}}
 s.transitions={('home','home_family'):'blocked'}
 calls=[]
 def recognize(name,image):calls.append((name,image));return s.recognize(name,image)
 f=PveFlow(s,recognize,pause=lambda:None,now=lambda:s.clock)
 f.act('home_family')
 with pytest.raises(Exception,match='弹窗|暂停'):f.act('home_family')
 assert len(s.calls)==1
 assert [image for name,image in calls if name=='玩法_pve_navigation_guard']==['home','blocked']

def test_3v3_catalog_name_accepts_both_supported_difficulties():
 from ninja_daily.catalog import load_catalog
 item=next(item for item in load_catalog('vendor/mr3a') if item['id']=='3v3')
 assert item['name']=='3v3（新手 / 困难四图）'

def test_initial_duel_home_waits_readonly_through_activity_switch_then_reproves():
 from test_duel_modes import make
 s,f,p,j,l=make('3v3');s.scenes['transition']=set()
 original=s.capture; frames=iter(['transition','transition'])
 def capture():
  try:return next(frames)
  except StopIteration:return original()
 s.capture=capture
 f.enter('3v3')
 assert s.clock>=.8 and s.calls==[('home','home_duel'),('duel','3v3_entry')]

@pytest.mark.parametrize('hazard',[None,'friend_overlay','pause_dialog','unknown_dialog','navigation_revive'])
def test_initial_duel_unknown_or_overlay_never_clicks(hazard):
 from test_duel_modes import make
 s,f,p,j,l=make('3v3');s.scenes['home']={hazard} if hazard else set()
 with pytest.raises(Exception,match='主页'):f.enter('3v3')
 assert s.calls==[] and s.clock<=8.5

def test_duel_entry_allows_short_readonly_animation_then_reproves():
 from test_duel_modes import make
 s,f,p,j,l=make('arena');s.scenes['transition']=set()
 original=s.capture;remaining=2
 def capture():
  nonlocal remaining
  if s.scene=='arena' and remaining:
   remaining-=1;return 'transition'
  return original()
 s.capture=capture
 f.enter('arena')
 assert s.calls==[('home','home_duel'),('duel','arena_entry')]
 assert not l.snapshot()['actions']

@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','navigation_revive'])
def test_duel_wait_hazard_precedes_visible_destination(hazard):
 from test_duel_modes import make
 s,f,p,j,l=make('arena');s.scenes['home']={'arena',hazard}
 with pytest.raises(Exception,match='弹窗|邀请'):f.wait('arena',6)
 assert s.calls==[] and not l.snapshot()['actions']

def test_duel_action_retries_missing_preproof_without_reserving_or_tapping():
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='prep';s.scenes['glint']={'arena_prep'}
 original=s.capture;frames=iter(['glint'])
 def capture():return next(frames,None) or original()
 s.capture=capture
 f.act('arena_start',reserve=lambda:l.reserve('arena','rice',1))
 assert s.calls==[('prep','arena_start')] and len(l.snapshot()['actions'])==1

@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay','navigation_revive'])
def test_duel_missing_preproof_with_overlay_never_retries_into_click(hazard):
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='prep';s.scenes['glint']={hazard}
 original=s.capture;frames=iter(['glint'])
 s.capture=lambda:next(frames,None) or original()
 with pytest.raises(Exception,match='弹窗|邀请'):f.act('arena_start',reserve=lambda:l.reserve('arena','rice',1))
 assert s.calls==[] and l.snapshot()['actions']==[]

def test_duel_persistent_missing_preproof_stops_boundedly():
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='prep';s.scenes['prep']=set()
 with pytest.raises(Exception,match='缺少'):f.act('arena_start',reserve=lambda:l.reserve('arena','rice',1))
 assert s.clock<=6.5 and not s.calls and not l.snapshot()['actions']

def test_duel_gesture_failure_is_not_retried_or_refunded():
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='prep';calls=[]
 def click(*args):calls.append(args);return False
 s.click=click
 with pytest.raises(RuntimeError,match='不确定'):f.act('arena_start',reserve=lambda:l.reserve('arena','rice',1))
 assert len(calls)==1 and len(l.snapshot()['actions'])==1

def test_duel_readonly_preproof_waits_for_glint_to_pass():
 from test_duel_modes import make
 s,f,p,j,l=make();s.scene='prep';s.scenes['glint']={'arena_prep'}
 original=s.capture;frames=iter(['glint'])
 s.capture=lambda:next(frames,None) or original()
 f.observe('arena_prep','ordinary_rice')
 assert f.image=='prep' and not s.calls and not l.snapshot()['actions']

@pytest.mark.parametrize('options',[{'combat':True},{'priority_guard':(lambda:'combat','combat')},{'text_guard':('talent_name','old')}])
def test_duel_combat_and_identity_changes_do_not_use_navigation_retry(options):
 from test_duel_modes import make
 s,f,p,j,l=make();s.scenes['home']={'hud'};calls=[]
 original=s.capture
 def capture():calls.append(1);return original()
 s.capture=capture
 with pytest.raises(Exception):f.act('jump',**options)
 assert len(calls)==1 and not s.calls

def test_pve_guard_rois_and_expressions_match_retained_native_predicates():
 import json
 from pathlib import Path
 graph={}
 for name in ('公共周常','扩展玩法'):
  graph.update(json.loads(Path('vendor/mr3a/resource/pipeline',name+'.json').read_text('utf8')))
 guards={
  'friend_overlay':([35,175,235,100],r'^来自好友$'),
  'pause_dialog':([350,130,600,530],r'^(?:继续游戏|回到游戏|重新开始|退出游戏|暂停)$'),
  'unknown_dialog':([330,160,670,440],r'^(?:提示|温馨提示|网络异常|连接中断|购买|确认购买)$'),
  'pve_revive':([280,180,900,515],r'^(?:是否复活|立即复活|复活|继续接力|接力|免费接力|勾玉接力|复活倒计时.*)$'),
 }
 assert graph['玩法_pve_navigation_guard']['recognition']=={'type':'Or','param':{'any_of':['玩法_pve_navigation_'+n for n in guards]+['玩法_relay_selector']}}
 assert '玩法_pve_guard_scan' not in graph
 for name,(roi,pattern) in guards.items():
  original=graph['玩法_'+name]['recognition']['param']
  assert original['roi']==roi and original['threshold']==.8
  assert original['expected']==[pattern]

def test_removed_duplicate_authorizers_are_positive_and_descendants():
 import json
 from pathlib import Path
 from ninja_daily.pve_modes import NAVIGATION_ENTAILMENTS
 graph={}
 for path in Path('vendor/mr3a/resource/pipeline').glob('*.json'):
  graph.update(json.loads(path.read_text('utf8')))
 def entailed(name,seen=()):
  if name in seen:raise AssertionError('cycle')
  reco=graph[name]['recognition']
  if reco['type']!='And':return set()
  children=reco['param']['all_of']
  assert all(isinstance(c,str) for c in children)
  return set(children).union(*(entailed(c,(*seen,name)) for c in children))
 table=dict(NAVIGATION_ENTAILMENTS,ordinary_rice=('arena_prep',),shop_enter=('shop_home',),
  shop_mystery_tab=('shop_page',),shop_purchase=('shop_d_dialog',),
  shop_reward_close=('shop_reward',),shop_back=('shop_mystery_page',))
 for target,authorizers in table.items():
  if target.startswith('summon_refresh_'):
   from test_summon_refresh_proof import verify_equivalence
   verify_equivalence(graph,target.removeprefix('summon_refresh_'))
  elif target=='summon_join_summon_S':
   from itertools import product
   from test_weekly_summon_join_proof import AUTH,LEAVES,evaluate
   assert authorizers==AUTH
   # Factored S target proves the same conjunction without repeating lobby OCR.
   for bits in product((False,True),repeat=len(LEAVES)):
    state=dict(zip(LEAVES,bits))
    original=all(evaluate(graph,a,state) for a in authorizers) and state['summon_plus']
    assert evaluate(graph,target,state)==original,state
  else:
   assert {'玩法_'+a for a in authorizers} <= entailed('玩法_'+target)
