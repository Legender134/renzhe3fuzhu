"""Actual x44 tier after automatically confirming the x29 reward."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'coins_tier4500_amount','coins_tier2500_bright','coins_title','coins_goal','coins_value'])
def test_actual_third_tier_complete_identity(native,graph,masked):
    image=frame('sep26_r76_last.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def run(reco):
        from types import SimpleNamespace
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:image,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (4084,4500,'in_progress'),(4,8,'in_progress'),(478,700,'in_progress')]
            assert f.details['arena_daily_coins_active'].hit is False
    in_native_context(native,image,run)

@pytest.mark.parametrize('file',['sep26_r69_last-2.png','sep26_r74_before.png','goal_arena_component_daily_after.png'])
def test_other_coin_tiers_do_not_match(native,file):
    image=frame(file)
    def check(reco):
        assert not reco('玩法_arena_daily_coins_tier4500_active',image).hit
        assert not reco('玩法_arena_daily_coins_tier4500_claimable',image).hit
    in_native_context(native,image,check)

@pytest.mark.parametrize('masked',[None,'coins_tier4500_amount','coins_tier2500_full_bar','coins_goal','coins_value'])
@pytest.mark.parametrize('file',['sep26_r78_lobby_before.png','sep26_r79_last.png'])
def test_actual_full_third_tier_with_reward_glow(native,graph,masked,file):
    image=frame(file).copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
        if masked=='coins_tier2500_full_bar':
            # At the low-glow phase the enabled strip is also visible.
            x,y,w,h=graph['玩法_arena_daily_coins_tier2500_bright']['recognition']['param']['roi']
            image[y:y+h,x:x+w]=0
    def check(reco):
        from types import SimpleNamespace
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:image,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [r['state'] for r in rows]==['tier_claimable']*3
            assert [r['target'] for r in rows]==[4500,8,700]
            if file=='sep26_r78_lobby_before.png':
                assert f.details['arena_daily_coins_tier4500_active'].hit is False
    in_native_context(native,image,check)
