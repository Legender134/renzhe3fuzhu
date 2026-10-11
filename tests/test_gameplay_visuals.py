"""Native visual contract: real private frames optional, never device success."""
import json,os,time
from pathlib import Path
import pytest
REPO=Path(__file__).resolve().parents[1]

def test_curated_gameplay_graph_is_recognition_only_except_closed_dispatch():
 path=REPO/'vendor/mr3a/resource/pipeline/扩展玩法.json'
 assert path.exists(), 'missing local gameplay visual closure'
 graph=json.loads(path.read_text('utf8'))
 for name,node in graph.items():
  assert node.get('next',[])==[] and node.get('on_error',[])==[]
  if name in ('玩法_arenaentry','玩法_3v3entry','玩法_narrowentry'):
   assert node['action']['param']['custom_action']=='GameplayFlow'
  else:
   assert node.get('action',{}).get('type','DoNothing')=='DoNothing'
   if name in ('玩法_narrow_blood_active','玩法_narrow_right_depleted'):
    callback='NarrowBloodCutIn' if name=='玩法_narrow_blood_active' else 'NarrowDepletedRightBar'
    assert node['recognition']=={'type':'Custom','param':{'custom_recognition':callback,'custom_recognition_param':{}}}
   else: assert node['recognition']['type'] not in ('Custom',)

@pytest.fixture(scope='module')
def native(tmp_path_factory):
 if not os.environ.get('MAA_NATIVE_DIR'): pytest.skip('native opt in required')
 from ninja_daily.runtime import Engine
 class Bridge:
  def isReady(self): return True
  def isStopped(self): return False
  def isGameForeground(self): return True
  def tap(self,*a): pytest.fail('read-only recognizer cannot tap')
  def swipe(self,*a): pytest.fail('read-only recognizer cannot swipe')
 return Engine(REPO/'app/src/main/assets/mr3a',os.environ['MAA_NATIVE_DIR'],Bridge(),None,log_dir=tmp_path_factory.mktemp('duel-native'))

def probe(engine,name,image):
 from ninja_daily.runtime import bounded
 from maa.pipeline import JAnd,JOr,JOCR,JTemplateMatch,JColorMatch,JDirectHit
 node=engine.resource.get_node_data('玩法_'+name)
 assert node is not None, name
 kind=node['recognition']['type']; cls=dict(And=JAnd,Or=JOr,OCR=JOCR,TemplateMatch=JTemplateMatch,ColorMatch=JColorMatch,DirectHit=JDirectHit)[kind]
 result=bounded(engine.tasker.post_recognition(kind,cls(**node['recognition']['param']),image),20,require_success=False).get()
 return any(n.recognition and n.recognition.hit for n in result.nodes)

def frame(name):
 import cv2,numpy as np
 path=REPO/'.local/expanded-gameplay-20260907'/name
 if not path.exists(): pytest.skip('private frame unavailable: '+name)
 return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def in_native_context(engine,image,operation):
 """Measure the synchronous native recognition and local freshness path.

 Separate post_recognition jobs add queue/poll delays that the callback path
 does not incur. Capture/readiness/click are fake: this does not measure the
 Android GuardedContext bridge checks or device capture and gesture latency.
 """
 from maa.custom_action import CustomAction
 from ninja_daily.runtime import bounded
 outcome={};original=engine.session.capture
 class Probe(CustomAction):
  def run(self,context,argv):
   try:outcome['value']=operation(context.run_recognition)
   except BaseException as error:
    outcome['error']=error;return False
   return True
 callback=Probe()
 assert engine.resource.register_custom_action('TestNativeFlow',callback)
 engine.session.capture=lambda:image
 try:
  bounded(engine.tasker.post_task('TestNativeFlow',{'TestNativeFlow':{
   'action':{'type':'Custom','param':{'custom_action':'TestNativeFlow'}},
   'next':[],'pre_delay':0,'post_delay':0}}),60,require_success=False)
  if 'error' in outcome:raise outcome['error']
  assert 'value' in outcome, 'native callback was not executed'
  return outcome['value']
 finally:engine.session.capture=original

