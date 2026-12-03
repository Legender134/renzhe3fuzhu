"""Behavioral duel routes with deterministic frame/gesture boundaries."""
from types import SimpleNamespace
from pathlib import Path
import pytest
from ninja_daily.budget import BudgetLedger, resolve_resource_plan
from ninja_daily.gameplay import resolve_gameplay

TARGETS=['home_duel','arena_entry','arena_classic','back','arena_start','plan_cancel',
 'extra_clear','arena_scroll','arena_scroll_up','3v3_entry','3v3_mode','3v3_join','3v3_prepare','3v3_finish','queue_cancel',
 'narrow_entry','narrow_talents','talent_select','narrow_start','settlement_dismiss','death_skip',
 'jump','slide','flip','weapon_left','ultimate','3v3_leave_team_confirm']
BOX={n:(20+i*35,600,20,20) for i,n in enumerate(TARGETS)}
BOX['arena_scroll_up']=(970,180,20,20)
# The narrow-specific authorization returns the same physical result button.
BOX['narrow_dismiss']=BOX['settlement_dismiss']
BOX['arena_dismiss']=BOX['settlement_dismiss']
BOX['3v3_dismiss']=BOX['settlement_dismiss']
BOX.update({'3v3_difficulty_open':(20,500,20,20),'3v3_beginner_select':(40,500,20,20),
 '3v3_difficult_select':(60,500,20,20),'3v3_difficulty_confirm':(100,500,20,20)})

class Session:
 def __init__(self):
  self.scene='home'; self.scenes={}; self.transitions={}; self.calls=[]; self.failure=''; self.cancel=False; self.clock=0; self.frame_at=0
 def ready(self,gesture=False):
  if self.cancel: raise RuntimeError('已停止')
  if self.failure: raise RuntimeError(self.failure)
  if gesture and self.clock-self.frame_at>2: raise RuntimeError('截图已过期')
 def capture(self): self.ready(); self.frame_at=self.clock; return self.scene
 def click(self,x,y):
  self.ready(True); name=next(n for n,b in BOX.items() if (x,y)==(b[0]+10,b[1]+10))
  key=(self.scene,name); assert key in self.transitions,('unsafe gesture',key)
  self.calls.append(key); self.scene=self.transitions[key]; return True
 def swipe(self,*args): return self.click(*args[:2])
 def block_gestures(self,reason): self.failure=reason
 def pause(self): self.clock+=.4
 def recognize(self,name,image):
  key=name.removeprefix('玩法_')
  # Keep original leaf-guard fault injection active; negative reuse has dedicated tests.
  if key=='arena_battle_text_guard':return SimpleNamespace(hit=True,box=None)
  if key=='arena_menu_dialog_guard':
   hit=bool(self.scenes[image] & {'pause_dialog','unknown_dialog','navigation_revive','arena_menu_dialog_guard'})
   return SimpleNamespace(hit=hit,box=None)
  if getattr(self,'task',None)=='3v3':
   if key in ('3v3_hud','3v3_boss_hud','3v3_jump_ready','3v3_flip_ready'):
    key=key.removeprefix('3v3_').removesuffix('_ready')
   key={**{'pve_navigation_'+n:n for n in ('friend_overlay','pause_dialog','unknown_dialog')},
        'pve_navigation_pve_revive':'navigation_revive'}.get(key,key)
  if getattr(self,'task',None) in ('narrow','arena','3v3'):
   aliases={**{'pve_navigation_'+n:n for n in ('friend_overlay','pause_dialog','unknown_dialog')},
            **{'pve_fast_'+n:n for n in ('death','card_shop','opponent_wait','loading')},
            'narrow_fast_revive':'revive','narrow_cut_in':'cut_in',
            'narrow_fast_loading':'loading','narrow_fast_relay_selector':'relay_selector'}
   key=aliases.get(key,key)
  if getattr(self,'task',None)=='arena':
   if key in ('arena_live_hud','arena_surface'):key='hud'
   elif key.startswith('arena_') and key.endswith('_ready'):key=key.removeprefix('arena_').removesuffix('_ready')
  if getattr(self,'task',None)=='narrow' and key.startswith('narrow_') and key.endswith('_ready'):key=key.removesuffix('_ready')
  if getattr(self,'task',None)=='narrow' and key in {'narrow_'+n for n in ('hud','boss_hud','jump','drop','slide','flip','weapon_left','weapon_right','ultimate')}:
   key=key.removeprefix('narrow_')  # Same fake control geometry, now selected only by narrow's native names.
  return SimpleNamespace(hit=True,box=BOX.get(key,(10,10,20,20)),filtered_results=[SimpleNamespace(text=image)]) if key in self.scenes[image] else SimpleNamespace(hit=False,box=None)

