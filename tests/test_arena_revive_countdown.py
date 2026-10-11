"""The complete single-digit crop remains diagnostic, separate from waiting."""
import re
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


def test_revive_countdown_recognizes_the_whole_crop_with_the_original_digit_contract(graph):
 assert graph['玩法_arena_revive_countdown']['recognition']=={
  'type':'OCR','param':{'roi':[595,95,95,90],'expected':['^[0-9]$'],'threshold':.8,'only_rec':True}}
 node=graph['玩法_arena_revive_wait']
 assert node['recognition']['param']['all_of']==['玩法_'+name for name in (
  'arena_revive_green','arena_revive_title','arena_revive_button','arena_revive_skip')]
 assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


@pytest.mark.parametrize('value,want',[('1',True),('5',True),('0',True),
 ('-',False),('',False),('10',False),('倒数1',False),('1秒',False)])
def test_revive_countdown_never_substitutes_a_dash_or_partial_number(graph,value,want):
 pattern=graph['玩法_arena_revive_countdown']['recognition']['param']['expected'][0]
 assert bool(re.search(pattern,value)) is want