@pytest.mark.parametrize('file,node',[
 ('duel_back_home.png','home_duel'),('duel_hall.png','duel'),('arena_stable.png','arena'),
 ('arena_plan_cancelled.png','arena_prep'),('arena_plan_cancelled.png','ordinary_rice'),
 ('arena_plan_cancelled.png','extra_clear'),('arena_classic_lobby.png','plan_cancel'),
 ('narrow_lobby.png','narrow_closed'),('duel_hall.png','3v3_closed'),
 ('prepare_live.png','hud'),('prepare_live.png','jump'),('prepare_live.png','slide')])
def test_native_current_positive(native,file,node): assert probe(native,node,frame(file))

def test_native_actual_arena_running_controls(native):
 image=frame('expanded_arena_fix9_progress.png')
 assert all(probe(native,node,image) for node in ('hud','jump','slide'))

def test_native_idle_arena_with_faded_controls_is_not_actionable(native):
 assert not probe(native,'hud',frame('expanded_arena_fix9_running2.png'))

@pytest.mark.parametrize('roi',[(1226,6,12,35),(1243,6,12,35),(1238,12,5,24),(110,550,175,125)])
def test_native_arena_hud_needs_both_bars_lit_gap_and_controls(native,roi):
 image=frame('expanded_arena_fix9_progress.png');x,y,w,h=roi
 image[y:y+h,x:x+w]=(70,120,70) if x in (1226,1243) else 0
 assert not probe(native,'hud',image)

def test_native_current_arena_combat_action_is_fresh(native):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.combat import BattleFlow
 image=frame('expanded_arena_fix9_progress.png');calls=[]
 class Session:
  def ready(self,*args):pass
  def capture(self):return image
  def click(self,x,y):calls.append((x,y));return True
 def check(recognize):
  f=GameplayFlow(Session(),recognize,pause=lambda:None);battle=BattleFlow(f)
  assert f.act('jump',('hud',),combat=True,priority_guard=(lambda:battle.priority('arena'),'combat'))
 in_native_context(native,image,check)
 assert len(calls)==1

def test_native_actual_arena_pause_is_a_priority_stop(native):
 image=frame('expanded_arena_fix9_paused.png')
 assert probe(native,'pause_dialog',image)
 assert not probe(native,'hud',image)

@pytest.mark.parametrize('file',['duel_hall.png','expanded_novice_fix1_after.png'])
def test_native_3v3_entry_closed_roi_matches_old_and_current_duel_panel(native,file):
 img=frame(file)
 assert probe(native,'3v3_entry',img)
 masked=img.copy();masked[70:300,600:1000]=0
 assert not probe(native,'3v3_entry',masked)

@pytest.mark.parametrize('node',['hud','ordinary_rice','extras_clear','plan_cancel','arena_settlement','3v3_settlement','narrow_settlement'])
def test_native_blank_and_wrong_page_never_authorize(native,node):
 import numpy as np
 assert not probe(native,node,np.zeros((720,1280,3),np.uint8))
 assert not probe(native,node,frame('prepare_live2.png'))

def test_native_hud_rejects_dimmed_or_missing_controls_and_is_fast(native):
 image=frame('prepare_live.png')
 assert not probe(native,'hud',(image*.45).astype('uint8'))
 masked=image.copy(); masked[550:700,100:280]=0
 assert not probe(native,'hud',masked)
 start=time.monotonic()
 assert probe(native,'hud',image)
 assert time.monotonic()-start<1.2

@pytest.mark.parametrize('task',['arena','3v3','narrow'])
@pytest.mark.parametrize('file,target',[
 ('prepare_live.png','jump'),('../daily-core-device/skill-contract-1788692311/frame-048.png','ultimate')])
