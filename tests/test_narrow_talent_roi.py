"""Choice OCR scans button labels without reading card descriptions."""
import re
import pytest
from test_arena_entry_layout import SOURCE,gameplay_graphs


@pytest.fixture(scope='module')
def graph():return gameplay_graphs(SOURCE)['扩展玩法']


@pytest.mark.parametrize('name,roi',[
    ('talent_select',[230,505,195,60]),('talent_free',[230,505,810,60])])
def test_choice_ocr_uses_only_the_original_button_row(graph,name,roi):
    node=graph['玩法_'+name]
    assert node['recognition']=={'type':'OCR','param':{
        'roi':roi,'expected':['^选择$'],'threshold':.8,'model':'pve_navigation'}}
    assert node['action']=={'type':'DoNothing'} and node['next']==node['on_error']==[]


def test_complete_three_card_identity_and_name_proof_remain_separate(graph):
    assert graph['玩法_talent_page']['recognition']['param']==dict(
        all_of=['玩法_'+n for n in ('talent_title','talent_select','talent_middle','talent_right')],
        box_index=0)
    assert graph['玩法_talent_name']['recognition']=={'type':'OCR','param':{
        'roi':[210,345,240,50],'expected':['.+'],'threshold':.8,'model':'pve_navigation'}}
    for name,x in [('talent_middle',535),('talent_right',835)]:
        assert graph['玩法_'+name]['recognition']=={'type':'OCR','param':{
            'roi':[x,505,200,60],'expected':['^选择$'],'threshold':.8,'model':'pve_navigation'}}


@pytest.mark.parametrize('value,want',[
    ('选择',True),('选择初始天赋',False),('刷新',False),('购买',False),
    ('免费选择',False),('选择 10',False),('消耗勾玉选择',False),('',False)])
def test_button_contract_never_accepts_partial_or_cost_wording(graph,value,want):
    for name in ('talent_select','talent_free'):
        assert bool(re.search(graph['玩法_'+name]['recognition']['param']['expected'][0],value)) is want
