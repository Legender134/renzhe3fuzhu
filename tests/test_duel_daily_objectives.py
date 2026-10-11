"""Four exact 3v3 daily objectives, without reward or battle inference."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from test_gameplay_visuals import native as base_native, frame, in_native_context

ROWS = {
 'participate': ('参加3场3V3比赛', 3),
 'win': ('获得1场3V3胜利', 1),
 'goldfish': ('收集2000个金鱼币', 2000),
 'boss': ('累计击杀1个BOSS', 1),
}
PAGES = {'top': ('participate', 'win', 'goldfish'), 'bottom': ('win', 'goldfish', 'boss')}


def add_daily_scenes(s, lobby='lobby', boxes=None):
 """Add the independently observed panel to existing fake duel sessions."""
 if not hasattr(s, 'texts'): s.texts = {}
 s.scenes[lobby].update({'3v3_lobby', '3v3_daily_lobby', '3v3_daily_open'})
 for page, ids in PAGES.items():
  scene = 'daily_'+page
  s.scenes[scene] = {'3v3_daily_panel', '3v3_daily_'+page, '3v3_daily_close',
                     '3v3_daily_scroll_up', '3v3_daily_scroll_down'}
  for ident in ids:
   label, target = ROWS[ident]
   for part, value in [('label', label), ('value', '0/'+str(target))]:
    node = '3v3_daily_'+page+'_'+ident+'_'+part
    s.scenes[scene].add(node);s.texts[(scene, node)] = value
  s.transitions[(scene, '3v3_daily_close')] = lobby
 s.transitions.update({(lobby, '3v3_daily_open'): 'daily_top',
  ('daily_top', '3v3_daily_scroll_down'): 'daily_bottom',
  ('daily_bottom', '3v3_daily_scroll_up'): 'daily_top'})
 if boxes is not None:
  for index, target in enumerate(('3v3_daily_open','3v3_daily_close','3v3_daily_scroll_up','3v3_daily_scroll_down')):
   boxes[target] = (200+40*index, 450, 20, 20)
 original = s.recognize
 def recognize(name, image):
  if name == '玩法_pve_navigation_guard':
   blocked = bool({'friend_overlay','pause_dialog','unknown_dialog','navigation_revive','pve_revive'} & s.scenes[image])
   return SimpleNamespace(hit=blocked,box=(1,1,10,10) if blocked else None)
  result = original(name, image)
  key = (image, name.removeprefix('玩法_'))
  if result.hit and key in s.texts:
   result.filtered_results = [SimpleNamespace(text=s.texts[key])]
  return result
 s.recognize = recognize


def make_daily():
 from test_pve_modes import Session, Journal
 from ninja_daily.duel_modes import GameplayFlow
 class PanelSession(Session):
  # Match the real panel's safe scroll anchors, rather than the base fake's
  # arbitrary y=110 boxes which correctly fail the viewport guard for dy=-200.
  anchors={'3v3_daily_scroll_down':(770,450,20,20),'3v3_daily_scroll_up':(770,250,20,20)}
  def recognize(self,name,image):
   result=super().recognize(name,image);key=name.removeprefix('玩法_')
   if result.hit and key in self.anchors:result.box=self.anchors[key]
   return result
  def click(self,x,y):
   for name,box in self.anchors.items():
    if (x,y)==(box[0]+10,box[1]+10):
     self.ready(True);key=(self.scene,name)
     assert key in self.transitions,('unsafe gesture',key)
     self.calls.append(key);self.scene=self.transitions[key];return True
   return super().click(x,y)
 s=PanelSession();s.scene='lobby';s.scenes={'lobby':{'3v3_lobby','3v3_closed'}}
 add_daily_scenes(s)
 j=Journal();f=GameplayFlow(s,s.recognize,journal=j,pause=s.pause,now=lambda:s.clock)
 return s,f,j


def read(f, phase='before'):
 from ninja_daily.daily_objectives import read_3v3_daily
 return read_3v3_daily(f,phase=phase)


def test_reads_all_four_objectives_and_closes_without_receipt_or_battle():
 s,f,j=make_daily();result=read(f)
 assert result['kind']=='objective_check' and result['phase']=='before'
 assert [(r['id'],r['current'],r['target'],r['claimed']) for r in result['objectives']]==[
  ('participate',0,3,'unknown'),('win',0,1,'unknown'),('goldfish',0,2000,'unknown'),('boss',0,1,'unknown')]
 assert not any(r['reached'] for r in result['objectives'])
 assert s.calls==[('lobby','3v3_daily_open'),('daily_top','3v3_daily_scroll_down'),('daily_bottom','3v3_daily_close')]
 assert s.scene=='lobby' and f.evidence==[result] and not j.receipts
 assert f.starts==f.completed==0


def test_opening_at_bottom_returns_to_proven_top_before_merging():
 s,f,j=make_daily();s.transitions[('lobby','3v3_daily_open')]='daily_bottom'
 assert len(read(f)['objectives'])==4
 assert [target for _,target in s.calls]==['3v3_daily_open','3v3_daily_scroll_up','3v3_daily_scroll_down','3v3_daily_close']
 assert s.scene=='lobby' and not j.receipts


def test_exact_maximum_progress_still_has_unknown_reward_state():
 s,f,j=make_daily()
 for page,ids in PAGES.items():
  for ident in ids:s.texts[('daily_'+page,'3v3_daily_'+page+'_'+ident+'_value')]=str(ROWS[ident][1])+'/'+str(ROWS[ident][1])
 result=read(f,phase='after')
 assert all(row['reached'] and row['claimed']=='unknown' for row in result['objectives'])
 assert result['phase']=='after' and not j.receipts and f.completed==0
 assert not any(e.get('kind') in ('earned_rewards','reward','settlement') for e in f.evidence)


@pytest.mark.parametrize('ident,fraction',[('participate','0/2'),('win','-1/1'),('goldfish','0/200'),('boss','1/'),('win','2/1')])
def test_unknown_or_wrong_fraction_cannot_be_a_complete_read(ident,fraction):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();page='bottom' if ident=='boss' else 'top'
 s.texts[('daily_'+page,'3v3_daily_'+page+'_'+ident+'_value')]=fraction
 with pytest.raises(FlowStopped):read(f)
 assert not f.evidence and not j.receipts


@pytest.mark.parametrize('page,ident,part',[('top','participate','label'),('top','goldfish','value'),('bottom','boss','label'),('bottom','boss','value')])
def test_missing_exact_row_proof_never_fills_from_position(page,ident,part):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();s.scenes['daily_'+page].remove('3v3_daily_'+page+'_'+ident+'_'+part)
 with pytest.raises(FlowStopped):read(f)
 assert not f.evidence and not j.receipts


@pytest.mark.parametrize('ident',['win','goldfish'])
def test_overlapping_objective_conflict_is_not_resolved_with_maximum(ident):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();s.texts[('daily_bottom','3v3_daily_bottom_'+ident+'_value')]='1/'+str(ROWS[ident][1])
 with pytest.raises(FlowStopped,match='不一致'):read(f)
 assert not f.evidence and not j.receipts


def test_bottom_must_repeat_the_same_complete_signature():
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();original=f.recognize
 def recognize(name,image):
  result=original(name,image)
  if name=='玩法_3v3_daily_bottom_boss_value' and result.hit:
   s.texts[('daily_bottom','3v3_daily_bottom_boss_value')]='1/1'
  return result
 f.recognize=recognize
 with pytest.raises(FlowStopped,match='不一致'):read(f)
 assert not f.evidence and not j.receipts


@pytest.mark.parametrize('page,target',[('daily_top','3v3_daily_scroll_down'),('daily_bottom','3v3_daily_scroll_up')])
def test_list_scan_without_progress_has_two_gesture_limit(page,target):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();s.transitions[('lobby','3v3_daily_open')]=page;s.transitions[(page,target)]=page
 with pytest.raises(FlowStopped):read(f)
 assert sum(n==target for _,n in s.calls)==2 and s.clock<20
 assert not f.evidence and not j.receipts


@pytest.mark.parametrize('hazard',['friend_overlay','unknown_dialog','pause_dialog','navigation_revive'])
def test_hazard_on_fresh_open_frame_prevents_any_action(hazard):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();original=s.capture;captures=0
 def capture():
  nonlocal captures
  captures+=1
  if captures==2:s.scenes['lobby'].add(hazard)
  return original()
 s.capture=capture
 with pytest.raises(FlowStopped):read(f)
 assert not s.calls and not f.evidence and not j.receipts


@pytest.mark.parametrize('detail',[
 SimpleNamespace(hit=True,box=None),
 SimpleNamespace(hit=True,box=(-1,0,20,20)),
 SimpleNamespace(hit=True,box=(1270,700,20,30)),
 None,SimpleNamespace(hit=None,box=None),SimpleNamespace(hit=1,box=(1,1,10,10))])
@pytest.mark.parametrize('guard_call',[1,2])
def test_navigation_guard_uses_strict_hit_without_requiring_a_target_box(detail,guard_call):
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();original=f.recognize;calls=0
 def recognize(name,image):
  nonlocal calls
  if name=='玩法_pve_navigation_guard':
   calls+=1
   if calls>=guard_call:return detail
  return original(name,image)
 f.recognize=recognize
 with pytest.raises(FlowStopped):read(f)
 assert not s.calls and not f.evidence and not j.receipts


def test_missing_close_proof_leaves_read_unverified():
 from ninja_daily.visual_flow import FlowStopped
 s,f,j=make_daily();s.scenes['daily_bottom'].remove('3v3_daily_close')
 with pytest.raises(FlowStopped):read(f)
 assert not f.evidence and not j.receipts and s.scene=='daily_bottom'


def test_closed_3v3_still_checks_four_objectives_without_matching():
 from test_duel_modes import make
 s,f,p,j,ledger=make('3v3')
 s.scenes['duel'].add('3v3_closed');s.scenes['3v3'].add('3v3_daily_closed')
 result=f.run(p)
 assert result['state']=='skipped' and s.scene=='home'
 assert any(e.get('kind')=='objective_check' for e in result['evidence'])
 assert ('duel','3v3_entry') in s.calls and not any(n=='3v3_join' for _,n in s.calls)
 assert not j.receipts and ledger.snapshot()['actions']==[]


def test_selected_battle_rechecks_daily_objectives_without_inferred_win():
 from test_duel_modes import make
 s,f,p,j,ledger=make('3v3')
 result=f.run(p)
 assert result['state']=='completed' and len(j.receipts)==1
 checks=[e for e in result['evidence'] if e.get('kind')=='objective_check']
 assert [e['phase'] for e in checks]==['before','after']
 assert all(row['current']==0 and row['claimed']=='unknown' for row in checks[-1]['objectives'])
 assert ledger.snapshot()['actions']==[]


def test_daily_graph_is_closed_and_claims_need_explicit_flow_dispatch(monkeypatch):
 root=Path(__file__).resolve().parents[1];monkeypatch.syspath_prepend(str(root/'scripts'))
 from duel_daily_graphs import duel_daily_graphs
 graph=duel_daily_graphs()['决斗每日目标']
 assert graph and all(n.startswith(('玩法_3v3_daily_','玩法_narrow_daily_')) for n in graph)
 assert all(node['action']['type']=='DoNothing' and not node['next'] and not node['on_error'] for node in graph.values())
 assert not any('match' in name for name in graph)


@pytest.fixture(scope='module')
def native(base_native):
 import importlib.util
 root=Path(__file__).resolve().parents[1]
 spec=importlib.util.spec_from_file_location('duel_daily_candidate',root/'scripts/duel_daily_graphs.py')
 module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
 with pytest.MonkeyPatch.context() as paths:
  paths.syspath_prepend(str(root/'scripts'))
  assert base_native.resource.override_pipeline(module.duel_daily_graphs()['决斗每日目标'])
 return base_native


@pytest.mark.parametrize('file,page',[
 ('goal_day8_3v3_daily_panel.png','top'),
 ('goal_day8_3v3_daily_panel_bottom.png','bottom'),
 ('goal_day8_3v3_daily_panel_bottom_repeat.png','bottom')])
def test_native_recorded_page_proves_exact_independent_labels_and_values(native,file,page):
 img=frame(file)
 def check(reco):
  for part in ('title','footer','close_x','panel',page):
   assert reco('玩法_3v3_daily_'+part,img).hit,part
  for ident in PAGES[page]:
   for part in ('label','value'):
    node='玩法_3v3_daily_'+page+'_'+ident+'_'+part
    assert reco(node,img).hit,node
  opposite='bottom' if page=='top' else 'top'
  assert not reco('玩法_3v3_daily_'+opposite,img).hit
 in_native_context(native,img,check)


def test_native_closed_lobby_still_proves_daily_entry(native):
 img=frame('goal_day8_3v3_lobby.png')
 def check(reco):
  for part in ('lobby_title','entry_label','lobby','open','closed_text','closed'):
   assert reco('玩法_3v3_daily_'+part,img).hit,part
  assert not reco('玩法_3v3_daily_panel',img).hit
 in_native_context(native,img,check)


@pytest.mark.parametrize('file,node,roi',[
 ('goal_day8_3v3_daily_panel.png','panel',(565,125,155,42)),
 ('goal_day8_3v3_daily_panel.png','panel',(535,585,220,38)),
 ('goal_day8_3v3_daily_panel.png','close',(1125,95,75,70)),
 ('goal_day8_3v3_daily_panel.png','top',(535,212,235,38)),
 ('goal_day8_3v3_daily_panel.png','top',(1020,190,125,33)),
 ('goal_day8_3v3_daily_panel_bottom.png','bottom',(535,509,235,38)),
 ('goal_day8_3v3_daily_panel_bottom.png','bottom',(1020,487,125,33)),
 ('goal_day8_3v3_lobby.png','open',(850,74,85,25)),
 ('goal_day8_3v3_lobby.png','open',(95,8,235,70))])
def test_native_missing_component_cannot_authorize_layout_or_action(native,file,node,roi):
 img=frame(file);x,y,w,h=roi;img[y:y+h,x:x+w]=0
 assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_'+node,img).hit)


@pytest.mark.parametrize('file',['duel_hall.png','expanded_arena_fix9_paused.png','shop_d_dialog.png','goal_forest_after_stop.png'])
def test_native_other_pages_do_not_authorize_daily_gestures(native,file):
 img=frame(file)
 def check(reco):
  for target in ('open','scroll_down','scroll_up','close'):
   assert not reco('玩法_3v3_daily_'+target,img).hit,target
 in_native_context(native,img,check)


def test_native_complete_read_and_fresh_gestures_use_only_recorded_frames(native):
 import time
 from ninja_daily.duel_modes import GameplayFlow
 images={key:frame(file) for key,file in [('lobby','goal_day8_3v3_lobby.png'),
  ('top','goal_day8_3v3_daily_panel.png'),('bottom','goal_day8_3v3_daily_panel_bottom.png'),
  ('repeat','goal_day8_3v3_daily_panel_bottom_repeat.png')]}
 class ReadOnlySession:
  def __init__(self):self.scene='lobby';self.calls=[];self.bottom_captures=0
  def ready(self,*args):pass
  def capture(self):
   if self.scene=='bottom':
    self.bottom_captures+=1
    return images['repeat' if self.bottom_captures>1 else 'bottom']
   return images[self.scene]
  def click(self,x,y):
   if self.scene=='lobby':
    assert 850<=x<=935 and 74<=y<=99
    self.calls.append('open');self.scene='top'
   else:
    assert self.scene=='bottom' and 1125<=x<=1200 and 95<=y<=165
    self.calls.append('close');self.scene='lobby'
   return True
  def swipe(self,x,y,x2,y2,ms):
   assert self.scene=='top' and (x,y,x2,y2,ms)==(780,460,780,260,400)
   self.calls.append('scroll_down');self.scene='bottom';return True
 session=ReadOnlySession();timings=[]
 def check(reco):
  # Warm only the existing navigation guard; its model loading is not a
  # property of the new panel. Gesture checks still use the actual fresh path.
  reco('玩法_pve_navigation_guard',images['lobby'])
  flow=GameplayFlow(session,reco,pause=lambda:None)
  original=flow.act
  def timed(*args,**kwargs):
   start=time.monotonic();result=original(*args,**kwargs)
   timings.append((args[0],time.monotonic()-start));return result
  flow.act=timed
  evidence=read(flow)
  assert len(evidence['objectives'])==4
  assert all(r['current']==0 and r['claimed']=='unknown' for r in evidence['objectives'])
  assert flow.starts==flow.completed==0
 in_native_context(native,images['lobby'],check)
 assert session.scene=='lobby' and session.calls==['open','scroll_down','close']
 assert all(seconds<1.7 for _,seconds in timings),timings
 print('fresh_daily_actions',timings)
