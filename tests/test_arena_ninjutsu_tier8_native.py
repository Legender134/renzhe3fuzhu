"""Actual post-claim x29 / 5-of-8 frame; masked variants are negative replays."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


@pytest.mark.parametrize('masked',[None,'coins_tier2500_amount','coins_tier2500_bright',
    'ninjutsu_title','ninjutsu_goal','ninjutsu_value'])
def test_actual_ninjutsu_eight_use_tier_requires_complete_row_and_reward(native,graph,masked):
    image=frame('oct03_r150_ninjutsu_tier8.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:image,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (5,8,'in_progress'),(16159076,20000000,'in_progress'),(1384,1500,'in_progress')]
            assert f.details['arena_daily_ninjutsu_active'].hit is False
            assert f.details['arena_daily_ninjutsu_tier8_active'].hit is True
    in_native_context(native,image,check)


def test_previous_four_use_tier_cannot_borrow_eight_use_reward_proof(native):
    image=frame('oct03_r150_ninjutsu_tier4.png')
    def check(reco):
        assert not reco('玩法_arena_daily_ninjutsu_tier8_active',image).hit
        assert not reco('玩法_arena_daily_ninjutsu_tier8_claimable',image).hit
    in_native_context(native,image,check)
