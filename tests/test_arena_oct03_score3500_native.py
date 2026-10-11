"""Observed 22600564/35000000 row; exact reward identity remains mandatory."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily import arena_daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

@pytest.mark.parametrize('masked',[None,'score_title','score_goal','score_value',
    'weapon_tier16_icon','score_tier3500_amount','weapon_tier16_bright'])
def test_actual_score3500_complete_identity(native,graph,masked):
    name='oct03_r159_score3500.png'
    assert (Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/name).is_file()
    im=frame(name).copy()
    if masked:
        x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
        im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),reco,now=lambda:0.)
        f.capture()
        if masked:
            with pytest.raises(FlowStopped):arena_daily._rows(f)
        else:
            rows=arena_daily._rows(f)
            assert [(r['current'],r['target'],r['state']) for r in rows]==[
                (12,12,'terminal'),(22600564,35000000,'in_progress'),(1818,2500,'in_progress')]
    in_native_context(native,im,check)
