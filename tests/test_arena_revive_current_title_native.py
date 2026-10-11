"""Actual September revive title previously misread 忍 as 边."""
import pytest
from test_arena_revive_countdown import graph
from test_narrow_result_visuals import native,base_native
from test_gameplay_visuals import frame,in_native_context
import test_arena_revive_small_green_native as chain

CURRENT='sep26_r80c_last-5.png'

@pytest.mark.parametrize('masked',[None,'green','title','button','skip'])
def test_actual_current_title_still_needs_all_four_fields(native,graph,masked):
    image=frame(CURRENT).copy()
    if masked:
        x,y,w,h=graph['玩法_arena_revive_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        assert reco('玩法_arena_revive_wait',image).hit is (masked is None)
    in_native_context(native,image,check)

def test_actual_title_keeps_wait_only_production_scope(native,monkeypatch):
    monkeypatch.setattr(chain,'CURRENT',CURRENT)
    monkeypatch.setattr(chain,'OLD',(CURRENT,))
    chain.test_native_production_arena_scope_waits_without_input_until_two_final_frames(native)
