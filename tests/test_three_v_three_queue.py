from types import SimpleNamespace
import pytest
from ninja_daily.visual_flow import FlowStopped
from test_duel_modes import make
from test_arena_entry_layout import SOURCE,gameplay_graphs

def waiting(mode='beginner_public'):
 s,f,p,j,l=make('3v3');s.scene='queued';s.deadline=100
 f._three_v_three_queue_mode=mode
 key='beginner' if mode=='beginner_public' else 'difficult'
 s.scenes.update(queued={'3v3_queue_'+key},blank=set(),arrived={'3v3_ready'})
 return s,f,j

@pytest.mark.parametrize('mode',['beginner_public','difficult_public'])
def test_bound_difficulty_queue_then_blank_then_complete_destination_never_rejoins(mode):
 s,f,j=waiting(mode)
 def pause():
  s.clock+=.4;s.scene='arrived' if s.clock>=6 else 'blank'
 f.pause=pause;f.queue('3v3',20)
 assert s.clock>=6 and not s.calls and not j.receipts

@pytest.mark.parametrize('hazard',['pve_navigation_friend_overlay','pve_navigation_pause_dialog','pve_navigation_unknown_dialog','pve_navigation_pve_revive'])
@pytest.mark.parametrize('hit',[True,None,1])
def test_guard_precedes_even_complete_destination_and_malformed_stops(hazard,hit):
 s,f,j=waiting();s.scene='arrived';original=f.recognize
 f.recognize=lambda n,im:SimpleNamespace(hit=hit,box=None) if n=='玩法_'+hazard else original(n,im)
 with pytest.raises(FlowStopped):f.queue('3v3',20)
 assert not s.calls and not j.receipts

@pytest.mark.parametrize('mode',['beginner_public','difficult_public'])
def test_changed_or_ambiguous_queue_difficulty_stops(mode):
 s,f,j=waiting(mode);s.scenes['queued'].add('3v3_queue_'+('difficult' if mode=='beginner_public' else 'beginner'))
 with pytest.raises(FlowStopped):f.queue('3v3',20)
 assert not s.calls and not j.receipts

@pytest.mark.parametrize('phase,wait,deadline,expected',[('queued',2,100,2),('blank',20,100,3),('queued',20,1,1)])
def test_fixed_deadlines_no_implicit_cancel_or_rejoin(phase,wait,deadline,expected):
 s,f,j=waiting();s.scene=phase;s.deadline=deadline
 s.scenes[phase].add('queue_cancel')
 with pytest.raises(FlowStopped):f.queue('3v3',wait)
 assert expected<=s.clock<expected+.5 and not s.calls and not j.receipts

def test_confirmed_queue_loss_has_at_most_fifteen_seconds_and_no_new_start():
 s,f,j=waiting()
 def pause():s.clock+=.4;s.scene='blank'
 f.pause=pause
 with pytest.raises(FlowStopped):f.queue('3v3',60)
 assert 15<=s.clock<16 and not s.calls and not j.receipts

def test_late_complete_destination_never_returns_after_deadline():
 s,f,j=waiting();s.scene='arrived';original=f.recognize
 def late(n,im):
  r=original(n,im)
  if n=='玩法_3v3_ready':s.clock=20
  return r
 f.recognize=late
 with pytest.raises(FlowStopped):f.queue('3v3',20)
 assert not s.calls and not j.receipts

def test_map_text_alone_is_not_complete_arrival():
 s,f,j=waiting();s.scene='arrived';s.scenes['arrived']={'3v3_map_page'}
 with pytest.raises(FlowStopped):f.queue('3v3',5)
 assert not s.calls

def test_plan_mode_required_before_any_wait():
 s,f,j=waiting();del f._three_v_three_queue_mode
 with pytest.raises(FlowStopped):f.queue('3v3',5)
 assert not s.calls

def legacy_wait():
 s,f,j=waiting();s.scenes['queued'].update(('3v3_queue_legacy_beginner','queue_cancel'))
 s.scenes['solo']={'3v3_solo_team'};s.transitions[('queued','queue_cancel')]='solo'
 homes=[]
 def home(task):
  assert task=='3v3' and s.scene=='solo' and f.three_v_three_return_safe
  homes.append(task)
 f.home=home
 return s,f,j,homes

def test_legacy_exact_cancel_is_once_and_only_proved_solo_state_allows_home():
 s,f,j,homes=legacy_wait()
 with pytest.raises(FlowStopped,match='已取消'):f.queue('3v3',2)
 assert s.calls==[('queued','queue_cancel')] and homes==['3v3'] and not j.receipts
 assert s.deadline==100

@pytest.mark.parametrize('state',['blank','arrived'])
def test_cancel_ack_without_complete_solo_state_cannot_home(state):
 s,f,j,homes=legacy_wait();s.transitions[('queued','queue_cancel')]=state
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert s.calls==[('queued','queue_cancel')] and not homes and not f.three_v_three_return_safe
 assert s.deadline==100 and not j.receipts

@pytest.mark.parametrize('changed',['3v3_queue_difficult','pve_navigation_friend_overlay','missing_cancel'])
def test_cancel_new_action_frame_must_keep_mode_target_and_danger_proof(changed):
 s,f,j,homes=legacy_wait();capture=s.capture;after=[0]
 def new_frame():
  if s.clock>=2:
   after[0]+=1
   if after[0]>=2:
    if changed=='missing_cancel':s.scenes['queued'].remove('queue_cancel')
    elif changed.startswith('pve_navigation_'):s.scenes['queued'].add('friend_overlay')
    else:s.scenes['queued'].add(changed)
  return capture()
 s.capture=new_frame
 with pytest.raises(FlowStopped):f.queue('3v3',2)
 assert not s.calls and not homes and not j.receipts and s.deadline==100

def test_graph_requires_page_red_difficulty_and_complete_elapsed_timer():
 g=gameplay_graphs(SOURCE)['扩展玩法'];p=lambda n:g['玩法_'+n]['recognition']['param']
 for mode,label in [('beginner','新手'),('difficult','困难')]:
  assert p('3v3_queue_current_'+mode)==dict(all_of=['玩法_3v3_queue_red','玩法_3v3_matching_page',
   '玩法_3v3_queue_selected_'+mode,'玩法_3v3_queue_elapsed'],box_index=0)
  assert p('3v3_queue_selected_'+mode)['expected']==['^已选难度[:：]\\s*'+label+'$']
  assert p('3v3_queue_'+mode)['any_of']==['玩法_3v3_queue_current_'+mode,'玩法_3v3_queue_legacy_'+mode,'玩法_3v3_queue_estimate_'+mode]
 assert p('3v3_queue_legacy')['roi']==[460,510,470,200]
 assert p('queue_cancel')['expected']==['^取消匹配$']
 assert p('3v3_queue_elapsed')['all_of']==['玩法_3v3_queue_elapsed_text','玩法_3v3_queue_elapsed_time']
 assert p('3v3_queue_elapsed_text')['expected']==['^匹配中$']
 assert p('3v3_queue_elapsed_time')['expected']==[r'^[0-9]{2}[:：][0-5][0-9]$']

@pytest.mark.parametrize('value,ok',[('00:00',True),('12:59',True),('00：30',True),
 ('00:60',False),('预计00:00',False),('匹配中00:00',False),('0:00',False),('00:',False)])
def test_elapsed_time_is_complete_and_never_estimated_label(value,ok):
 import re
 g=gameplay_graphs(SOURCE)['扩展玩法']
 expected=g['玩法_3v3_queue_elapsed_time']['recognition']['param']['expected'][0]
 assert bool(re.fullmatch(expected,value)) is ok
