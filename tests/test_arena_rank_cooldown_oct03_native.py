"""An animated currency icon must not become an extra amount character."""
from types import SimpleNamespace

import pytest

from test_arena_rank_native import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.arena_rank import _state
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped

FILE='5580e461b2a7415a85f780e949c133d5-880fa3faff3f4f6faf9d9abcb915f43c.png'


def test_actual_cooldown_reads_complete_amount_and_timer_twice(native):
    image=frame(FILE)
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:image),reco)
        for _ in range(2):
            f.capture()
            assert _state(f,readonly=True)=={'state':'cooldown','amount':1325,'timer':'20小时55分'}
    in_native_context(native,image,run)


@pytest.mark.parametrize('field',['label','cooldown_amount','cooldown_timer'])
def test_incomplete_cooldown_cannot_complete_pending_claim(native,graph,field):
    image=frame(FILE)
    x,y,w,h=graph['玩法_arena_rank_'+field]['recognition']['param']['roi']
    image[y:y+h,x:x+w]=0
    def run(reco):
        f=GuardedVisualFlow(SimpleNamespace(ready=lambda *a:None,capture=lambda:image),reco)
        f.capture()
        with pytest.raises(FlowStopped):_state(f,readonly=True)
    in_native_context(native,image,run)
