"""Arena reuses the existing narrow light models without changing wait identity."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

def test_wait_leaves_keep_original_entire_crops_text_and_threshold(graph):
    for name in ('relay_title','relay_remaining','loading_bottom_text'):
        original=graph['玩法_'+name]['recognition']['param']
        fast=graph['玩法_narrow_fast_'+name]['recognition']['param']
        assert fast==dict(original,model='pve_navigation')
    assert graph['玩法_arena_loading_without_center_text']['recognition']['param']['any_of']==[
        '玩法_loading_black','玩法_narrow_fast_loading_bottom_text']

@pytest.mark.parametrize('file,node',[
    ('sep26_r72_progress2.png','relay_selector'),
    ('goal_black_frame_live2.png','relay_selector'),
    ('goal_black_frame_live3.png','relay_selector'),
    ('sep22_r23_recover_final.png','loading')])
def test_original_and_light_recognize_actual_waits_and_reject_live_frames(native,file,node):
    image=frame(file)
    fast='玩法_narrow_fast_relay_selector' if node=='relay_selector' else '玩法_arena_loading_without_center_text'
    def check(reco):
        assert reco('玩法_'+node,image).hit
        assert reco(fast,image).hit
        for name in ('sep26_r72_last-9.png','sep26_r74_combat_progress1.png'):
            assert not reco(fast,frame(name)).hit
    in_native_context(native,image,check)