def test_native_full_task_aware_combat_action_reproof_latency(native,task,file,target):
 from ninja_daily.visual_flow import GuardedVisualFlow
 from ninja_daily.combat import BattleFlow
 image=frame(file); calls=[]
 class Session:
  def ready(self,*args): pass
  def capture(self): return image
  def click(self,x,y): calls.append((x,y)); return True
 def check(recognize):
  f=GuardedVisualFlow(Session(),recognize,pause=lambda:None)
  battle=BattleFlow(f); start=time.monotonic()
  if task=='narrow':
   # Family/Arena samples cannot authorize narrow's complete scoreboard.
   f.capture();assert not battle.hud(task) and battle.priority(task)=='unknown'
   assert not f.act(target,('hud',),combat=True,priority_guard=(lambda:battle.priority(task),'combat'))
   assert not calls
   return
  from ninja_daily.visual_flow import StalePreAction
  for attempt in range(3):
   start=time.monotonic()
   try:
    assert f.act(target,('hud',),combat=True,priority_guard=(lambda:battle.priority(task,() if task=='arena' else (task+'_intro',)),'combat'))
   except StalePreAction:
    # Cold native models can age the first frame. They cannot authorize
    # a gesture; each bounded retry calls act's real capture and all proofs.
    assert calls==[] and f.now()-f.captured_at>1.7
    if attempt==2:raise
   else:
    assert len(calls)==1 and time.monotonic()-start<1.7
    assert f.now()-f.captured_at<=1.7
    break
 in_native_context(native,image,check)

def test_native_rice_picker_cannot_authorize_normal_rice(native):
 assert not probe(native,'ordinary_rice',frame('arena_rice_picker.png'))
 assert not probe(native,'extras_clear',frame('arena_plan_cancelled.png'))

@pytest.mark.parametrize('file',['expanded_arena_fix6b_after.png','arena_extras_bottom.png'])
def test_native_prep_relay_count_and_revive_item_are_not_revive_dialogs(native,file):
 image=frame(file)
 assert probe(native,'arena_prep',image)
 assert not probe(native,'navigation_revive',image)
 assert probe(native,'revive',image), 'combat retains its broader stop predicate'

@pytest.mark.parametrize('text',['复活','是否复活','立即复活','继续接力','免费接力','勾玉接力','接力','复活倒计时 10'])
def test_revive_dialog_text_remains_guarded(text):
 import re
 graph=json.loads((REPO/'vendor/mr3a/resource/pipeline/扩展玩法.json').read_text('utf8'))
 pattern=graph['玩法_navigation_revive']['recognition']['param']['expected'][0]
 assert re.search(pattern,text)

@pytest.mark.parametrize('text',['是否复活？','消耗勾玉复活','剩余接力次数 1'])
def test_combat_revive_guard_retains_broad_dialog_wording(text):
 import re
 graph=json.loads((REPO/'vendor/mr3a/resource/pipeline/扩展玩法.json').read_text('utf8'))
 assert re.search(graph['玩法_revive']['recognition']['param']['expected'][0],text)

@pytest.mark.parametrize('file,node',[
 ('arena_uncheck_scroll.png','extras_clear'),('arena_uncheck_scroll.png','extras_top'),
 ('arena_extras_bottom.png','extras_clear'),('arena_extras_bottom.png','extras_bottom'),
 ('arena_extras_bottom.png','ordinary_rice')])
def test_native_verified_empty_list_layouts(native,file,node): assert probe(native,node,frame(file))

def test_native_missing_list_row_does_not_authorize_start(native):
 image=frame('arena_extras_bottom.png'); image[260:302,820:1045]=0
 assert not probe(native,'extras_clear',image)

@pytest.mark.parametrize('file',['arena_plan_cancelled.png','arena_rice_picker.png','arena_uncheck_scroll.png'])
def test_native_start_target_requires_complete_bottom_and_rice_proof(native,file):
 assert not probe(native,'arena_start',frame(file))

@pytest.mark.parametrize('roi',[(700,80,220,48),(786,606,75,55),(823,262,222,45),(1057,466,25,30)])
def test_native_start_target_rejects_missing_required_proof(native,roi):
 image=frame('expanded_arena_fix7b_progress.png');x,y,w,h=roi
 image[y:y+h,x:x+w]=0
 assert not probe(native,'arena_start',image)

