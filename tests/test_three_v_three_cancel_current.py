"""Single fresh current-ribbon cancel, then proved solo return."""
from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped,StalePreAction
from test_three_v_three_queue import waiting


def test_current_cancel_target_contains_mode_queue_red_tile_and_exact_x_box():
 from test_arena_entry_layout import SOURCE,gameplay_graphs
 graph=gameplay_graphs(SOURCE)['扩展玩法']
 for mode in ('beginner','difficult'):
  node=graph['玩法_3v3_queue_cancel_estimate_'+mode]
  assert node['recognition']['param']==dict(all_of=['玩法_3v3_queue_estimate_'+mode,
   '玩法_3v3_queue_cancel_red','玩法_3v3_queue_cancel_x'],box_index=2)
  assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]
 assert graph['玩法_3v3_queue_cancel_x']['recognition']=={'type':'OCR','param':{
  'roi':[1219,674,32,32],'expected':['^[Xx×]$'],'threshold':.8,'only_rec':True}}


def cancel_wait(mode='beginner_public',after='solo'):
 s,f,j=waiting(mode);key='beginner' if mode=='beginner_public' else 'difficult'
 target='3v3_queue_cancel_estimate_'+key
 s.deadline=100;s.scenes['queued'].add(target);s.scenes['solo']={'3v3_solo_team'}
 f.starts=1;homes=[];old=f.recognize
 def recognize(name,image):
  result=old(name,image)
  if name=='玩法_'+target and result.hit:return SimpleNamespace(hit=True,box=[1219,674,32,32])
  return result
 f.recognize=recognize
 def click(x,y):
  assert (x,y)==(1235,690)
  s.calls.append((s.scene,target));s.scene=after;return True
 s.click=click
 def home(task):
  assert task=='3v3' and s.scene=='solo' and f.three_v_three_return_safe
  homes.append(task)
 f.home=home
 return s,f,j,homes,target


@pytest.mark.parametrize('mode',['beginner_public','difficult_public'])
def test_current_cancel_is_once_after_limit_and_solo_proof_alone_allows_home(mode):
 s,f,j,homes,target=cancel_wait(mode)
 with pytest.raises(FlowStopped,match='已取消'):f.queue('3v3',2)
 assert s.calls==[('queued',target)] and homes==['3v3']
 assert f.starts==1 and f.completed==0 and not j.receipts and s.deadline==100


@pytest.mark.parametrize('changed',['3v3_ready','3v3_map_page','hud','3v3_intro',
 '3v3_queue_difficult','friend_overlay','pause_dialog','unknown_dialog','navigation_revive','missing_target'])
def test_action_frame_transition_or_hazard_prevents_current_cancel(changed):
 s,f,j,homes,target=cancel_wait();capture=s.capture;late=[0]
 def current():
  if s.clock>=2:
   late[0]+=1
   if late[0]>=2:
    if changed=='missing_target':s.scenes['queued'].remove(target)
    else:s.scenes['queued'].add(changed)
  return capture()
 s.capture=current
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert s.calls==homes==j.receipts==[] and s.deadline==100


@pytest.mark.parametrize('after',['blank','arrived'])
def test_cancel_ack_cannot_authorize_home_without_complete_solo(after):
 s,f,j,homes,target=cancel_wait(after=after)
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert s.calls==[('queued',target)] and not homes and not j.receipts
 assert not f.three_v_three_return_safe and s.deadline==100


def test_post_cancel_solo_wait_has_eight_seconds_and_never_changes_session_deadline():
 s,f,j,homes,target=cancel_wait(after='blank');deadlines=[];capture=s.capture
 def current():deadlines.append(s.deadline);return capture()
 s.capture=current
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert 10.4<=s.clock<10.9 and deadlines and set(deadlines)=={100}
 assert s.calls==[('queued',target)] and not homes


def test_original_session_deadline_prevents_cancel_and_is_never_extended():
 s,f,j,homes,target=cancel_wait();s.deadline=2
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert not s.calls and not homes and s.deadline==2


def test_original_session_deadline_still_bounds_post_cancel_solo_wait():
 s,f,j,homes,target=cancel_wait(after='blank');s.deadline=4
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert 4<=s.clock<4.5 and s.deadline==4 and s.calls==[('queued',target)] and not homes


def test_complete_legacy_and_estimate_cancel_at_once_is_ambiguous_and_never_clicked():
 s,f,j,homes,target=cancel_wait();s.scenes['queued'].update(('3v3_queue_legacy_beginner','queue_cancel'))
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert not s.calls and not homes


