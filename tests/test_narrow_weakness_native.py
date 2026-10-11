"""Actual private status-bubble frame and every missing-proof counterexample."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context
from test_three_v_three_queue_native import leaves


@pytest.mark.parametrize('file',['sep22-narrow-r19-2.png','sep22_r20_progress1.png'])
def test_actual_status_and_every_mask_keep_control_disabled(native,graph,file):
    image=frame(file)
    def check(reco):
        assert reco('玩法_narrow_weakness_notice',image).hit
        assert not reco('玩法_narrow_hud',image).hit
        assert not reco('玩法_narrow_jump',image).hit
        for name in ['玩法_'+n for n in ('narrow_weakness_ring_left','narrow_weakness_ring_bottom',
            'narrow_weakness_text','narrow_left_bar','narrow_right_bar','narrow_left_score_full',
            'slide_icon','jump_white')]:
            x,y,w,h=graph[name]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_weakness_notice',masked).hit,name
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',['sep22-narrow-r18-2.png','goal_narrow_results_observe_02.png',
    'goal_narrow_results_observe_03.png','goal_narrow_final_result_stable.png',
    'goal_narrow_ready_current.png','prepare_live.png','shop_d_dialog.png'])
def test_other_pages_are_not_a_weakness_wait(native,file):
    image=frame(file)
    def check(reco):assert not reco('玩法_narrow_weakness_notice',image).hit
    in_native_context(native,image,check)
