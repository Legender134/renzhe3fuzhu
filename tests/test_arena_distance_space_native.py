"""Actual #93 intro/final and earlier full-score layouts; no device input."""
import json
import pytest
from test_narrow_result_visuals import native, base_native, graph
from test_gameplay_visuals import frame, in_native_context


@pytest.mark.parametrize('file,final_node', [
    ('goal_arena_whole_r6_diagnostic-5.png', None),
    ('goal_arena_r6_afterstop_current.png', 'arena_result_score'),
    ('goal_arena_small_green_current.png', 'arena_result_classic_score'),
    ('goal_arena_first_score_page.png', 'arena_result_score'),
])
def test_native_distance_preserves_actual_intro_and_complete_final_boundaries(native, graph, file, final_node):
    image = frame(file)

    def check(reco):
        result = reco('玩法_arena_result_distance', image)
        print('distance-actual', file, result.hit, json.dumps(result.raw_detail, ensure_ascii=False), flush=True)
        assert result.hit is True
        if final_node is None:
            # The failed intro really has neither title nor confirmation.
            # A repaired distance leaf alone must never become final proof.
            for name in ('arena_result_score_pending', 'arena_result_score_animation',
                         'arena_settlement', 'arena_dismiss'):
                assert reco('玩法_' + name, image).hit is False, name
        else:
            assert reco('玩法_' + final_node, image).hit is True
            assert reco('玩法_arena_dismiss', image).hit is True
            x, y, w, h = graph['玩法_arena_result_distance']['recognition']['param']['roi']
            masked = image.copy(); masked[y:y+h, x:x+w] = 0
            assert reco('玩法_' + final_node, masked).hit is False
            assert reco('玩法_arena_dismiss', masked).hit is False

    in_native_context(native, image, check)
