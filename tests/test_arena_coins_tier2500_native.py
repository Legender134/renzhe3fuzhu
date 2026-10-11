"""Current device frame and explicitly masked negative replay, no input."""
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'coins_tier2500_amount','coins_tier2500_bright','coins_title','coins_goal','coins_value'])
def test_actual_second_tier_requires_complete_row_and_enabled_reward(native,graph,masked):
    image=frame('sep26_r69_last-2.png').copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def run(reco):
        class Session:
            def ready(self,*args):pass
            def capture(self):return image
            def click(self,*args):pytest.fail('read-only')
        f=GuardedVisualFlow(Session(),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (1248,2500,'in_progress'),(1,8,'in_progress'),(241,700,'in_progress')]
            assert f.details['arena_daily_coins_active'].hit is False
    in_native_context(native,image,run)

@pytest.mark.parametrize('name',['sep26_r69_last.png','sep26_r65b_last-3.png','goal_arena_component_daily_after.png'])
def test_old_tier_modal_and_completed_row_do_not_match_second_tier(native,name):
    image=frame(name)
    in_native_context(native,image,lambda reco:assert_miss(reco,image))

def assert_miss(reco,image):
    assert reco('玩法_arena_daily_coins_tier2500_active',image).hit is False

@pytest.mark.parametrize('masked',[None,'coins_tier2500_amount','coins_tier2500_full_bar','coins_goal','coins_value'])
def test_actual_completed_tier_with_reward_rays(native,graph,masked):
    image=frame('sep26_r74_before.png').copy()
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
            assert rows[0]['current']==rows[0]['target']==2500
            assert rows[0]['state']=='tier_claimable'
            assert f.details['arena_daily_coins_tier2500_active'].hit is False
    in_native_context(native,image,run)
