import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


@pytest.mark.parametrize('file,node',[
    ('goal_black_frame_live2.png','relay_selector'),
    ('goal_black_frame_live3.png','relay_selector'),
    ('sep22_r23_recover_final.png','loading')])
def test_recorded_wait_models_keep_original_positive_and_reject_battle(native,file,node):
    image=frame(file)
    def check(reco):
        assert reco('玩法_'+node,image).hit
        assert reco('玩法_narrow_fast_'+node,image).hit
        for file in ('sep22-narrow-r23-2.png','sep22-narrow-r21b-2.png',
                     'goal_narrow_final_result_stable.png'):
            assert not reco('玩法_narrow_fast_'+node,frame(file)).hit
    in_native_context(native,image,check)
