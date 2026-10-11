from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_recorded_mvp_badge_still_requires_lower_bar_text_scores_and_controls(native,graph):
    image=frame('sep22-narrow-r23-2.png')
    def check(reco):
        assert not reco('玩法_narrow_left_bar',image).hit
        assert reco('玩法_narrow_left_mvp',image).hit
        assert reco('玩法_narrow_boss_hud',image).hit
        for leaf in ('narrow_left_bar_short','narrow_mvp_text','narrow_right_bar',
                     'narrow_left_score_full','narrow_right_score','flip_stem','jump_white'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_hud',masked).hit,leaf
        for file in ('goal_narrow_final_result_stable.png','goal_narrow_result_progress_stable.png',
                     'expanded_arena_fix9_paused.png','shop_d_dialog.png'):
            assert not reco('玩法_narrow_left_mvp',frame(file)).hit,file
    in_native_context(native,image,check)
