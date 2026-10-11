"""The queue ribbon with an estimate remains mode-bound and read-only."""
import re
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


def test_estimated_queue_is_an_additional_complete_layout_for_each_bound_mode(graph):
 for mode in ('beginner','difficult'):
  node=graph['玩法_3v3_queue_'+mode]['recognition']['param']
  assert node['any_of']==['玩法_3v3_queue_current_'+mode,
                        '玩法_3v3_queue_legacy_'+mode,'玩法_3v3_queue_estimate_'+mode]
  assert graph['玩法_3v3_queue_estimate_'+mode]['recognition']['param']['all_of']==[
   '玩法_3v3_queue_red','玩法_3v3_matching_page','玩法_3v3_queue_estimate_selected_'+mode,
   '玩法_3v3_queue_estimate_elapsed_text','玩法_3v3_queue_estimate_elapsed_time',
   '玩法_3v3_queue_estimate_label']
 for name,node in graph.items():
  if name.startswith('玩法_3v3_queue_estimate_'):
   assert node['action']=={'type':'DoNothing'}
   assert node['next']==node['on_error']==[]


@pytest.mark.parametrize('mode,value,want',[
 ('beginner','已选难度:新手',True),('beginner','已选难度： 新手',True),
 ('difficult','已选难度:困难',True),('beginner','已选难度:困难',False),
 ('difficult','已选难度:新手',False),('beginner','新手',False),
 ('beginner','选难度:新手',False),('beginner','已选难度:新手 预计',False)])
def test_estimated_queue_requires_the_complete_selected_difficulty(graph,mode,value,want):
 pattern=graph['玩法_3v3_queue_estimate_selected_'+mode]['recognition']['param']['expected'][0]
 assert bool(re.search(pattern,value)) is want


@pytest.mark.parametrize('leaf,value,want',[
 ('elapsed_text','匹配中',True),('elapsed_text','正在匹配',False),
 ('elapsed_text','匹配中00:02',False),('elapsed_time','00:02',True),
 ('elapsed_time','12：59',True),('elapsed_time','00:60',False),
 ('elapsed_time','0:02',False),('elapsed_time','预计00:02',False),
 ('label','预计时间',True),('label','预计',False),('label','预计时间02:02',False)])
def test_estimated_queue_status_elapsed_and_estimate_label_are_whole_fields(graph,leaf,value,want):
 pattern=graph['玩法_3v3_queue_estimate_'+leaf]['recognition']['param']['expected'][0]
 assert bool(re.search(pattern,value)) is want


@pytest.mark.parametrize('leaf,observed_box',[
 ('selected_beginner',(800,664,152,23)),('elapsed_text',(804,691,91,24)),
 ('elapsed_time',(915,691,68,23)),('label',(1109,667,76,19))])
def test_estimate_rois_contain_the_recorded_whole_fields_without_other_clock(graph,leaf,observed_box):
 x,y,w,h=graph['玩法_3v3_queue_estimate_'+leaf]['recognition']['param']['roi']
 left,top,width,height=observed_box
 assert x<=left and y<=top and x+w>=left+width and y+h>=top+height
 if leaf=='elapsed_text':assert x+w<=910
 if leaf=='elapsed_time':assert x+w<=1100
 if leaf=='selected_beginner':assert x+w<=1100
 if leaf=='label':assert y+h<=690
