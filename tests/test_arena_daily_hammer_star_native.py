"""Actual 44 hammer/425 competitive coins and independent field masks."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'reward_title','reward_reverse_hammer_name',
    'reward_reverse_hammer_quantity','reward_hammer_star_name','reward_hammer_star_quantity',
    'arena_quiz','arena_shop','title','confirm'])
def test_actual_hammer_star_requires_full_source_and_items(native,graph,masked):
    im=frame('oct03_r158_hammer_star_reward.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._reward(f)
        else:
            assert f.hit('arena_daily_reward_hammer_star')
            assert arena_daily._reward(f)==[{'name':'铁锤','quantity':44},{'name':'竞技币','quantity':425}]
    in_native_context(native,im,check)