def test_native_current_arena_start_reproves_and_reserves_before_click(native):
 from ninja_daily.duel_modes import GameplayFlow
 image=frame('expanded_arena_fix7b_progress.png');events=[]
 class Session:
  def ready(self,*args):pass
  def capture(self):return image
  def click(self,x,y):
   assert 870<=x<=1135 and 590<=y<=670
   events.append('tap');return True
 f=GameplayFlow(Session(),lambda name,image:native_detail(native,name,image),pause=lambda:None)
 assert f.act('arena_start',reserve=lambda:events.append('reserve'))
 assert events==['reserve','tap']

@pytest.mark.parametrize('file,node',[
 ('narrow_open_live2.png','narrow_talents'),('narrow_initial_talent_dialog.png','talent_page'),
 ('narrow_initial_talent_dialog.png','talent_select')])
def test_native_current_narrow_talent_entry(native,file,node): assert probe(native,node,frame(file))

def test_native_current_boss_controls_and_ready_ultimate(native):
 import cv2,numpy as np
 path=REPO/'.local/daily-core-device/skill-contract-1788692311/frame-048.png'
 if not path.exists(): pytest.skip('private boss sample absent')
 image=cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720))
 for name in ('hud','boss_hud','flip','ultimate'): assert probe(native,name,image),name
 assert not probe(native,'weapon_left',image), 'cooldown weapon must not be attempted'
 start=time.monotonic()
 for name in ('death','revive','pause_dialog','unknown_dialog','friend_overlay'): assert not probe(native,name,image)
 assert probe(native,'hud',image) and probe(native,'ultimate',image)
 assert time.monotonic()-start<1.7

@pytest.mark.parametrize('file,node',[
 ('arena_stable.png','arena_classic'),('arena_classic.png','arena_classic_selected'),
 ('narrow_post_selection_stable.png','talent_page'),('narrow_talent_selected.png','talent_animation')])
def test_native_selection_states(native,file,node): assert probe(native,node,frame(file))

def test_native_single_card_animation_is_not_a_selectable_draft(native):
 assert not probe(native,'talent_page',frame('narrow_talent_selected.png'))

def native_detail(engine,name,image):
 from ninja_daily.runtime import bounded
 from maa.pipeline import JAnd,JOr,JOCR,JTemplateMatch,JColorMatch,JDirectHit
 node=engine.resource.get_node_data(name); kind=node['recognition']['type']
 cls=dict(And=JAnd,Or=JOr,OCR=JOCR,TemplateMatch=JTemplateMatch,ColorMatch=JColorMatch,DirectHit=JDirectHit)[kind]
 result=bounded(engine.tasker.post_recognition(kind,cls(**node['recognition']['param']),image),20,require_success=False).get()
 # Context.run_recognition returns attempted misses too (including all_results).
 # Keep that production contract for a scan whose filtered matches may be empty.
 return next((n.recognition for n in result.nodes if n.recognition),None)

def test_native_arena_preparation_clears_only_two_checkboxes_then_reserves_once(native):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.budget import BudgetLedger
 names=['arena_stable.png','arena_classic.png','arena_classic_lobby.png','arena_plan_cancelled.png',
        'arena_uncheck_dash.png','arena_uncheck_scroll.png','arena_extras_bottom.png']
 images={name:frame(name) for name in names}; events=[]
 class Session:
  state=0
  def ready(self,*args): pass
  def capture(self): return images[names[self.state]]
  def click(self,x,y):
   boxes={0:(550,530,310,80),1:(710,615,100,50),2:(315,425,230,80),3:(1050,230,45,45),4:(1050,330,45,45),6:(870,590,265,80)}
   a,b,w,h=boxes[self.state]; assert a<=x<=a+w and b<=y<=b+h,(self.state,x,y)
   events.append(('tap',self.state)); self.state+=1 if self.state<5 else 0; return True
  def swipe(self,x,y,x2,y2,ms):
   assert 940<x<1040 and 100<y<550 and 100<y2<550
   events.append(('scroll',self.state)); self.state=6 if y2<y else 5; return True
  def block_gestures(self,reason): pytest.fail(reason)
 s=Session(); ledger=BudgetLedger({'rice':1},reserve_callback=lambda *a:events.append(('reserve',s.state)))
 f=GameplayFlow(s,lambda name,image:native_detail(native,name,image),ledger=ledger,journal=object(),pause=lambda:None)
 f.arena_prepare()
 assert events==[('tap',0),('tap',1),('tap',2),('tap',3),('tap',4),('scroll',5),('scroll',6),('scroll',5),('reserve',6),('tap',6)]
 assert ledger.snapshot()['reserved']['rice']==1

