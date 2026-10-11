"""Actual left hammer/right coin reward must retain every receipt proof."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
ITEMS=[{'name':'忍币','quantity':11000},{'name':'铁锤','quantity':29}]

@pytest.mark.parametrize('masked',[None,'reward_title','reward_reverse_hammer_name',
    'reward_reverse_hammer_quantity','reward_reverse_coins_name','reward_reverse_coins_quantity',
    'arena_quiz','arena_shop','title','confirm'])
def test_actual_reverse_reward_requires_full_source_and_items(native,graph,masked):
    im=frame('oct03_r155_reverse_reward.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._reward(f)
        else:
            assert f.hit('arena_daily_reward_reverse')
            assert arena_daily._reward(f)==ITEMS
    in_native_context(native,im,check)
