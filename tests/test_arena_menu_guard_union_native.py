"""Menu dialog union retains the ranking guard's verified stop vocabulary."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context


def test_menu_uses_the_same_verified_union_parameters(graph):
    from arena_rank_graphs import arena_rank_graphs
    rank=arena_rank_graphs()['竞技场排名奖励']['玩法_arena_rank_dialog_guard']['recognition']
    assert graph['玩法_arena_menu_dialog_guard']['recognition']==rank


@pytest.mark.parametrize('filename,blocked',[
    ('expanded_arena_fix9_paused.png',True),
    ('expanded_fix10_arena_exit_dialog.png',True),
    ('oct02_expired_stable.png',True),
    ('sep26_r59_last-5.png',False),
    ('sep26_r58_last-5.png',False),
    ('goal_arena_component_prep_bottom.png',False),
])
def test_actual_menu_dialogs_and_preparation(native,filename,blocked):
    image=frame(filename)
    def run(reco):
        assert reco('玩法_arena_menu_dialog_guard',image).hit is blocked
    in_native_context(native,image,run)
