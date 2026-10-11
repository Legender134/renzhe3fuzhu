"""Observed next tiers after the helper's owned reverse reward confirmation."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'ninjutsu_title','ninjutsu_goal','ninjutsu_value',
    'coins_tier4500_amount','coins_tier2500_bright','monsters_title','monsters_goal',
    'monsters_value','monsters_tier2500_amount','monsters_tier1500_icon','monsters_tier1500_bright'])
def test_observed_next_rows_require_complete_identity_and_exact_reward(native,graph,masked):
    im=frame('oct03_r156_next_tiers.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (9,12,'in_progress'),(19448342,20000000,'in_progress'),(1511,2500,'in_progress')]
    in_native_context(native,im,check)

def test_previous_tier_does_not_borrow_new_reward_proofs(native):
    im=frame('oct03_r154_ninjutsu_claimable.png')
    def check(reco):
        for part in ('ninjutsu_tier12_active','ninjutsu_tier12_claimable',
                     'monsters_tier2500_active','monsters_tier2500_claimable'):
            assert not reco('玩法_arena_daily_'+part,im).hit
    in_native_context(native,im,check)
