"""The legacy title keeps its full proof when using the packaged fast model."""
import re
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


def test_legacy_title_uses_packaged_model_without_changing_its_visual_contract(graph):
    node=graph['玩法_arena_score']
    assert node['recognition']=={'type':'OCR','param':{
        'roi':[180,60,1050,450],
        'expected':[r'(?:本次得分|本局得分|最终得分|本次成绩)'],
        'threshold':.8,'model':'pve_navigation'}}
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


def test_legacy_title_alone_never_replaces_the_complete_settlement(graph):
    assert graph['玩法_arena_legacy_settlement']['recognition']['param']==dict(
        all_of=['玩法_arena_score','玩法_arena_distance','玩法_arena_confirm'],box_index=0)
    assert graph['玩法_arena_settlement']['recognition']['param']==dict(
        any_of=['玩法_arena_result_score','玩法_arena_result_classic_score','玩法_arena_legacy_settlement'])
    assert graph['玩法_arena_legacy_dismiss']['recognition']['param']==dict(
        all_of=['玩法_arena_legacy_settlement','玩法_arena_confirm'],box_index=1)


@pytest.mark.parametrize('text,want',[
    ('本次得分',True),('本局得分',True),('最终得分',True),('本次成绩',True),
    ('本轮最佳！',False),('经典模式',False),('34813',False),('预计时间',False)])
def test_legacy_title_does_not_admit_hud_numbers_or_new_result_titles(graph,text,want):
    pattern=graph['玩法_arena_score']['recognition']['param']['expected'][0]
    assert bool(re.search(pattern,text)) is want
