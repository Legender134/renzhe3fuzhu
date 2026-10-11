"""Both observed text positions retain the complete multiplication prefix."""
import pytest
from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.visual_flow import GuardedVisualFlow
from ninja_daily import arena_rank

@pytest.mark.parametrize('name',['sep26_r70_last-3.png','goal_arena_rank_sample_after.png'])
def test_complete_amount_in_old_and_current_cooldown(native,name):
    image=frame(name)
    def run(reco):
        class Session:
            def ready(self,*args):pass
            def capture(self):return image
            def click(self,*args):pytest.fail('read-only cooldown')
        f=GuardedVisualFlow(Session(),reco,now=lambda:0.)
        f.capture()
        assert arena_rank._text(f,'cooldown_amount')=='×1510'
        assert f.hit('arena_rank_cooldown')
        assert not f.hit('arena_rank_claimable')
    in_native_context(native,image,run)

def test_missing_amount_cannot_prove_cooldown(native,graph):
    image=frame('sep26_r70_last-3.png').copy()
    x,y,w,h=graph['玩法_arena_rank_cooldown_amount']['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def run(reco):assert reco('玩法_arena_rank_cooldown',image).hit is False
    in_native_context(native,image,run)