def test_current_cancel_action_frame_older_than_1_7_seconds_never_dispatches():
 s,f,j,homes,target=cancel_wait();capture=s.capture;original=f.recognize;late=[0]
 def current():
  if s.clock>=2:late[0]+=1
  return capture()
 def recognize(name,image):
  result=original(name,image)
  if late[0]>=2 and name=='玩法_'+target:s.clock+=1.8
  return result
 s.capture=current;f.recognize=recognize
 with pytest.raises(StalePreAction):f.queue('3v3',2)
 assert not s.calls and not homes and not j.receipts


def test_uncertain_cancel_ack_never_retries_or_allows_home():
 s,f,j,homes,target=cancel_wait()
 def click(x,y):s.calls.append((s.scene,target));return False
 s.click=click
 with pytest.raises(RuntimeError,match='不确定'):f.queue('3v3',2)
 assert s.calls==[('queued',target)] and not homes and not j.receipts


def test_one_current_cancel_may_reach_original_solo_to_home_route_without_matching_again():
 s,f,j,homes,target=cancel_wait();original_click=s.click
 # Keep the actual home state machine, using the existing literal page/box fixtures.
 from ninja_daily.duel_modes import GameplayFlow
 from test_duel_modes import Session
 f.home=GameplayFlow.home.__get__(f)
 s.scenes['solo']={'3v3_solo_team','3v3_matching_page','back'}
 s.transitions[('solo','back')]='3v3'
 def click(x,y):
  if (x,y)==(1235,690):return original_click(x,y)
  return Session.click(s,x,y)
 s.click=click
 with pytest.raises(FlowStopped,match='已取消'):f.queue('3v3',2)
 assert s.scene=='home' and s.calls==[('queued',target),('solo','back'),('3v3','back'),('duel','back')]
 assert f.starts==1 and f.completed==0 and not j.receipts and s.deadline==100


@pytest.mark.parametrize('wait',[180,300])
def test_long_user_selected_wait_is_fixed_and_has_no_early_cancel(wait):
 s,f,j,homes,target=cancel_wait();s.deadline=1000
 with pytest.raises(FlowStopped,match='已取消'):f.queue('3v3',wait)
 assert wait<=s.clock<wait+1 and s.calls==[('queued',target)] and homes==['3v3']


def previously_completed_cancel():
 from ninja_daily.duel_modes import GameplayFlow
 from test_duel_modes import Session
 s,f,j,homes,target=cancel_wait();cancel_click=s.click
 f.starts=2;f.completed=1;f.home=GameplayFlow.home.__get__(f)
 j.receipts.append({'task':'3v3','image':'previous_score','label':'settlement'})
 s.scenes['solo']={'3v3_solo_team','3v3_matching_page','back'}
 s.transitions[('solo','back')]='3v3'
 s.click=lambda x,y:cancel_click(x,y) if (x,y)==(1235,690) else Session.click(s,x,y)
 return s,f,j,target


@pytest.mark.parametrize('capture_number',[2,3],ids=['home-first-frame','back-action-frame'])
@pytest.mark.parametrize('changed',['missing_solo','ready_with_solo'])
def test_previous_completion_cannot_weaken_this_cancel_return_proof(capture_number,changed):
 s,f,j,target=previously_completed_cancel();capture=s.capture;solo_captures=[0]
 def current():
  if s.scene=='solo':
   solo_captures[0]+=1
   if solo_captures[0]>=capture_number:
    if changed=='missing_solo':s.scenes['solo'].discard('3v3_solo_team')
    else:s.scenes['solo'].add('3v3_ready')
  return capture()
 s.capture=current
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert s.calls==[('queued',target)] and f.starts==2 and f.completed==1
 assert len(j.receipts)==1 and s.deadline==100


def test_previous_completion_stays_counted_after_complete_solo_cancel_return():
 s,f,j,target=previously_completed_cancel()
 with pytest.raises(FlowStopped,match='已取消'):f.queue('3v3',2)
 assert s.scene=='home' and s.calls==[('queued',target),('solo','back'),('3v3','back'),('duel','back')]
 assert f.starts==2 and f.completed==1 and len(j.receipts)==1 and s.deadline==100
 assert not getattr(f,'_three_v_three_cancel_return',False)


def test_ordinary_settled_return_still_uses_its_existing_matching_page_proof():
 from test_duel_modes import make
 s,f,p,j,l=make('3v3');s.scene='match';s.scenes['match'].discard('3v3_solo_team')
 f.starts=f.completed=1;f.three_v_three_team_known=f.three_v_three_return_safe=True
 f.home('3v3')
 assert s.scene=='home' and s.calls==[('match','back'),('3v3','back'),('duel','back')]
 assert f.starts==f.completed==1 and not getattr(f,'_three_v_three_cancel_return',False)
