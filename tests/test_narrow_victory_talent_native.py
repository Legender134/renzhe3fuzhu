"""Mandatory observed four-card victory draft and its independent fields."""
from pathlib import Path
import sys
import pytest
from test_gameplay_visuals import native,frame,in_native_context
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from gameplay_graphs import gameplay_graphs

@pytest.mark.parametrize('mask',[None,'title','enemy_pool','random_pool','charge_name',
                                  'select_0','select_1','select_2','select_3'])
def test_actual_four_card_victory_draft_needs_all_fields(native,mask):
    name='oct03_narrow_victory_talent.png'
    assert (ROOT/'.local/expanded-gameplay-20260907'/name).is_file()
    image=frame(name).copy()
    graph=gameplay_graphs(ROOT/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['扩展玩法']
    if mask:
        x,y,w,h=graph['玩法_narrow_won_talent_'+mask]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        hit=reco('玩法_narrow_won_talent_select',image,graph)
        assert hit.hit is (mask is None)
        if mask is None:
            x,y,w,h=hit.box
            assert 105<=x<290 and 525<=y<585 and w>0 and h>0
    in_native_context(native,image,check)