class Journal:
 def __init__(self): self.receipts=[]
 def record_receipt(self,task,image,label):
  value=dict(task=task,image=image,label=label); self.receipts.append(value); return value

def make(task='arena',runs=1,options=None):
 from ninja_daily.duel_modes import GameplayFlow
 if options is None:
  options={'最多完成局数':str(runs)}
  if task=='3v3': options['难度']='困难四图'
 s=Session(); journal=Journal(); params={'task':task,**resolve_gameplay(task,options)}
 s.task=task
 difficulty='beginner' if params.get('mode')=='beginner_public' else 'difficult'
 ledger=BudgetLedger({'rice':3},plan=resolve_resource_plan({'arena':{'最多完成局数':str(runs)}}))
 s.scenes={'home':{'home','home_duel'},'duel':{'duel','arena_entry','3v3_entry','narrow_entry','back'},
 'arena':{'arena','arena_classic','back'}, 'prep':{'arena_prep','arena_start','ordinary_rice','extras_top','extras_bottom','extras_clear','back'},
 # This route fixture has only a jump transition; weapon-ready scheduling has
 # dedicated multi-frame coverage in test_arena_runner_weapons.
 'run':{'hud','jump','slide'},'score':{task+'_settlement','settlement_dismiss'},
 '3v3':{'3v3_lobby','3v3_mode','back'},'match':{'3v3_matching_page','3v3_solo_team','3v3_join','3v3_selected_'+difficulty,'3v3_difficulty_open','back'},
 'ready':{'3v3_ready','3v3_prepare'},'map':{'3v3_map_page','difficult','map_樱之谷','3v3_finish'},
 'narrow':{'narrow_lobby','narrow_start','back'}}
 s.transitions={('home','home_duel'):'duel',('duel','arena_entry'):'arena',('arena','arena_classic'):'prep',
 ('prep','arena_start'):'run',('run','jump'):'score',('score','settlement_dismiss'): 'arena' if task=='arena' else task,
 ('arena','back'):'duel',('duel','back'):'home',('duel','3v3_entry'):'3v3',('3v3','3v3_mode'):'match',
 ('match','3v3_join'):'ready',('ready','3v3_prepare'):'map',('map','3v3_finish'):'run',('3v3','back'):'duel',
 ('duel','narrow_entry'):'narrow',('narrow','narrow_start'):'run',('narrow','back'):'duel'}
 s.transitions[('match','back')]='3v3'
 s.scenes['map'].discard('difficult'); s.scenes['map'].add(difficulty)
 if task=='arena':s.scenes['score'].update(('arena_legacy_settlement','arena_dismiss'))
 if task=='3v3':
  s.scenes['score'].add('3v3_dismiss')
  from test_duel_daily_objectives import add_daily_scenes
  add_daily_scenes(s,'3v3',BOX)
 if task=='narrow':
  s.scenes['score'].add('narrow_dismiss')
  from test_narrow_daily_rewards import add_narrow_scenes
  add_narrow_scenes(s,journal,'narrow',BOX)
 flow=GameplayFlow(s,s.recognize,ledger=ledger,journal=journal,pause=s.pause,now=lambda:s.clock)
 return s,flow,params,journal,ledger

def test_battle_entry_waits_readonly_for_initial_scene_transition():
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';s.scenes['transition']=set();original=s.capture
 frames=iter(['transition','transition'])
 s.capture=lambda:next(frames,None) or original()
 BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and len(j.receipts)==1

def test_battle_unknown_entry_stops_without_actions_or_receipt():
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scenes['home']=set()
 with pytest.raises(Exception,match='未知'):BattleFlow(f).run('arena',seconds=60)
 assert 0<s.clock<=15.5 and not s.calls and not j.receipts

def test_battle_unknown_after_first_control_has_only_short_readonly_grace():
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make();s.scene='run';s.transitions[('run','jump')]='unknown';s.scenes['unknown']=set()
 with pytest.raises(Exception,match='未知'):BattleFlow(f).run('arena',seconds=60)
 assert s.calls==[('run','jump')] and 6.4<=s.clock<6.9 and not j.receipts

