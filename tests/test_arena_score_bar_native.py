"""Actual score bar endpoint must not contaminate the complete fraction."""
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


@pytest.mark.parametrize('masked',[None,'score_value','score_goal','score_title'])
def test_actual_postbattle_fraction_and_complete_rows(native,graph,masked):
    image=frame('oct03_r152_score_endpoint.png').copy()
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
                (7,8,'in_progress'),(18582441,20000000,'in_progress'),(1473,1500,'in_progress')]
    in_native_context(native,image,check)
