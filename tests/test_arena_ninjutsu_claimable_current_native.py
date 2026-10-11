"""Recorded reward rays: exact quantity and full row remain mandatory."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'ninjutsu_title','ninjutsu_goal','ninjutsu_value',
    'coins_tier2500_amount','coins_tier2500_full_bar'])
def test_actual_ninjutsu_claimable_ray_frame(native,graph,masked):
    im=frame('oct03_r154_ninjutsu_claimable.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            assert f.hit('arena_daily_ninjutsu_tier8_claimable')
            assert [(r['current'],r['target'],r['state']) for r in arena_daily._rows(f)]==[
                (8,8,'tier_claimable'),(19448342,20000000,'in_progress'),(1500,1500,'tier_claimable')]
    in_native_context(native,im,check)
