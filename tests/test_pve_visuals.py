"""Current private frames, native recognizers only; no live gestures."""
import json
from pathlib import Path
import pytest
from test_gameplay_visuals import native,probe,frame,in_native_context

def test_pve_graph_closed_and_freshly_generated():
 p=Path('vendor/mr3a/resource/pipeline/公共周常.json'); assert p.exists()
 graph=json.loads(p.read_text('utf8'))
 for name,node in graph.items():
  assert not node.get('next') and not node.get('on_error')
  if name in {'玩法_'+t+'entry' for t in ('bounty','treasure','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss')}: assert node['action']['param']['custom_action']=='GameplayFlow'
  else: assert node['action']['type']=='DoNothing' and node['recognition']['type']!='Custom'

@pytest.mark.parametrize('file',['expanded_prepare_failed_home.png','expanded_family_fix2_after.png'])
def test_native_recorded_android_failed_home_now_one_guard_scan(native,file):
 import time
 from ninja_daily.pve_modes import PveFlow
 img=frame(file);calls=[];recognitions=[]
 class Session:
  def ready(self,*args):pass
  def capture(self):return img
  def click(self,x,y):calls.append((x,y));return True
 def check(reco):
  def recognize(name,image):
   recognitions.append(name);return reco(name,image)
  f=PveFlow(Session(),recognize,pause=lambda:None)
  # The real route warms models during its read-only home wait. Measure the
  # following synchronous fresh action, not cold load or job queue/poll time.
  f.wait('home');recognitions.clear()
  start=time.monotonic()
  assert f.act('home_family')
  assert time.monotonic()-start<1.7
 in_native_context(native,img,check)
 assert len(calls)==1
 assert recognitions==['玩法_pve_navigation_guard','玩法_home_family']

def test_native_family_entry_rejects_icon_outside_fixed_home_banner(native):
 img=frame('expanded_family_fix2_after.png')
 assert probe(native,'home_family',img)
 moved=img.copy();icon=img[436:505,813:926].copy()
 moved[370:540,760:1010]=0
 moved[120:189,1040:1153]=icon
 assert not probe(native,'home_family',moved)

def test_native_home_identity_must_stay_in_fixed_left_column(native):
 img=frame('expanded_family_fix3_after.png')
 assert probe(native,'home',img)
 moved=img.copy();icon=img[416:471,18:90].copy()
 moved[400:490,10:110]=0
 moved[160:215,320:392]=icon
 assert not probe(native,'home',moved)

@pytest.mark.parametrize('file,node',[
 ('summon_stable_live.png','summon_lobby'),('summon_stable_live.png','summon_unlocked'),
 ('summon_stable_live.png','filter_S_on'),('summon_stable_live.png','filter_SS+_on'),
 ('summon_s_filter_live.png','filter_S_off'),('summon_s_filter_live.png','filter_SS+_on'),
 ('summon_stable_live.png','summon_S_count'),('summon_stable_live.png','summon_SS+_count'),
 ('summon_stable_live.png','summon_empty'),('bounty_parent_current.png','summon_entry'),
 ('prepare_levels.png','prepare_lobby'),('prepare_levels.png','prepare_slot_0_拯救神木'),
 ('prepare_levels.png','prepare_slot_1_逃离森林'),('prepare_levels.png','prepare_slot_2_消灭蝙蝠'),
 ('prepare_levels.png','prepare_title_拯救神木'),('prepare_levels.png','prepare_progress'),
 ('prepare_rewards.png','prepare_reward_panel'),('prepare_rewards.png','prepare_reward_fraction_0'),
 ('prepare_rewards.png','prepare_reward_fraction_1'),('prepare_rewards.png','prepare_reward_close'),
 ('prepare_live2.png','weekly_prepare_settlement'),('prepare_live2.png','prepare_contribution'),
 ('prepare_live2.png','prepare_continue'),('prepare_intro_closed.png','family_main'),
 ('prepare_intro_closed.png','abyss_closed'),('prepare_intro_closed.png','prepare_entry'),
 ('family_revisit_stable.png','family_home'),('family_revisit_right_stable.png','family_adventure'),
 ('prepare_second_level.png','prepare_title_逃离森林'),('prepare_third_level.png','prepare_title_消灭蝙蝠'),
 ('prepare_second_reward_dialog.png','prepare_reward_fraction_1'),('prepare_third_reward_dialog.png','prepare_reward_fraction_1'),
 ])
def test_pve_native_current_positive(native,file,node): assert probe(native,node,frame(file))