@pytest.mark.parametrize('task',['arena','3v3','narrow'])
def test_complete_route_requires_battle_and_persists_settlement_before_home(task):
 s,f,p,j,l=make(task); result=f.run(p)
 assert result['state']=='completed' and s.scene=='home'
 assert j.receipts==[dict(task=task,image='score',label='settlement')]
 assert ('run','jump') in s.calls
 assert set(result)=={'state','reason','evidence'}
 assert any(e.get('completed_runs')==1 for e in result['evidence'])
 assert len(l.snapshot()['actions'])==(1 if task=='arena' else 0)

@pytest.mark.parametrize('task',['arena','3v3','narrow'])
def test_selected_run_cap_limits_actual_starts(task):
 s,f,p,j,l=make(task,3); result=f.run(p)
 assert result['state']=='completed' and len(j.receipts)==3
 assert sum(target in ('arena_start','3v3_join','narrow_start') for _,target in s.calls)==3

@pytest.mark.parametrize('task',['3v3','narrow'])
def test_ui_closed_is_skipped_without_join(task):
 s,f,p,j,l=make(task); s.scenes[task].add(task+'_closed')
 result=f.run(p)
 assert result['state']=='skipped' and not j.receipts
 assert not any(target in ('3v3_join','narrow_start') for _,target in s.calls)

@pytest.mark.parametrize('missing',['ordinary_rice','extras_clear','extras_bottom'])
def test_arena_start_needs_positive_rice_and_complete_no_extras_proof(missing):
 s,f,p,j,l=make(); s.scenes['prep'].remove(missing)
 result=f.run(p)
 assert result['state']=='checked_unverified' and l.snapshot()['actions']==[]
 assert ('prep','arena_start') not in s.calls

@pytest.mark.parametrize('missing',['difficult','map_樱之谷'])
def test_3v3_unknown_map_or_difficulty_never_enters_battle(missing):
 s,f,p,j,l=make('3v3'); s.scenes['map'].remove(missing)
 result=f.run(p)
 assert result['state']=='checked_unverified' and ('map','3v3_finish') not in s.calls


def test_3v3_beginner_default_runs_only_with_positive_beginner_and_known_map():
 s,f,p,j,l=make('3v3',options={})
 assert p['mode']=='beginner_public'
 result=f.run(p)
 assert result['state']=='completed' and len(j.receipts)==1
 assert ('match','3v3_join') in s.calls and ('map','3v3_finish') in s.calls
 assert not any(target=='3v3_difficult_select' for _,target in s.calls)


@pytest.mark.parametrize('missing',['beginner','map_樱之谷'])
def test_3v3_beginner_unknown_difficulty_or_map_never_finishes_preparation(missing):
 s,f,p,j,l=make('3v3',options={}); s.scenes['map'].remove(missing)
 result=f.run(p)
 assert result['state']=='checked_unverified'
 assert ('map','3v3_finish') not in s.calls and not j.receipts


def test_3v3_beginner_finish_frame_reproves_same_difficulty_and_map():
 s,f,p,j,l=make('3v3',options={}); capture=s.capture; map_captures=0
 def changed():
  nonlocal map_captures
  if s.scene=='map':
   map_captures+=1
   if map_captures==2:
    s.scenes['map'].discard('beginner'); s.scenes['map'].discard('map_樱之谷')
  return capture()
 s.capture=changed
 assert f.run(p)['state']=='checked_unverified'
 assert ('map','3v3_finish') not in s.calls and not j.receipts

@pytest.mark.parametrize('hazard',['death','revive','pause_dialog','unknown_dialog'])
def test_end_or_revive_overlay_wins_over_visible_hud(hazard):
 s,f,p,j,l=make(); s.scenes['run'].add(hazard)
 result=f.run(p)
 assert result['state']=='checked_unverified'
 assert not any(scene=='run' for scene,_ in s.calls)
 assert not j.receipts

def test_unknown_page_after_start_never_retries_consumption():
 s,f,p,j,l=make(); s.scenes['run']=set()
 assert f.run(p)['state']=='checked_unverified'
 assert len(l.snapshot()['actions'])==1 and not j.receipts

