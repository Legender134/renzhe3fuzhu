"""Recorded full monster bar with reward rays needs all claimable proofs."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'monsters_title','monsters_tier1500_amount',
    'monsters_tier1500_full_bar','monsters_goal','monsters_value'])
def test_actual_full_monster_row_cannot_borrow_partial_proof(native,graph,masked):
    im=frame('oct03_r153_monsters_claimable.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        assert not f.hit('arena_daily_monsters_tier1500_active')
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            assert f.hit('arena_daily_monsters_tier1500_claimable')
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (8,8,'tier_claimable'),(19448342,20000000,'in_progress'),(1500,1500,'tier_claimable')]
    in_native_context(native,im,check)