def test_native_three_draft_titles_are_distinct_and_final_start_is_proven(native):
 names=['narrow_initial_talent_dialog.png','narrow_post_selection_stable.png','narrow_second_talent_selected.png']
 titles=[]
 for name in names:
  image=frame(name)
  assert probe(native,'talent_page',image)
  detail=native_detail(native,'玩法_talent_name',image)
  titles.append([v.text for v in detail.filtered_results])
 assert titles==[['飞镖力量'],['疗愈之刃'],['遇强则强']]
 assert probe(native,'narrow_start',frame('narrow_third_talent_selected.png'))
 assert not probe(native,'talent_page',frame('narrow_third_talent_selected.png'))

@pytest.mark.parametrize('task',['arena','3v3','narrow'])
def test_registered_callback_executes_closed_plan_once(native,task):
 from types import SimpleNamespace
 from ninja_daily.callbacks import register_callbacks
 from test_duel_modes import make
 s,flow,params,journal,ledger=make(task)
 class Resource:
  def __init__(self): self.actions={}
  def register_custom_action(self,name,value): self.actions[name]=value; return True
  def register_custom_recognition(self,*args): return True
 resource=Resource(); retained=register_callbacks(resource,s,REPO/'vendor/mr3a',ledger,journal)
 context=SimpleNamespace(run_recognition=s.recognize)
 argv=SimpleNamespace(custom_action_param=json.dumps(params,ensure_ascii=False))
 callback=resource.actions['GameplayFlow']
 assert callback.run(context,argv).success
 assert s.resource_result['state']=='completed'
 count=len(s.calls)
 assert not callback.run(context,argv).success
 assert len(s.calls)==count and retained

def test_registered_callback_rejects_unknown_fields_before_any_gesture(native):
 from types import SimpleNamespace
 from ninja_daily.callbacks import register_callbacks
 from test_duel_modes import make
 s,f,p,j,l=make(); p['revive']=True
 class Resource:
  def __init__(self): self.actions={}
  def register_custom_action(self,name,value): self.actions[name]=value; return True
  def register_custom_recognition(self,*args): return True
 r=Resource(); retained=register_callbacks(r,s,REPO/'vendor/mr3a',l,j)
 assert not r.actions['GameplayFlow'].run(SimpleNamespace(run_recognition=s.recognize),SimpleNamespace(custom_action_param=json.dumps(p))).success
 assert not s.calls and not l.snapshot()['actions'] and retained


def test_native_current_locked_difficulty_stops_before_any_join(native):
 from ninja_daily.duel_modes import GameplayFlow
 from ninja_daily.visual_flow import FlowStopped
 images=[frame('three_v_three_lobby_live.png'),frame('three_v_three_match_mode.png'),frame('three_v_three_difficulty_live.png')]
 class Session:
  state=0
  calls=[]
  def ready(self,*args): pass
  def capture(self): return images[self.state]
  def click(self,x,y):
   if self.state==0: assert 570<x<1275 and 380<y<570
   elif self.state==1: assert 245<x<495 and 645<y<715
   else: pytest.fail('locked selector must never select or join')
   self.calls.append((x,y)); self.state+=1; return True
  def block_gestures(self,reason): pytest.fail(reason)
 s=Session(); f=GameplayFlow(s,lambda name,image:native_detail(native,name,image),pause=lambda:None)
 with pytest.raises(FlowStopped,match='段位.*困难|困难.*段位'):
  f.team_prepare({'mode':'difficult_public','room_wait_seconds':60,
                  'maps':['樱之谷','暗之狱','鸦之巢','雾隐湖','炎之窟']})
 assert len(s.calls)==2 and f.starts==0
 assert probe(native,'3v3_difficult_locked',images[2])
 assert not probe(native,'3v3_difficult_available',images[2])
 assert not probe(native,'3v3_difficult_checked',images[2])
 assert not probe(native,'3v3_difficult_blue',images[2])
 assert not probe(native,'3v3_selected_difficult',images[1])


