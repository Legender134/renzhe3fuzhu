"""Fixed pause strokes and platform drop variant from independent captures."""
import pytest
from test_gameplay_visuals import native as base_native,frame,in_native_context

@pytest.fixture(scope='module')
def native(base_native):
 # Replay the candidate's pause leaves in memory. This lets the scoped tests
 # run before vendor generation without overriding parallel relay work.
 import importlib.util
 from pathlib import Path
 root=Path(__file__).resolve().parents[1]
 source=root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
 if not source.exists():pytest.skip('pinned source unavailable for candidate replay')
 spec=importlib.util.spec_from_file_location('family_candidate_graph',root/'scripts/gameplay_graphs.py')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 graph=module.gameplay_graphs(source)['扩展玩法']
 overrides={name:node for name,node in graph.items() if name.startswith('玩法_family_pause_')}
 previous={name:base_native.resource.get_node_data(name) for name in overrides}
 assert base_native.resource.override_pipeline(overrides)
 yield base_native
 assert base_native.resource.override_pipeline(previous)

@pytest.mark.parametrize('file',['prepare_live.png','expanded_fix15_battle.png','expanded_fix18b_progress.png','expanded_fix16_after_loading.png','goal_forest_unknown_diagnostic.png'])
def test_family_pause_shape_survives_background_and_platform(native,file):
 img=frame(file)
 assert in_native_context(native,img,lambda r:r('玩法_family_runner_hud',img).hit)

@pytest.mark.parametrize('file',['expanded_fix18b_progress.png','goal_forest_unknown_diagnostic.png'])
@pytest.mark.parametrize('roi',[(1242,16,9,31),(1258,16,9,31),(1252,20,5,25),(1050,576,86,90),(110,550,175,125)])
def test_family_shape_requires_both_pause_bars_gap_and_controls(native,roi,file):
 img=frame(file);x,y,w,h=roi;img[y:y+h,x:x+w]=0
 assert not in_native_context(native,img,lambda r:r('玩法_family_runner_hud',img).hit)

def test_platform_arrow_authorizes_only_a_proved_drop(native):
 from ninja_daily.pve_modes import PveFlow
 from ninja_daily.combat import BattleFlow
 img=frame('expanded_fix16_after_loading.png');calls=[]
 class Session:
  def ready(self,*a):pass
  def capture(self):return img
  def click(self,*a):calls.append(a);return True
 def check(reco):
  f=PveFlow(Session(),reco,pause=lambda:None);f.capture();f.navigation_blocked()
  assert f.act('drop',('hud',),combat=True,priority_guard=(lambda:BattleFlow(f).priority('weekly_prepare'),'combat'))
 in_native_context(native,img,check)
 assert calls==[(206,615)]
 for roi in [(184,596,12,38),(160,625,60,18),(181,643,15,13)]:
  x,y,w,h=roi;masked=img.copy();masked[y:y+h,x:x+w]=0
  assert not in_native_context(native,masked,lambda r:r('玩法_drop',masked).hit)

@pytest.mark.parametrize('file',['expanded_fix15_battle_now.png','expanded_arena_fix9_paused.png','shop_d_dialog.png','expanded_fix15_settlement_now.png','goal_forest_after_stop.png','prepare_second_reward_dialog.png'])
def test_family_control_variant_rejects_stop_and_result_pages(native,file):
 img=frame(file)
 assert not in_native_context(native,img,lambda r:r('玩法_family_runner_hud',img).hit)

def test_forest_frame_proves_jump_and_slide_but_not_platform_drop(native):
 img=frame('goal_forest_unknown_diagnostic.png')
 def check(reco):
  assert reco('玩法_jump',img).hit
  assert reco('玩法_slide',img).hit
  assert not reco('玩法_drop',img).hit
 in_native_context(native,img,check)

def test_battle_can_choose_platform_drop_after_first_jump():
 from test_pve_modes import make
 from ninja_daily.combat import BattleFlow
 s,f,p,j,*_=make();s.scene='run';s.scenes['platform']={'hud','jump','drop'}
 s.transitions[('run','jump')]='platform';s.transitions[('platform','drop')]='reward'
 BattleFlow(f).run('bounty',seconds=60)
 assert s.calls==[('run','jump'),('platform','drop')] and len(j.receipts)==1

def test_interrupted_battle_retains_confirmed_control_attempts():
 from test_pve_modes import make
 from ninja_daily.combat import BattleFlow
 from ninja_daily.visual_flow import FlowStopped
 s,f,p,j,*_=make();s.scene='run';s.transitions[('run','jump')]='unknown';s.scenes['unknown']=set()
 with pytest.raises(FlowStopped,match='已停止后续动作'):BattleFlow(f).run('bounty',seconds=60)
 evidence=[e for e in f.evidence if e.get('kind')=='basic_attempts']
 assert len(evidence)==1 and evidence[0]['attempts']=={'jump':1} and not j.receipts