def test_stop_between_capture_and_gesture_is_enforced():
 s,f,p,j,l=make(); original=s.recognize
 def recognize(name,image):
  value=original(name,image)
  if name in ('玩法_jump','玩法_arena_jump_ready'): s.cancel=True
  return value
 f.recognize=recognize
 with pytest.raises(RuntimeError,match='停止'): f.run(p)
 assert not any(scene=='run' for scene,_ in s.calls)

def test_stale_recognition_cannot_reserve_or_start():
 s,f,p,j,l=make(); original=s.recognize
 def recognize(name,image):
  value=original(name,image)
  if name=='玩法_arena_start': s.clock+=1.72
  return value
 f.recognize=recognize
 with pytest.raises(RuntimeError,match='过期'): f.run(p)
 assert l.snapshot()['actions']==[]

 s2,f2,p2,j2,l2=make(); original2=s2.recognize
 def recognize_slow(name,image):
  value=original2(name,image)
  if name=='玩法_arena_start': s2.clock+=2.1
  return value
 f2.recognize=recognize_slow
 result=f2.run(p2)
 assert result['state']=='checked_unverified' and l2.snapshot()['actions']==[] and not s2.failure

def test_journal_accepts_settlement_without_calling_it_reward(tmp_path):
 from ninja_daily.journal import Journal
 j=Journal(tmp_path); request={'tasks':['arena'],'budgets':{'rice':1}}
 run=j.start_run(request)
 receipt=j.record_receipt('arena',b'score-frame','settlement')
 assert receipt['label']=='settlement'
 assert Journal(tmp_path).data['receipts'][0]['label']=='settlement'

def test_duel_policy_dispatches_closed_callback_and_runtime_cap():
 from ninja_daily.policy import prepare_task
 from ninja_daily.runtime import gameplay_task_cap
 for task in ['arena','3v3','narrow']:
  item=prepare_task('vendor/mr3a',task,{'最多完成局数':'3'},{'rice':3})
  assert item['state']=='ready'
  action=item['overrides'][item['entry']]['action']['param']
  assert action['custom_action']=='GameplayFlow'
  assert action['custom_action_param']=={'task':task,**item['gameplay']}
  assert gameplay_task_cap(item['gameplay'])>=1800


def test_hall_closed_3v3_reads_daily_panel_before_skipping_matching():
 s,f,p,j,l=make('3v3'); s.scenes['duel'].add('3v3_closed');s.scenes['3v3'].add('3v3_daily_closed')
 result=f.run(p)
 assert result['state']=='skipped'
 assert ('duel','3v3_entry') in s.calls and not any(n=='3v3_join' for _,n in s.calls)
 assert len([e for e in result['evidence'] if e.get('kind')=='objective_check'])==1

def test_arena_scroll_reveals_bottom_without_touching_purchase_buttons():
 s,f,p,j,l=make(); s.scenes['prep'].discard('extras_bottom'); s.scenes['prep'].add('arena_scroll')
 s.scenes['bottom']={'arena_prep','arena_start','ordinary_rice','extras_bottom','extras_clear','arena_scroll_up','back'}
 # Real list scroll is upwards to reveal lower rows, >= 180 px; the short
 # down-swipe used for player slide cannot implement a list scan.
 scrolls=[]
 def swipe(x,y,x2,y2,ms):
  scrolls.append((s.scene,y2-y,ms))
  if s.scene=='prep' and y2-y<=-180: s.scene='bottom'
  elif s.scene=='bottom' and y2-y>=180: s.scene='prep'
  else: raise AssertionError('wrong-direction/too-short list swipe')
  return True
 s.swipe=swipe; s.transitions[('bottom','arena_start')]='run'
 result=f.run(p)
 assert result['state']=='completed' and len(scrolls)==3

def test_uncertain_arena_start_reservation_is_retained_and_not_retried():
 s,f,p,j,l=make(); original=s.click
 def click(x,y):
  if s.scene=='prep': s.calls.append(('prep','uncertain')); return False
  return original(x,y)
 s.click=click
 with pytest.raises(RuntimeError,match='不确定'): f.run(p)
 assert len(l.snapshot()['actions'])==1 and not j.receipts

def test_arena_durable_reservation_failure_prevents_actual_start():
 s,f,p,j,l=make()
 def fail(*args): raise RuntimeError('journal disk unavailable')
 l._reserve_callback=fail
 with pytest.raises(RuntimeError,match='journal disk'): f.run(p)
 assert ('prep','arena_start') not in s.calls