def test_reward_entry_reads_complete_label_after_loadout_collapses(native):
 img=frame('goal_family_reward_stopped.png')
 assert probe(native,'prepare_rewards',img)
 masked=img.copy();masked[416:468,515:645]=0
 assert not probe(native,'prepare_rewards',masked)

def test_family_reward_uses_its_actual_coin_pack_and_confirm_dialog(native):
 img=frame('goal_first_reward_diagnostic.png')
 assert probe(native,'prepare_reward',img)
 assert probe(native,'prepare_reward_dismiss',img)
 for x,y,w,h in [(535,75,230,75),(0,330,1280,300),(510,600,260,90)]:
  masked=img.copy();masked[y:y+h,x:x+w]=0
  assert not probe(native,'prepare_reward',masked)
 assert not probe(native,'prepare_reward',frame('prepare_rewards.png'))

@pytest.mark.parametrize('file,node',[
 ('summon_stable_live.png','filter_S_off'),('summon_s_filter_live.png','filter_S_on'),
 ('prepare_levels.png','weekly_prepare_settlement'),('prepare_live.png','weekly_prepare_settlement'),
 ('prepare_live2.png','prepare_lobby'),('prepare_rewards.png','prepare_all_claimed'),
 ('prepare_intro_closed.png','abyss_open'),('summon_stable_live.png','summon_room'),
 ('prepare_levels.png','pve_reward'),('summon_stable_live.png','bounty_room'),
 ])
def test_pve_native_wrong_page_and_blank(native,file,node):
 import numpy as np
 assert not probe(native,node,frame(file))
 assert not probe(native,node,np.zeros((720,1280,3),np.uint8))

@pytest.mark.parametrize('task',['bounty','treasure','weekly_summon','weekly_summon_ssplus','weekly_prepare','weekly_abyss'])
@pytest.mark.parametrize('file,target',[
 ('prepare_live.png','jump'),('../daily-core-device/skill-contract-1788692311/frame-048.png','ultimate')])
def test_pve_native_actual_priority_guard_action_freshness(native,task,file,target):
 import time
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.combat import BattleFlow
 img=frame(file);calls=[]
 class Session:
  def ready(self,*args): pass
  def capture(self): return img
  def click(self,x,y): calls.append((x,y)); return True
 mode='summon' if task.startswith('weekly_summon') else task.removeprefix('weekly_')
 intro=(mode+'_intro',) if mode=='prepare' else (mode+'_prepared',mode+'_intro')
 def check(reco):
  f=PveFlow(Session(),reco,pause=lambda:None);battle=BattleFlow(f)
  # The loop classifies the previous frame before rechecking a fresh action.
  f.capture();assert battle.priority(task,intro)=='combat'
  start=time.monotonic()
  assert f.act(target,('hud',),combat=True,priority_guard=(lambda:battle.priority(task,intro),'combat'))
  assert time.monotonic()-start<1.7
 in_native_context(native,img,check)
 assert len(calls)==1

def test_native_cached_skill_proof_cannot_survive_missing_boss_hud_on_next_frame(native):
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.combat import BattleFlow
 img=frame('../daily-core-device/skill-contract-1788692311/frame-048.png')
 masked=img.copy();masked[:100]=0;calls=[];images=iter((img,masked))
 class Session:
  def ready(self,*args):pass
  def capture(self):return next(images)
  def click(self,*args):calls.append(args);return True
 def check(reco):
  f=PveFlow(Session(),reco,pause=lambda:None);f.capture();assert f.hit('ultimate')
  assert not f.act('ultimate',('hud',),combat=True,priority_guard=(lambda:BattleFlow(f).priority('bounty'),'combat'))
 in_native_context(native,img,check)
 assert not calls

@pytest.mark.parametrize('file,node,want',[
 ('summon_stable_live.png','summon_S_count',7),('summon_stable_live.png','summon_SS+_count',1),
 ('prepare_levels.png','prepare_progress',0),('prepare_revisit.png','prepare_progress',7),
 ('prepare_live2.png','prepare_contribution',7),('../daily-core-device/bounty_join.png','bounty_count',4),
 ])
def test_native_actual_counter_parser(native,file,node,want):
 from ninja_daily.pve_modes import PveFlow
 from test_gameplay_visuals import native_detail
 class Session:
  def ready(self,*args):pass
  def capture(self):return frame(file)
 f=PveFlow(Session(),lambda name,image:native_detail(native,name,image));f.capture()
 assert f.number(node)==want