@pytest.mark.parametrize('file',[
 'three_v_three_match_mode.png','three_v_three_difficulty_unchanged.png'])
def test_native_current_beginner_selection_is_positive(native,file):
 image=frame(file)
 assert probe(native,'3v3_selected_beginner',image)
 assert not probe(native,'3v3_selected_difficult',image)


def test_native_current_selector_proves_only_beginner_checked(native):
 image=frame('three_v_three_difficulty_live.png')
 for node in ('3v3_difficulty_page','3v3_beginner_label','3v3_beginner_blue','3v3_beginner_tick'):
  assert probe(native,node,image),node
 assert probe(native,'3v3_beginner_checked',image)
 assert not probe(native,'3v3_beginner_available',image)
 assert not probe(native,'3v3_difficult_checked',image)
 assert not probe(native,'3v3_difficult_available',image)
 assert not probe(native,'3v3_selected_beginner',image)
 assert not probe(native,'3v3_beginner_checked',frame('three_v_three_match_mode.png'))


def test_native_exact_leave_team_dialog_and_target_reject_other_3v3_pages(native):
 dialog=frame('three_v_three_return_duel.png')
 assert probe(native,'3v3_leave_team_dialog',dialog)
 assert probe(native,'3v3_leave_team_confirm',dialog)
 for name in ('three_v_three_leave.png','three_v_three_match_mode.png','three_v_three_confirm_leave.png'):
  image=frame(name)
  assert not probe(native,'3v3_leave_team_dialog',image),name
  assert not probe(native,'3v3_leave_team_confirm',image),name


def test_native_safe_staging_return_follows_exact_bounded_frames(native):
 from ninja_daily.duel_modes import GameplayFlow
 names=['three_v_three_before_leave.png','three_v_three_leave.png',
        'three_v_three_return_duel.png','three_v_three_confirm_leave.png','duel_back_home.png']
 images=[frame(name) for name in names]
 class Session:
  state=0
  def __init__(self): self.calls=[]
  def ready(self,*args): pass
  def capture(self): return images[self.state]
  def click(self,x,y):
   if self.state in (0,1,3): assert 0<=x<=130 and 0<=y<=110
   elif self.state==2: assert 700<=x<=930 and 490<=y<=575
   else: pytest.fail('home frame must not be clicked')
   self.calls.append((self.state,x,y)); self.state+=1; return True
  def block_gestures(self,reason): pytest.fail(reason)
 s=Session(); f=GameplayFlow(s,lambda name,image:native_detail(native,name,image),pause=lambda:None)
 f.three_v_three_team_known=True; f.three_v_three_return_safe=True
 f.home('3v3')
 assert s.state==4 and len(s.calls)==4


@pytest.mark.parametrize('node',['3v3_selected_beginner','3v3_selected_difficult','3v3_difficulty_open',
 '3v3_beginner_available','3v3_beginner_checked','3v3_difficult_available','3v3_difficult_checked',
 '3v3_difficult_locked','3v3_leave_team_dialog','3v3_leave_team_confirm'])
def test_native_difficulty_controls_reject_blank_and_wrong_page(native,node):
 import numpy as np
 assert not probe(native,node,np.zeros((720,1280,3),np.uint8))
 assert not probe(native,node,frame('prepare_live.png'))


@pytest.mark.parametrize('name',['极刃血影大招狂刃.png','极刃血影大招轮斩.png'])
def test_native_blood_candidate_keeps_pinned_icon_matches(native,name):
 # Synthetic recognizer mechanics only, not current-character cut-in evidence.
 import cv2,numpy as np
 icon=cv2.imdecode(np.frombuffer((REPO/'vendor/mr3a/resource/image'/name).read_bytes(),np.uint8),1)
 image=np.full((720,1280,3),70,np.uint8); h,w=icon.shape[:2]
 image[300:300+h,50:50+w]=icon
 assert probe(native,'cut_in_blood',image)