def test_queue_timeout_cancels_only_fresh_matching_control():
 s,f,p,j,l=make('narrow'); s.scenes['queue']={'narrow_queue','queue_cancel'}
 s.transitions[('narrow','narrow_start')]='queue'; s.transitions[('queue','queue_cancel')]='narrow'
 result=f.run(p)
 assert result['state']=='checked_unverified' and s.scene=='home'
 assert s.calls.count(('queue','queue_cancel'))==1

def test_narrow_initial_talent_selection_is_bounded_and_deterministic():
 s,f,p,j,l=make('narrow'); s.scenes['narrow'].add('narrow_talents')
 s.scenes['talents']={'talent_page','talent_free','talent_select','talent_name'}
 s.transitions.update({('narrow','narrow_talents'):'talents',('talents','talent_select'):'narrow'})
 assert f.run(p)['state']=='completed'
 assert s.calls.count(('talents','talent_select'))==1

def test_battle_reproof_rejects_new_death_before_movement():
 s,f,p,j,l=make(); original=s.capture
 s.transitions[('run','jump')]='run'
 def capture():
  # The acknowledged start now has a read-only arrival frame before controls.
  if s.scene=='run' and ('run','jump') in s.calls:s.scenes['run'].add('revive')
  return original()
 s.capture=capture
 assert f.run(p)['state']=='checked_unverified'
 assert [(scene,target) for scene,target in s.calls if scene=='run']==[('run','jump')]

def test_arena_runner_jump_then_boss_flip_follow_actual_hud_implications():
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make(); s.scene='r1'
 for scene in ('r1','r2','r3'): s.scenes[scene]={'hud','jump','slide'}
 s.scenes['r4']={'hud','boss_hud','flip'}
 s.transitions.update({('r1','jump'):'r2',('r2','jump'):'r3',('r3','jump'):'r4',('r4','flip'):'score'})
 BattleFlow(f).run('arena',seconds=10)
 assert s.calls==[('r1','jump'),('r2','jump'),('r3','jump'),('r4','flip')]
 assert j.receipts[0]['label']=='settlement'

def test_boss_skills_record_attempts_without_asserting_activation():
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make(); s.scene='boss'
 s.scenes['boss']={'hud','boss_hud','ultimate','weapon_left'}
 s.scenes['boss2']=set(s.scenes['boss'])
 s.transitions.update({('boss','ultimate'):'boss2',('boss2','weapon_left'):'score'})
 BattleFlow(f).run('arena')
 evidence=next(x for x in f.evidence if x['kind']=='basic_attempts')
 assert evidence['attempts']=={'ultimate':1,'weapon_left':1} and evidence['activated'] is False

def test_death_skip_is_not_completion_without_settlement():
 s,f,p,j,l=make(); s.scenes['dead']={'death','death_skip'}
 s.scenes['unknown']=set(); s.transitions.update({('run','jump'):'dead',('dead','death_skip'):'unknown'})
 assert f.run(p)['state']=='checked_unverified' and not j.receipts
 assert ('dead','death_skip') in s.calls

def test_missing_journal_leaves_settlement_undismissed():
 s,f,p,j,l=make('narrow'); f.journal=None
 assert f.run(p)['state']=='checked_unverified'
 assert ('score','settlement_dismiss') not in s.calls

def test_death_with_revive_offer_can_only_skip_once_and_then_settle():
 s,f,p,j,l=make(); s.scenes['dead']={'death','revive','death_skip','hud','jump'}
 s.transitions.update({('run','jump'):'dead',('dead','death_skip'):'score'})
 assert f.run(p)['state']=='completed'
 assert [target for scene,target in s.calls if scene=='dead']==['death_skip']

def test_death_skip_that_does_not_dismiss_never_repeats():
 s,f,p,j,l=make(); s.scenes['dead']={'death','death_skip'}
 s.transitions.update({('run','jump'):'dead',('dead','death_skip'):'dead'})
 assert f.run(p)['state']=='checked_unverified'
 assert s.calls.count(('dead','death_skip'))==1

def test_visible_friend_overlay_prevents_combat_actions():
 s,f,p,j,l=make(); s.scenes['run'].add('friend_overlay')
 assert f.run(p)['state']=='checked_unverified'
 assert not any(scene=='run' for scene,_ in s.calls)