@pytest.mark.parametrize('file,node',[
 ('../daily-core-device/bounty_join.png','bounty_row_bounty_A_刀疤蝠'),
 ('pve_daily_public_lobby.png','bounty_row_bounty_A_鬼头陀'),
 ('pve_daily_refresh_sample.png','bounty_cooldown'),
 ('../daily-core-device/bounty_prepare.png','bounty_room_bounty_A_刀疤蝠'),
 ('../daily-core-device/skill_probe_third_ranking.png','bounty_ranking'),
 ('family_revisit_stable.png','family_return'),('family_revisit_right_stable.png','family_return'),
 ])
def test_additional_native_bounty_and_family_closure(native,file,node): assert probe(native,node,frame(file))

def test_native_recorded_family_closed_abyss_full_safe_return(native):
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.gameplay import resolve_gameplay
 files=['pve_list_return_home.png','family_revisit_stable.png','family_revisit_right_stable.png',
        'prepare_intro_closed.png','family_revisit_right_stable.png','pve_list_return_home.png']
 images=[frame(file) for file in files];calls=[]
 class Session:
  index=0
  def ready(self,*args):pass
  def capture(self):return images[self.index]
  def click(self,x,y):
   assert self.index<5
   calls.append((self.index,x,y));self.index+=1;return True
 s=Session()
 result=in_native_context(native,images[0],lambda reco:PveFlow(s,reco,pause=lambda:None).run(
  {'task':'weekly_abyss',**resolve_gameplay('weekly_abyss',{})}))
 assert result['state']=='skipped',result
 assert len(calls)==5 and s.index==5

@pytest.mark.parametrize('file,settlement',[
 ('prepare-probe-frames/0000.png',False),('prepare-probe-frames/0089.png',True)])
def test_passive_manual_probe_frames_are_recognition_evidence_only(native,file,settlement):
 assert probe(native,'weekly_prepare_settlement',frame(file)) is settlement

def test_native_public_bounty_room_prepare_is_one_guarded_action(native):
 from ninja_daily.pve_modes import PveFlow
 img=frame('../daily-core-device/bounty_prepare.png');calls=[]
 class Session:
  def ready(self,*args):pass
  def capture(self):return img
  def click(self,x,y):calls.append((x,y));return True
 assert in_native_context(native,img,lambda reco:PveFlow(Session(),reco,pause=lambda:None).act(
  'bounty_prepare',('bounty_room','bounty_room_bounty_A_刀疤蝠')))
 assert len(calls)==1

@pytest.mark.parametrize('file,target,proof',[
 ('pve_daily_public_lobby.png','bounty_join_bounty_A_鬼头陀',('bounty_lobby','bounty_row_bounty_A_鬼头陀')),
 ('prepare_levels.png','prepare_challenge',('prepare_lobby','prepare_title_拯救神木')),
 ('prepare_rewards.png','prepare_reward_close',('prepare_reward_panel','prepare_title_拯救神木')),
 ('prepare_second_rewards.png','prepare_rewards',('prepare_lobby','prepare_title_逃离森林')),
 ])
def test_native_actual_pve_entry_action_frame_proofs(native,file,target,proof):
 from ninja_daily.pve_modes import PveFlow
 img=frame(file);calls=[]
 class Session:
  def ready(self,*args):pass
  def capture(self):return img
  def click(self,x,y):calls.append((x,y));return True
 assert in_native_context(native,img,lambda reco:PveFlow(Session(),reco,pause=lambda:None).act(target,proof))
 assert len(calls)==1

@pytest.mark.parametrize('node',['abyss_card_page','abyss_visible_cards_empty','abyss_cards_close']+['abyss_slot_'+str(i)+'_empty' for i in range(6)])
def test_native_six_empty_abyss_slots_current_footer(native,node):
 assert probe(native,node,frame('abyss_cards_catalog.png'))

def test_native_empty_card_slots_do_not_prove_any_equipped_card(native):
 img=frame('abyss_cards_catalog.png')
 for slot in range(6): assert not probe(native,'abyss_slot_'+str(slot)+'_name',img)
 assert not probe(native,'abyss_owned_cards',img)
 masked=img.copy();masked[195:245,75:175]=0
 assert not probe(native,'abyss_visible_cards_empty',masked)

@pytest.mark.parametrize('file,node',[
 ('family_home.png','family_welcome_close'),('prepare_menu.png','family_intro_close')])
def test_native_initial_family_known_dismissals(native,file,node): assert probe(native,node,frame(file))
