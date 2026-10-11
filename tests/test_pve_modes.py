"""PVE protocol tests: a scene accepts only specifically authorized gestures."""
from types import SimpleNamespace
import json
from pathlib import Path
import pytest
from ninja_daily.gameplay import resolve_gameplay

# Scene rows represent the original complete predicates. Their leaf observations
# remain available when production reads that same graph a leaf at a time.
_pve_graph=json.loads((Path(__file__).resolve().parents[1]/'vendor/mr3a/resource/pipeline/公共周常.json').read_text('utf8'))
_row_leaves={name.removeprefix('玩法_'):{leaf.removeprefix('玩法_') for leaf in node['recognition']['param']['all_of']}
             for name,node in _pve_graph.items() if name.startswith(('玩法_bounty_row_bounty_','玩法_bounty_row_slot_1_bounty_'))}

class Session:
 def __init__(self):
  self.scene='home'; self.scenes={}; self.texts={}; self.transitions={}; self.calls=[]; self.clock=0; self.frame_at=0; self.names={}; self.cancel=False; self.failure=''
 def ready(self,gesture=False):
  if self.cancel or self.failure: raise RuntimeError(self.failure or '已停止')
  if gesture and self.clock-self.frame_at>2: raise RuntimeError('截图已过期')
 def capture(self): self.ready(); self.frame_at=self.clock; return self.scene
 def recognize(self,name,image):
  n=name.removeprefix('玩法_')
  if n=='pve_navigation_guard':
   return SimpleNamespace(hit=bool({'friend_overlay','pause_dialog','unknown_dialog','pve_revive','relay_selector'} & self.scenes[image]))
  if n=='arena_battle_text_guard':
   return SimpleNamespace(hit=bool({'pause_dialog','unknown_dialog','death','pve_revive','revive','loading'} & self.scenes[image]),box=(1,1,10,10))
  if n.startswith('pve_navigation_'):n=n.removeprefix('pve_navigation_')
  if n.startswith('pve_fast_'):n=n.removeprefix('pve_fast_')
  implied=any(row in self.scenes[image] and n in leaves for row,leaves in _row_leaves.items())
  if n not in self.scenes[image] and not implied: return SimpleNamespace(hit=False,box=None)
  if n not in self.names: self.names[n]=len(self.names)
  i=self.names[n]; box=(10+(i%30)*40,100+(i//30)*40,20,20)
  return SimpleNamespace(hit=True,box=box,filtered_results=[SimpleNamespace(text=self.texts.get((image,n),n))])
 def click(self,x,y):
  self.ready(True); n=next(n for n,i in self.names.items() if (20+(i%30)*40,110+(i//30)*40)==(x,y))
  key=(self.scene,n); assert key in self.transitions,('unsafe gesture',key)
  self.calls.append(key); self.scene=self.transitions[key]; return True
 def swipe(self,*args): return self.click(*args[:2])
 def pause(self): self.clock+=.4
 def block_gestures(self,reason): self.failure=reason

class Journal:
 def __init__(self): self.receipts=[]
 def record_receipt(self,task,image,label):
  value=dict(task=task,image=image,label=label); self.receipts.append(value); return value

def make(task='bounty'):
 from ninja_daily.pve_modes import PveFlow
 s=Session(); j=Journal()
 opts={'执行方式':'加入公开队伍（实验）'} if task in ('bounty','treasure') else {}
 p={'task':task,**resolve_gameplay(task,opts)}
 mode='summon' if task.startswith('weekly_summon') else task
 grade='SS+' if task.endswith('ssplus') else 'S'
 ident='bounty_A_刀疤蝠' if task=='bounty' else ('summon_'+grade if mode=='summon' else 'treasure_凡品_神炎国')
 counter='summon_'+grade if mode=='summon' else ('treasure_凡品' if task=='treasure' else 'bounty')
 s.scenes={'home':{'home','home_gathering'},'gathering':{'gathering','left_endpoint','gathering_bounty','treasure_entry','back'},
  'parent':{'bounty_parent','daily_card','summon_entry','back'},
  'lobby':{mode+'_lobby',counter+'_count',mode+'_join_'+ident,mode+'_row_'+ident,'back','summon_unlocked','filter_S_on','filter_SS+_off','filter_S_off','filter_SS+_on'},
  'room':{mode+'_room',mode+'_room_'+ident,mode+'_prepare'},
  'run':{'hud','jump','slide'},'reward':{task+'_settlement','pve_reward','reward_dismiss'},
  'rank':{mode+'_ranking',mode+'_rank_dismiss'},
  'after':{mode+'_lobby',counter+'_count','back','summon_unlocked','filter_S_on','filter_SS+_off','filter_S_off','filter_SS+_on'},
  'treasure':{'treasure_main','treasure_find','back',counter+'_count'}}
 s.texts[('lobby',counter+'_count')]='1'; s.texts[('after',counter+'_count')]='0'; s.texts[('treasure',counter+'_count')]='1'
 s.transitions={('home','home_gathering'):'gathering',('gathering','gathering_bounty'):'parent',('parent','daily_card'):'lobby',('parent','summon_entry'):'lobby',
  ('lobby',mode+'_join_'+ident):'room',('room',mode+'_prepare'):'run',('run','jump'):'reward',('reward','reward_dismiss'):'rank',('rank',mode+'_rank_dismiss'):'after',
  ('after','back'):'parent' if task!='treasure' else 'treasure',('lobby','back'):'parent',('parent','back'):'gathering',('gathering','back'):'home',('treasure','back'):'gathering',
  ('gathering','treasure_entry'):'treasure',('treasure','treasure_find'):'lobby'}
 if task=='treasure':
  for scene in ('lobby','after'):
   for q in ('珍品','绝品'):
    s.scenes[scene].add('treasure_'+q+'_count'); s.texts[(scene,'treasure_'+q+'_count')]='0'
 f=PveFlow(s,s.recognize,journal=j,pause=s.pause,now=lambda:s.clock)
 return s,f,p,j,mode,ident,counter

@pytest.mark.parametrize('task',['bounty','weekly_summon','weekly_summon_ssplus','treasure'])
def test_public_complete_chain_requires_reward_and_counter_decrement(task):
 s,f,p,j,mode,ident,counter=make(task); r=f.run(p)
 assert r['state']=='completed' and s.scene=='home'
 assert [x['label'] for x in j.receipts]==['settlement','reward']
 assert all(x['task']==task for x in j.receipts)
 assert any(x.get('completed_runs')==1 for x in r['evidence'])

@pytest.mark.parametrize('task',['bounty','weekly_summon','weekly_summon_ssplus','treasure'])
@pytest.mark.parametrize('defect',['room','count','reward'])
def test_public_proof_failure_is_not_completion(task,defect):
 s,f,p,j,mode,ident,counter=make(task)
 if defect=='room': s.scenes['room'].remove(mode+'_room_'+ident)
 if defect=='count': s.texts[('after',counter+'_count')]='1'
 if defect=='reward': s.scenes['reward'].remove('pve_reward')
 r=f.run(p); assert r['state']=='checked_unverified'
 if defect=='room': assert ('room',mode+'_prepare') not in s.calls
 if defect=='reward': assert ('reward','reward_dismiss') not in s.calls

def test_s_and_ssplus_are_independent_and_cross_grade_callback_rejected():
 from ninja_daily.gameplay import validate_callback_plan
 from ninja_daily.catalog import load_catalog
 c={x['id']:x for x in load_catalog('vendor/mr3a')}
 for task,grade in [('weekly_summon','S'),('weekly_summon_ssplus','SS+')]:
  assert c[task]['supported'] and c[task]['options']['召令等级']==[grade]
  p={'task':task,**resolve_gameplay(task,{})}
  with pytest.raises(ValueError): validate_callback_plan({**p,'grade':'S' if grade=='SS+' else 'SS+'})

def test_empty_queue_uses_refresh_cooldown_not_join_attempts():
 s,f,p,j,mode,ident,counter=make(); s.scenes['lobby']={'bounty_lobby','bounty_count','bounty_empty','bounty_refresh','back'}
 s.transitions[('lobby','bounty_refresh')]='lobby'; r=f.run(p)
 assert r['state']=='checked_unverified' and not j.receipts and s.scene=='home'
 assert 1<=sum(n=='bounty_refresh' for _,n in s.calls)<=13
 assert not any(n.startswith('bounty_join') for _,n in s.calls)

def test_pending_join_waits_for_late_room_before_refresh():
 s,f,p,j,mode,ident,counter=make(); s.transitions[('lobby','bounty_join_'+ident)]='pending'
 s.scenes['pending']={'bounty_lobby','bounty_cooldown'}; old=s.pause
 def pause():
  old()
  if s.scene=='pending' and s.clock>4: s.scene='room'
 f.pause=pause
 assert f.run(p)['state']=='completed'
 assert sum(n.startswith('bounty_join') for _,n in s.calls)==1

@pytest.mark.parametrize('hazard',['death','pve_revive','friend_overlay','unknown_dialog'])
def test_public_interrupted_combat_stops_without_reward(hazard):
 s,f,p,j,*_=make(); s.scenes['run'].add(hazard)
 assert f.run(p)['state']=='checked_unverified' and not j.receipts
 assert not any(scene=='run' for scene,_ in s.calls)

def test_treasure_absent_entry_scans_finitely_and_returns_home():
 s,f,p,j,*_=make('treasure'); s.scenes['gathering'].remove('treasure_entry')
 s.scenes['gathering'].update({'right_endpoint'})
 assert f.run(p)['state']=='skipped' and s.scene=='home' and not j.receipts

def test_unknown_summon_qualification_is_not_join_permission():
 s,f,p,j,*_=make('weekly_summon'); s.scenes['lobby'].remove('summon_unlocked')
 assert f.run(p)['state']=='checked_unverified'
 assert not any('join_' in n for _,n in s.calls)

def test_pve_dispatch_uses_bounded_callback_and_preserves_old_defaults():
 from ninja_daily.policy import prepare_task
 for task in ['bounty','treasure','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss']:
  opts={'执行方式':'加入公开队伍（实验）'} if task in ('bounty','treasure') else {}
  item=prepare_task('vendor/mr3a',task,opts,{})
  assert item['state']=='ready'
  assert item['overrides'][item['entry']]['action']['param']['custom_action']=='GameplayFlow'
 for opts in [{},{'执行方式':'公开队伍试运行'}]:
  assert 'trial' in prepare_task('vendor/mr3a','bounty',opts,{})

def family(task='weekly_prepare',runs=3,earned=False):
 from ninja_daily.pve_modes import PveFlow
 s=Session(); j=Journal(); p={'task':task,**resolve_gameplay(task,{'最多完成局数':str(runs)})}
 s.scenes={'home':{'home','home_family'},'family':{'family_home','family_right','back','family_return'},
  'adventure':{'family_adventure','family_portal','back','family_return'},'main':{'family_main','prepare_entry','abyss_entry','abyss_closed','back'}}
 s.transitions={('home','home_family'):'family',('family','family_right'):'adventure',('adventure','family_portal'):'main',
  ('main','back'):'adventure',('adventure','back'):'family',('family','back'):'home',('adventure','family_return'):'home',('family','family_return'):'home',('main','prepare_entry'):'level0'}
 levels=['拯救神木','逃离森林','消灭蝙蝠']
 for i,level in enumerate(levels):
  scene='level'+str(i); panel='panel'+str(i); run='run'+str(i); score='score'+str(i); after='after'+str(i); ap='ap'+str(i)
  base={'prepare_lobby','prepare_title_'+level,'prepare_progress','prepare_rewards','prepare_challenge','back'}|{'prepare_slot_'+str(k)+'_'+v for k,v in enumerate(levels)}
  s.scenes[scene]=set(base); s.scenes[after]=set(base)
  for current in (scene,after):
   s.texts[(current,'prepare_progress')]='0' if current==scene else '7'
   s.transitions[(current,'prepare_rewards')]=panel if current==scene else ap
   s.transitions[(current,'back')]='main'
   for k,v in enumerate(levels): s.transitions[(current,'prepare_slot_'+str(k)+'_'+v)]='level'+str(k)
  for current in (panel,ap):
   s.scenes[current]={'prepare_reward_panel','prepare_title_'+level,'prepare_reward_close'}
   if earned: s.scenes[current].add('prepare_all_claimed')
   for row in range(2):
    node='prepare_reward_fraction_'+str(row); s.scenes[current].add(node)
    s.texts[(current,node)]=('0' if current==panel else '7')+'/'+('70' if row==0 else '130')
    s.scenes[current].add('prepare_claimed_'+str(row) if earned else 'prepare_claim_'+str(row))
   s.transitions[(current,'prepare_reward_close')]=scene if current==panel else after
  s.scenes[run]={'hud','jump','slide'}; s.scenes[score]={'weekly_prepare_settlement','prepare_contribution','prepare_continue'}
  s.texts[(score,'prepare_contribution')]='7'
  s.transitions[(scene,'prepare_challenge')]=run; s.transitions[(run,'jump')]=score; s.transitions[(score,'prepare_continue')]=after
 f=PveFlow(s,s.recognize,journal=j,pause=s.pause,now=lambda:s.clock)
 return s,f,p,j

def repeating_family(runs=3,contributions=(7,7,7),thresholds=(70,130)):
 s,f,p,j=family(runs=runs)
 for i,contribution in enumerate(contributions):
  after='after'+str(i); panel='ap'+str(i)
  s.texts[('score'+str(i),'prepare_contribution')]=str(contribution)
  s.texts[(after,'prepare_progress')]=str(contribution)
  s.transitions[(after,'prepare_challenge')]='run'+str(i)
  for row,threshold in enumerate(thresholds):
   s.texts[('panel'+str(i),'prepare_reward_fraction_'+str(row))]='0/'+str(threshold)
   s.texts[(panel,'prepare_reward_fraction_'+str(row))]=str(contribution)+'/'+str(threshold)
   reward='reward'+str(i)+'_'+str(row)
   s.scenes[reward]={'prepare_reward','prepare_reward_dismiss'}
   s.transitions[(panel,'prepare_claim_'+str(row))]=reward
   s.transitions[(reward,'prepare_reward_dismiss')]=panel
 original=s.click
 def click(x,y):
  ok=original(x,y); scene,target=s.calls[-1]
  if scene.startswith('after') and target=='prepare_challenge':
   i=int(scene[-1]); value=int(s.texts[(scene,'prepare_progress')])+contributions[i]
   s.texts[(scene,'prepare_progress')]=str(value)
   for row,threshold in enumerate(thresholds):
    s.texts[('ap'+str(i),'prepare_reward_fraction_'+str(row))]=str(value)+'/'+str(threshold)
  if scene.startswith('ap') and target.startswith('prepare_claim_'):
   s.scenes[scene].remove(target); s.scenes[scene].add(target.replace('claim_','claimed_'))
   if {'prepare_claimed_0','prepare_claimed_1'}<=s.scenes[scene]: s.scenes[scene].add('prepare_all_claimed')
  return ok
 s.click=click
 return s,f,p,j


def test_prepare_three_challenges_preserve_partial_progress_not_weekly_completion():
 s,f,p,j=repeating_family(); r=f.run(p)
 assert r['state']=='checked_unverified' and s.scene=='home'
 assert sum(n=='prepare_challenge' for _,n in s.calls)==3
 assert len(j.receipts)==3 and all(x['label']=='settlement' for x in j.receipts)
 progress=[e for e in r['evidence'] if e.get('kind')=='progress']
 assert [(e['level'],e['before'],e['after']) for e in progress]==[
  ('拯救神木',0,7),('拯救神木',7,14),('拯救神木',14,21)]

def test_family_retry_returns_from_known_preparation_before_restarting():
 s,f,p,j=family(earned=True);s.scene='level0'
 result=f.run(p)
 assert result['state']=='completed' and s.scene=='home'
 assert s.calls[0]==('level0','back') and not any(n=='prepare_challenge' for _,n in s.calls)

def test_family_retry_never_backs_out_through_an_invitation():
 s,f,p,j=family();s.scene='level0';s.scenes['level0'].add('friend_overlay')
 assert f.run(p)['state']=='checked_unverified'
 assert not s.calls and not j.receipts
 assert not any(n.startswith('prepare_claim_') for _,n in s.calls)

def test_prepare_repeats_until_both_rewards_claimed_then_advances_to_next_level():
 s,f,p,j=repeating_family(runs=10,thresholds=(7,14)); r=f.run(p)
 assert r['state']=='completed' and s.scene=='home'
 progress=[e for e in r['evidence'] if e.get('kind')=='progress']
 assert [(e['level'],e['before'],e['after']) for e in progress]==[
  ('拯救神木',0,7),('拯救神木',7,14),('逃离森林',0,7),('逃离森林',7,14),('消灭蝙蝠',0,7),('消灭蝙蝠',7,14)]
 assert sum(n=='prepare_challenge' for _,n in s.calls)==6
 assert sum(n.startswith('prepare_claim_') for _,n in s.calls)==6
 assert len([e for e in r['evidence'] if e.get('kind')=='earned_rewards'])==3
 assert len([receipt for receipt in j.receipts if receipt['label']=='settlement'])==6
 assert len([receipt for receipt in j.receipts if receipt['label']=='reward'])==9


def capped_family(runs=3,starts=(126,176,246),ceilings=(130,180,250),contributions=(9,9,9)):
 s,f,p,j=repeating_family(runs=runs,contributions=contributions)
 for i,(start,ceiling) in enumerate(zip(starts,ceilings)):
  s.texts[('level'+str(i),'prepare_progress')]=str(start)
  for row,threshold in enumerate((ceiling//2,ceiling)):
   s.texts[('panel'+str(i),'prepare_reward_fraction_'+str(row))]=str(start)+'/'+str(threshold)
   if row==0 and start>=threshold:
    for scene in ('panel'+str(i),'ap'+str(i)):
     s.scenes[scene].add('prepare_claimed_0')
 original=s.click
 def click(x,y):
  scene=s.scene
  before=int(s.texts[(scene,'prepare_progress')]) if (scene,'prepare_progress') in s.texts else None
  result=original(x,y)
  if s.calls[-1][1]=='prepare_challenge':
   i=int(scene[-1]);value=min(before+contributions[i],ceilings[i])
   s.texts[('after'+str(i),'prepare_progress')]=str(value)
   for row,threshold in enumerate((ceilings[i]//2,ceilings[i])):
    s.texts[('ap'+str(i),'prepare_reward_fraction_'+str(row))]=str(value)+'/'+str(threshold)
  return result
 s.click=click
 return s,f,p,j


def test_prepare_credits_only_proven_dynamic_ceiling_then_claims_and_advances():
 s,f,p,j=capped_family();r=f.run(p)
 assert r['state']=='completed' and s.scene=='home'
 progress=[e for e in r['evidence'] if e.get('kind')=='progress']
 assert [(e['before'],e['after'],e['contribution'],e['credited_delta'],e['ceiling'],e['capped']) for e in progress]==[
  (126,130,9,4,130,True),(176,180,9,4,180,True),(246,250,9,4,250,True)]
 assert sum(n=='prepare_challenge' for _,n in s.calls)==3
 assert sum(n=='prepare_claim_1' for _,n in s.calls)==3
 assert len([e for e in r['evidence'] if e.get('kind')=='earned_rewards'])==3
 assert len([receipt for receipt in j.receipts if receipt['label']=='settlement'])==3
 assert len([receipt for receipt in j.receipts if receipt['label']=='reward'])==6


def test_prepare_exact_increment_keeps_raw_and_credited_contribution_equal():
 s,f,p,j=capped_family(runs=1,starts=(0,0,0));r=f.run(p)
 assert r['state']=='checked_unverified' and s.scene=='home'
 progress=next(e for e in r['evidence'] if e.get('kind')=='progress')
 assert (progress['contribution'],progress['credited_delta'],progress['ceiling'],progress['capped'])==(9,9,130,False)


def test_prepare_exactly_reaching_ceiling_is_an_untruncated_increment():
 s,f,p,j=capped_family(runs=1,starts=(121,176,246));r=f.run(p)
 assert r['state']=='checked_unverified' and s.scene=='home'
 progress=next(e for e in r['evidence'] if e.get('kind')=='progress')
 assert (progress['before'],progress['after'],progress['credited_delta'],progress['capped'])==(121,130,9,False)
 assert ('ap0','prepare_claim_1') in s.calls
 assert sum(e.get('kind')=='earned_rewards' for e in r['evidence'])==1


def test_prepare_truncation_still_claims_both_previously_unclaimed_rows():
 s,f,p,j=capped_family(starts=(0,0,0),ceilings=(5,7,8));r=f.run(p)
 assert r['state']=='completed' and s.scene=='home'
 assert sum(n.startswith('prepare_claim_') for _,n in s.calls)==6
 assert sum(e.get('kind')=='earned_rewards' for e in r['evidence'])==3
 assert len([receipt for receipt in j.receipts if receipt['label']=='reward'])==9


def test_prepare_capped_progress_does_not_replace_claimed_reward_proof():
 s,f,p,j=capped_family();original=s.click
 def click(x,y):
  result=original(x,y)
  if s.calls[-1]==('ap0','prepare_claim_1'):
   s.scenes['ap0'].discard('prepare_claimed_1');s.scenes['ap0'].discard('prepare_all_claimed')
  return result
 s.click=click;r=f.run(p)
 assert r['state']=='checked_unverified' and f.completed==1
 assert ('ap0','prepare_claim_1') in s.calls
 assert not any(e.get('kind')=='earned_rewards' for e in r['evidence'])
 assert sum(n=='prepare_challenge' for _,n in s.calls)==1


@pytest.mark.parametrize('after',[125,126,129,131])
def test_prepare_near_ceiling_wrong_delta_or_backwards_still_stops(after):
 s,f,p,j=capped_family();original=s.click
 def click(x,y):
  result=original(x,y)
  if s.calls[-1]==('level0','prepare_challenge'):s.texts[('after0','prepare_progress')]=str(after)
  return result
 s.click=click;r=f.run(p)
 assert r['state']=='checked_unverified' and '贡献相符' in r['reason']
 assert f.completed==0 and len(j.receipts)==1
 assert not any(n=='prepare_claim_1' for _,n in s.calls)


@pytest.mark.parametrize('fraction',['126/?','126/0','126/'])
def test_prepare_unknown_ceiling_stops_before_challenge(fraction):
 s,f,p,j=capped_family();s.texts[('panel0','prepare_reward_fraction_1')]=fraction
 assert f.run(p)['state']=='checked_unverified'
 assert not any(n=='prepare_challenge' for _,n in s.calls) and not j.receipts


def test_prepare_unknown_ceiling_cannot_be_borrowed_from_another_level():
 s,f,p,j=capped_family(starts=(126,0,246))
 s.scenes['panel1'].add('prepare_claimed_1');s.scenes['panel1'].remove('prepare_reward_fraction_1')
 r=f.run(p)
 assert r['state']=='checked_unverified' and '阈值未知' in r['reason']
 assert f.completed==1 and ('level1','prepare_challenge') not in s.calls


def test_prepare_progress_already_at_ceiling_cannot_credit_zero_from_positive_contribution():
 s,f,p,j=capped_family(starts=(130,176,246))
 s.texts[('panel0','prepare_reward_fraction_1')]='129/130'
 r=f.run(p)
 assert r['state']=='checked_unverified' and '贡献相符' in r['reason']
 assert f.completed==0 and len(j.receipts)==1


def test_prepare_changed_second_reward_threshold_is_not_silently_replaced():
 s,f,p,j=capped_family(runs=1,starts=(0,0,0));original=s.click
 def click(x,y):
  result=original(x,y)
  if s.calls[-1]==('level0','prepare_challenge'):s.texts[('ap0','prepare_reward_fraction_1')]='9/131'
  return result
 s.click=click;r=f.run(p)
 assert r['state']=='checked_unverified' and '阈值变化' in r['reason']
 assert sum(n=='prepare_challenge' for _,n in s.calls)==1


def test_prepare_zero_contribution_stops_new_challenges_but_preserves_settlement():
 s,f,p,j=repeating_family(contributions=(0,7,7)); r=f.run(p)
 assert r['state']=='checked_unverified' and s.scene=='home'
 assert '进展' in r['reason']
 assert sum(n=='prepare_challenge' for _,n in s.calls)==1
 assert len(j.receipts)==1 and j.receipts[0]['label']=='settlement'
 assert any(e.get('started_runs')==1 and e.get('completed_runs')==1 for e in r['evidence'])


def test_prepare_thirty_run_cap_is_global_and_cannot_fake_unearned_rewards():
 s,f,p,j=repeating_family(runs=30,thresholds=(700,1300)); r=f.run(p)
 assert r['state']=='checked_unverified' and s.scene=='home'
 assert sum(n=='prepare_challenge' for _,n in s.calls)==30
 progress=[e for e in r['evidence'] if e.get('kind')=='progress']
 assert len(progress)==30 and progress[-1]['after']==210
 assert {e['level'] for e in progress}=={'拯救神木'}
 assert not any(n.startswith('prepare_claim_') for _,n in s.calls)


def test_prepare_repeated_round_must_recheck_current_progress_before_next_start():
 s,f,p,j=repeating_family(); original=s.capture
 def capture():
  if sum(n=='prepare_challenge' for _,n in s.calls)==1 and s.scene=='after0':
   s.texts[('after0','prepare_progress')]='6'
  return original()
 s.capture=capture; r=f.run(p)
 assert r['state']=='checked_unverified'
 assert sum(n=='prepare_challenge' for _,n in s.calls)==1
 assert len(j.receipts)==1


def test_prepare_selected_total_run_cap_does_not_multiply_by_three():
 s,f,p,j=family(runs=1); assert f.run(p)['state']=='checked_unverified'
 assert sum(n=='prepare_challenge' for _,n in s.calls)==1 and s.scene=='home'

def test_prepare_already_claimed_both_rows_all_three_levels_completes_without_challenges():
 s,f,p,j=family(earned=True); assert f.run(p)['state']=='completed'
 assert not any(n=='prepare_challenge' for _,n in s.calls)

def test_prepare_title_change_before_challenge_never_starts_wrong_level():
 s,f,p,j=family(); original=s.capture
 def capture():
  if s.scene=='level0' and ('panel0','prepare_reward_close') in s.calls:
   s.scenes['level0'].discard('prepare_title_拯救神木')
  return original()
 s.capture=capture
 assert f.run(p)['state']=='checked_unverified' and not j.receipts

def test_prepare_progress_must_match_actual_contribution():
 s,f,p,j=family(); s.texts[('after0','prepare_progress')]='6'
 assert f.run(p)['state']=='checked_unverified' and len(j.receipts)==1

def test_abyss_closed_window_skips_without_waiting_or_joining():
 s,f,p,j=family('weekly_abyss'); assert f.run(p)['state']=='skipped'
 assert s.scene=='home' and s.clock<10 and not j.receipts

def test_abyss_open_public_room_battle_settlement_returns_without_weekly_reward_claim():
 s,f,p,j=family('weekly_abyss',runs=1); s.scenes['main'].remove('abyss_closed');s.scenes['main'].add('abyss_open')
 s.scenes.update({'lobby':{'abyss_lobby','abyss_row_public','abyss_join_public','back'},'room':{'abyss_room','abyss_room_public','abyss_prepare','abyss_cards_open'},
 'battle':{'hud','jump','slide'},'settled':{'weekly_abyss_settlement','abyss_result_dismiss'}})
 s.transitions.update({('main','abyss_entry'):'lobby',('lobby','abyss_join_public'):'room',('room','abyss_prepare'):'battle',('battle','jump'):'settled',
 ('settled','abyss_result_dismiss'):'lobby',('lobby','back'):'main'})
 s.scenes['cards']={'abyss_card_page','abyss_cards_close','abyss_visible_cards_empty'}|{'abyss_slot_'+str(i)+'_empty' for i in range(6)}
 s.transitions.update({('room','abyss_cards_open'):'cards',('cards','abyss_cards_close'):'room'})
 assert f.run(p)['state']=='completed' and s.scene=='home'
 assert [x['label'] for x in j.receipts]==['settlement']

@pytest.mark.parametrize('identity',['bounty_B_青炎剑','bounty_A_鬼头陀'])
def test_general_bounty_accepts_whitelisted_grade_boss_without_character_preflight(identity):
 s,f,p,j,mode,old,counter=make()
 s.scenes['lobby'].difference_update({'bounty_row_'+old,'bounty_join_'+old});s.scenes['lobby'].update({'bounty_row_'+identity,'bounty_join_'+identity})
 s.scenes['room'].remove('bounty_room_'+old);s.scenes['room'].add('bounty_room_'+identity)
 s.transitions[('lobby','bounty_join_'+identity)]='room'
 assert f.run(p)['state']=='completed'
 assert not any('actor' in n for _,n in s.calls)

def test_summon_both_selected_deselects_other_only_after_own_positive_proof():
 s,f,p,j,*_=make('weekly_summon');s.scenes['lobby'].difference_update({'filter_SS+_off','filter_S_off'});s.scenes['lobby'].add('filter_SS+')
 s.scenes['filtered']=s.scenes['lobby']-{'filter_SS+_on'}|{'filter_SS+_off'}
 s.texts[('filtered','summon_S_count')]='1';s.transitions[('lobby','filter_SS+')]='filtered';s.transitions[('filtered','summon_join_summon_S')]='room'
 assert f.run(p)['state']=='completed' and ('lobby','filter_SS+') in s.calls

def test_treasure_counts_popup_is_opened_read_then_closed_before_public_join():
 s,f,p,j,*_=make('treasure')
 for scene in ('lobby','after'):
  s.scenes[scene].difference_update({'treasure_'+q+'_count' for q in ('凡品','珍品','绝品')})
  s.scenes[scene].add('treasure_counts_toggle')
  panel=scene+'_counts';s.scenes[panel]={'treasure_lobby','treasure_counts_panel','treasure_counts_toggle'}|{'treasure_'+q+'_count' for q in ('凡品','珍品','绝品')}
  for q in ('凡品','珍品','绝品'):s.texts[(panel,'treasure_'+q+'_count')]='1' if q=='凡品' and scene=='lobby' else '0'
  s.transitions[(scene,'treasure_counts_toggle')]=panel;s.transitions[(panel,'treasure_counts_toggle')]=scene
 assert f.run(p)['state']=='completed'
 assert ('lobby_counts','treasure_counts_toggle') in s.calls and ('after_counts','treasure_counts_toggle') in s.calls

def test_fresh_public_combat_settlement_is_saved_without_stale_movement():
 s,f,p,j,*_=make();original=s.capture;reads=0
 s.transitions[('run','jump')]='run'
 def capture():
  nonlocal reads
  if s.scene=='run':
   reads+=1
   if reads==2:s.scene='reward'
  return original()
 s.capture=capture
 assert f.run(p)['state']=='completed'
 assert [(scene,target) for scene,target in s.calls if scene=='run']==[('run','jump')] and len(j.receipts)==2

def test_reward_without_battle_never_becomes_completion():
 s,f,p,j,*_=make();s.transitions[('room','bounty_prepare')]='reward'
 assert f.run(p)['state']=='checked_unverified' and not j.receipts

def test_prepare_relay_even_labeled_free_never_gets_clicked():
 s,f,p,j=family();s.scenes['run0'].add('pve_revive')
 assert f.run(p)['state']=='checked_unverified' and not j.receipts
 assert not any(scene=='run0' for scene,_ in s.calls)

def test_pve_callback_without_persistent_journal_keeps_receipt_screen():
 s,f,p,j,*_=make();f.journal=None
 assert f.run(p)['state']=='checked_unverified' and s.scene=='reward'
 assert ('reward','reward_dismiss') not in s.calls

def test_known_navigation_can_settle_through_short_unknown_animation_without_gestures():
 s,f,p,j,*_=make();s.scenes['animation']=set();s.transitions[('home','home_gathering')]='animation';old=s.pause
 def pause():
  old()
  if s.scene=='animation' and s.clock>=1.6:s.scene='gathering'
 f.pause=pause
 assert f.run(p)['state']=='completed'
 assert not any(scene=='animation' for scene,_ in s.calls)

def test_summon_atomic_outcome_reload_does_not_complete_ssplus(tmp_path):
 from ninja_daily.journal import Journal as DurableJournal
 from ninja_daily.retry import retry_request
 request={'tasks':['weekly_summon','weekly_summon_ssplus']}
 journal=DurableJournal(tmp_path);run=journal.start_run(request)
 s,f,p,j,*_=make('weekly_summon');result={'id':'weekly_summon','name':'S',**f.run(p)}
 journal.record_outcome(run['run_id'],result)
 recovered=DurableJournal(tmp_path)
 report=recovered.data['recent_runs'][-1];rows=report['results']
 assert rows[0]['state']=='completed' and rows[1]['id']=='weekly_summon_ssplus' and rows[1]['unstarted']
 assert retry_request(request,report)['tasks']==['weekly_summon_ssplus']

def test_pending_join_transition_allows_only_short_readonly_settling():
 s,f,p,j,mode,ident,counter=make();s.transitions[('lobby','bounty_join_'+ident)]='joining';s.scenes['joining']=set();old=s.pause
 def pause():
  old()
  if s.scene=='joining' and s.clock>=3:s.scene='room'
 f.pause=pause
 assert f.run(p)['state']=='completed'
 assert not any(scene=='joining' for scene,_ in s.calls)

def test_prepare_earned_row_claim_requires_receipt_and_reproof_before_next_row():
 s,f,p,j=family(earned=True)
 s.scenes['panel0'].remove('prepare_all_claimed');s.scenes['panel0'].remove('prepare_claimed_0');s.scenes['panel0'].add('prepare_claim_0')
 s.texts[('panel0','prepare_reward_fraction_0')]='70/70'
 s.scenes['earned_reward']={'prepare_reward','prepare_reward_dismiss'}
 s.scenes['claimed_panel']={'prepare_reward_panel','prepare_reward_close','prepare_title_拯救神木','prepare_claimed_0','prepare_claimed_1','prepare_all_claimed'}
 s.transitions.update({('panel0','prepare_claim_0'):'earned_reward',('earned_reward','prepare_reward_dismiss'):'claimed_panel',('claimed_panel','prepare_reward_close'):'level0'})
 assert f.run(p)['state']=='completed'
 assert sum(n=='prepare_claim_0' for _,n in s.calls)==1
 assert any(x['image']=='earned_reward' and x['label']=='reward' for x in j.receipts)

def test_abyss_six_empty_slots_no_cards_does_not_acquire_or_invent_equipped_state():
 s,f,p,j=family('weekly_abyss')
 s.scene='room';s.scenes['room']={'abyss_room','abyss_cards_open'}
 s.scenes['cards']={'abyss_card_page','abyss_cards_close','abyss_visible_cards_empty'}|{'abyss_slot_'+str(i)+'_empty' for i in range(6)}
 s.transitions.update({('room','abyss_cards_open'):'cards',('cards','abyss_cards_close'):'room'})
 f.capture();f.abyss_cards()
 assert s.scene=='room' and s.calls==[('room','abyss_cards_open'),('cards','abyss_cards_close')]

def test_late_join_to_a_different_supported_grade_and_boss_is_rejected():
 s,f,p,j,*_=make();s.scenes['room'].remove('bounty_room_bounty_A_刀疤蝠');s.scenes['room'].add('bounty_room_bounty_B_青炎剑')
 assert f.run(p)['state']=='checked_unverified'
 assert ('room','bounty_prepare') not in s.calls

def test_treasure_multiple_bosses_and_explicit_shop_pass_do_not_purchase():
 s,f,p,j,*_=make('treasure');s.scenes['run'].update({'boss_hud','weapon_left'})
 s.scenes['shop']={'card_shop','card_shop_pass'};s.scenes['boss2']={'hud','boss_hud','weapon_left','jump'}
 s.transitions.update({('run','weapon_left'):'shop',('shop','card_shop_pass'):'boss2',('boss2','jump'):'reward'})
 assert f.run(p)['state']=='completed'
 assert ('shop','card_shop_pass') in s.calls and len(j.receipts)==2

def test_return_navigation_waits_through_unknown_panel_animation():
 s,f,p,j,*_=make();s.transitions[('after','back')]='return_animation';s.scenes['return_animation']=set();old=s.pause;frames=0
 def pause():
  nonlocal frames
  old()
  if s.scene=='return_animation':
   frames+=1
   if frames>=4:s.scene='parent'
 f.pause=pause
 assert f.run(p)['state']=='completed' and s.scene=='home'
 assert not any(scene=='return_animation' for scene,_ in s.calls)

@pytest.mark.parametrize('changed',[False,True])
def test_abyss_owned_card_equipment_requires_exact_slot_reproof(changed):
 from ninja_daily.visual_flow import FlowStopped
 s,f,p,j=family('weekly_abyss');s.scene='room'
 s.scenes['room']={'abyss_room','abyss_cards_open'}
 s.scenes['cards']={'abyss_card_page','abyss_slot_0_empty','abyss_slot_0','abyss_cards_close'}
 s.scenes['owned']={'abyss_card_page','abyss_owned_cards','abyss_owned_card_name','abyss_owned_card'}
 s.scenes['equip']={'abyss_card_page','abyss_owned_cards','abyss_owned_card_name','abyss_equip'}
 s.scenes['filled']={'abyss_card_page','abyss_cards_close'}|{'abyss_slot_'+str(i)+'_name' for i in range(6)}
 for scene in ('owned','equip'):s.texts[(scene,'abyss_owned_card_name')]='攻击提升'
 for i in range(6):s.texts[('filled','abyss_slot_'+str(i)+'_name')]='攻击提升'
 if changed:s.texts[('filled','abyss_slot_0_name')]='生命提升'
 s.transitions.update({('room','abyss_cards_open'):'cards',('cards','abyss_slot_0'):'owned',('owned','abyss_owned_card'):'equip',('equip','abyss_equip'):'filled',('filled','abyss_cards_close'):'room'})
 f.capture()
 if changed:
  with pytest.raises(FlowStopped,match='卡槽身份'):f.abyss_cards()
  assert s.scene=='filled'
 else:
  f.abyss_cards();assert s.scene=='room'