@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay'])
def test_death_skip_does_not_touch_a_second_overlay(hazard):
 s,f,p,j,l=make(); s.scenes['dead']={'death','death_skip',hazard}
 s.transitions.update({('run','jump'):'dead',('dead','death_skip'):'score'})
 assert f.run(p)['state']=='checked_unverified'
 assert ('dead','death_skip') not in s.calls

def test_narrow_waits_single_card_animation_then_selects_each_new_draft_once():
 s,f,p,j,l=make('narrow'); s.scenes['narrow'].add('narrow_talents')
 s.scenes['talents1']={'talent_page','talent_free','talent_select','talent_name'}
 s.scenes['animation']={'talent_animation'}
 s.scenes['talents2']={'talent_page','talent_free','talent_select','talent_name'}
 s.transitions.update({('narrow','narrow_talents'):'talents1',('talents1','talent_select'):'animation',('talents2','talent_select'):'narrow'})
 recognize=s.recognize
 def names(name,image):
  value=recognize(name,image)
  if value and name=='玩法_talent_name': value.filtered_results=[SimpleNamespace(text=image)]
  return value
 f.recognize=names
 def pause():
  s.pause()
  if s.scene=='animation': s.scene='talents2'
 f.pause=pause
 assert f.run(p)['state']=='completed'
 assert [scene for scene,target in s.calls if target=='talent_select']==['talents1','talents2']

def test_narrow_same_draft_staying_visible_does_not_select_twice():
 s,f,p,j,l=make('narrow'); s.scenes['narrow'].add('narrow_talents')
 s.scenes['talents']={'talent_page','talent_free','talent_select','talent_name'}
 s.transitions.update({('narrow','narrow_talents'):'talents',('talents','talent_select'):'talents'})
 recognize=s.recognize
 def names(name,image):
  value=recognize(name,image)
  if value and name=='玩法_talent_name': value.filtered_results=[SimpleNamespace(text='first card')]
  return value
 f.recognize=names
 assert f.run(p)['state']=='checked_unverified'
 assert s.calls.count(('talents','talent_select'))==1


def selector(s, locked=False):
 s.scenes['match'].discard('3v3_selected_difficult')
 s.scenes['difficulty']={'3v3_difficulty_page','3v3_difficulty_confirm',
  '3v3_difficult_locked' if locked else '3v3_difficult_available','3v3_difficult_select'}
 s.scenes['selected']={'3v3_difficulty_page','3v3_difficult_checked','3v3_difficulty_confirm'}
 s.scenes['difficult_match']=s.scenes['match']|{'3v3_selected_difficult'}
 s.transitions.update({('match','3v3_difficulty_open'):'difficulty',
  ('difficulty','3v3_difficult_select'):'selected',('selected','3v3_difficulty_confirm'):'difficult_match',
  ('difficult_match','3v3_join'):'ready'})


def beginner_selector(s):
 s.scenes['match'].discard('3v3_selected_beginner')
 s.scenes['match'].add('3v3_selected_difficult')
 s.scenes['difficulty']={'3v3_difficulty_page','3v3_difficulty_confirm',
  '3v3_beginner_available','3v3_beginner_select'}
 s.scenes['selected']={'3v3_difficulty_page','3v3_beginner_checked','3v3_difficulty_confirm'}
 s.scenes['beginner_match']=s.scenes['match']-{'3v3_selected_difficult'}|{'3v3_selected_beginner'}
 s.transitions.update({('match','3v3_difficulty_open'):'difficulty',
  ('difficulty','3v3_beginner_select'):'selected',('selected','3v3_difficulty_confirm'):'beginner_match',
  ('beginner_match','3v3_join'):'ready'})


def test_3v3_locked_current_rank_never_joins():
 s,f,p,j,l=make('3v3'); selector(s,locked=True)
 result=f.run(p)
 assert result['state']=='checked_unverified' and '段位' in result['reason'] and '困难' in result['reason']
 assert not any(target=='3v3_join' for _,target in s.calls) and f.starts==0
 assert ('difficulty','3v3_difficult_select') not in s.calls


