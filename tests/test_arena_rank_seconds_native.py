"""The recorded integer-hour boundary shows hours plus seconds."""
from types import SimpleNamespace
import pytest
from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.arena_rank import _state
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped

FILE='oct03_r146_battle_a_11.png'


def test_actual_seconds_cooldown_keeps_complete_row_and_amount(native):
    image=frame(FILE)
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:image),reco)
        f.capture()
        assert _state(f,readonly=True)==dict(state='cooldown',amount=1325,timer='18小时37秒')
    in_native_context(native,image,run)


@pytest.mark.parametrize('field',['label','cooldown_amount','cooldown_timer'])
def test_seconds_alone_cannot_authorize_a_cooldown(native,graph,field):
    image=frame(FILE);x,y,w,h=graph['玩法_arena_rank_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:image),reco)
        f.capture()
        with pytest.raises(FlowStopped):_state(f,readonly=True)
    in_native_context(native,image,run)