def test_3v3_available_difficulty_is_selected_confirmed_and_reproved_before_join():
 s,f,p,j,l=make('3v3'); selector(s)
 assert f.run(p)['state']=='completed'
 assert [c for c in s.calls if not c[1].startswith('3v3_daily_')][3:7]==[('match','3v3_difficulty_open'),('difficulty','3v3_difficult_select'),
  ('selected','3v3_difficulty_confirm'),('difficult_match','3v3_join')]


def test_3v3_beginner_change_is_identified_selected_confirmed_and_reproved_before_join():
 s,f,p,j,l=make('3v3',options={}); beginner_selector(s)
 assert f.run(p)['state']=='completed'
 assert [c for c in s.calls if not c[1].startswith('3v3_daily_')][3:7]==[('match','3v3_difficulty_open'),('difficulty','3v3_beginner_select'),
  ('selected','3v3_difficulty_confirm'),('beginner_match','3v3_join')]


def test_3v3_beginner_selector_unknown_state_never_selects_or_joins():
 s,f,p,j,l=make('3v3',options={}); beginner_selector(s)
 s.scenes['difficulty'].discard('3v3_beginner_available')
 result=f.run(p)
 assert result['state']=='checked_unverified'
 assert not any(target in ('3v3_beginner_select','3v3_join') for _,target in s.calls)


def test_3v3_beginner_actual_selection_frame_change_never_selects_or_joins():
 s,f,p,j,l=make('3v3',options={}); beginner_selector(s); capture=s.capture; count=0
 def changed():
  nonlocal count
  if s.scene=='difficulty':
   count+=1
   if count==2: s.scenes['difficulty'].discard('3v3_beginner_available')
  return capture()
 s.capture=changed
 assert f.run(p)['state']=='checked_unverified'
 assert not any(target in ('3v3_beginner_select','3v3_join') for _,target in s.calls)


@pytest.mark.parametrize('options,selected',[
 ({'难度':'困难四图'},'3v3_selected_difficult'),({},'3v3_selected_beginner')])
def test_3v3_actual_join_frame_losing_selected_difficulty_never_joins(options,selected):
 s,f,p,j,l=make('3v3',options=options); capture=s.capture; count=0
 def changed():
  nonlocal count
  if s.scene=='match':
   count+=1
   if count>=2: s.scenes['match'].discard(selected)
  return capture()
 s.capture=changed
 assert f.run(p)['state']=='checked_unverified'
 assert not any(target=='3v3_join' for _,target in s.calls)


def test_3v3_actual_selection_frame_losing_availability_never_selects_or_joins():
 s,f,p,j,l=make('3v3'); selector(s); capture=s.capture; count=0
 def changed():
  nonlocal count
  if s.scene=='difficulty':
   count+=1
   if count==2:
    s.scenes['difficulty'].discard('3v3_difficult_available')
    s.scenes['difficulty'].add('3v3_difficult_locked')
  return capture()
 s.capture=changed
 assert f.run(p)['state']=='checked_unverified'
 assert not any(target in ('3v3_join','3v3_difficult_select') for _,target in s.calls)


def test_3v3_safe_staging_return_uses_only_exact_leave_team_confirmation():
 from ninja_daily.visual_flow import FlowStopped
 s,f,p,j,l=make('3v3'); f.three_v_three_return_safe=True; s.scene='match'
 s.scenes['leave_dialog']={'3v3_leave_team_dialog','3v3_leave_team_confirm'}
 s.transitions.update({('match','back'):'3v3',('3v3','back'):'leave_dialog',
  ('leave_dialog','3v3_leave_team_confirm'):'duel'})
 f.home('3v3')
 assert s.scene=='home'
 assert s.calls==[('match','back'),('3v3','back'),('leave_dialog','3v3_leave_team_confirm'),('duel','back')]


def test_3v3_settled_run_confirms_exact_leave_team_dialog_on_home_path():
 s,f,p,j,l=make('3v3',options={})
 s.scenes['leave_dialog']={'3v3_leave_team_dialog','3v3_leave_team_confirm'}
 s.transitions.update({('3v3','back'):'leave_dialog',('leave_dialog','3v3_leave_team_confirm'):'duel'})
 result=f.run(p)
 assert result['state']=='completed' and s.scene=='home'
 assert s.calls.count(('leave_dialog','3v3_leave_team_confirm'))==1


def test_3v3_never_queued_locked_route_returns_through_exact_leave_team_dialog():
 s,f,p,j,l=make('3v3'); selector(s,locked=True)
 s.scenes['difficulty'].add('back')
 s.scenes['leave_dialog']={'3v3_leave_team_dialog','3v3_leave_team_confirm'}
 s.transitions.update({('difficulty','back'):'match',('3v3','back'):'leave_dialog',
  ('leave_dialog','3v3_leave_team_confirm'):'duel'})
 result=f.run(p)
 assert result['state']=='checked_unverified' and s.scene=='home'
 assert ('leave_dialog','3v3_leave_team_confirm') in s.calls
 assert not any(target in ('3v3_join','3v3_difficult_select') for _,target in s.calls)


def test_3v3_unsafe_or_ongoing_route_never_confirms_leave_team_dialog():
 from ninja_daily.visual_flow import FlowStopped
 s,f,p,j,l=make('3v3'); f.three_v_three_return_safe=False; s.scene='leave_dialog'
 s.scenes['leave_dialog']={'3v3_leave_team_dialog','3v3_leave_team_confirm'}
 s.transitions[('leave_dialog','3v3_leave_team_confirm')]='duel'
 with pytest.raises(FlowStopped): f.home('3v3')
 assert not s.calls


@pytest.mark.parametrize('task',['arena','3v3','narrow'])
@pytest.mark.parametrize('priority',['settlement','loading','cut_in','opponent_wait','intro','card_shop'])
def test_actual_action_frame_priority_hands_back_without_movement(task,priority):
 from ninja_daily.combat import BattleFlow
 s,f,p,j,l=make(task); s.scene='run'; capture=s.capture; count=0
 s.transitions[('run','jump')]='run'
 name=task+'_settlement' if priority=='settlement' else task+'_intro' if priority=='intro' else priority
 s.scenes['priority']={'hud','jump','slide',name}
 if priority=='card_shop':
  s.scenes['priority'].add('card_shop_pass'); BOX['card_shop_pass']=(140,500,20,20)
  s.transitions[('priority','card_shop_pass')]='score'
 # Old implementation is allowed to make the wrong movement, so assertions
 # detect the bug instead of an incidental fake-session exception.
 s.transitions[('priority','jump')]='score'
 def changed():
  nonlocal count
  if s.scene=='run':
   count+=1
   if count==2: s.scene='priority'
  return capture()
 s.capture=changed
 def pause():
  s.pause()
  if s.scene=='priority' and priority not in ('settlement','card_shop'): s.scene='score'
 f.pause=pause
 BattleFlow(f).run(task,seconds=5,intro=(task+'_intro',))
 assert not any(scene=='priority' and target in ('jump','slide','flip','ultimate','weapon_left') for scene,target in s.calls)
 assert len(j.receipts)==1
 assert j.receipts[0]['image']==('priority' if priority=='settlement' else 'score')
 assert s.calls==[('run','jump')]+([('priority','card_shop_pass')] if priority=='card_shop' else [])


@pytest.mark.parametrize('priority',['loading','cut_in','opponent_wait','card_shop'])
def test_persistent_actual_action_frame_priority_is_bounded_without_combat(priority):
 from ninja_daily.combat import BattleFlow
 from ninja_daily.visual_flow import FlowStopped
 s,f,p,j,l=make(); s.scene='run'; capture=s.capture; count=0
 def changed():
  nonlocal count
  count+=1
  if count==1: s.scenes['run'].add(priority)
  return capture()
 s.capture=changed
 with pytest.raises(FlowStopped): BattleFlow(f).run('arena',seconds=3)
 assert not s.calls and not j.receipts


@pytest.mark.parametrize('action,page',[('death_skip','death'),('card_shop_pass','card_shop')])
@pytest.mark.parametrize('hazard',['pause_dialog','unknown_dialog','friend_overlay'])
def test_actual_skip_or_shop_frame_rejects_new_higher_overlay(action,page,hazard):
 s,f,p,j,l=make(); s.scenes['special']={page,action}; BOX['card_shop_pass']=(140,500,20,20)
 s.transitions.update({('run','jump'):'special',('special',action):'score'})
 capture=s.capture; count=0
 def changed():
  nonlocal count
  if s.scene=='special':
   count+=1
   if count==2: s.scenes['special'].add(hazard)
  return capture()
 s.capture=changed
 assert f.run(p)['state']=='checked_unverified'
 assert ('special',action) not in s.calls and not j.receipts
