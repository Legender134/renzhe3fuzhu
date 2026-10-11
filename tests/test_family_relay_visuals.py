"""Read-only actual family selector proofs; never emulator acceptance."""
import json
from pathlib import Path

import pytest

from test_gameplay_visuals import frame, in_native_context, native


@pytest.fixture(scope='module')
def relay_graph():
    import sys
    root=Path(__file__).resolve().parents[1]
    sys.path.insert(0,str(root/'scripts'))
    from gameplay_graphs import gameplay_graphs
    source=root/'.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46'
    if not source.exists():pytest.skip('pinned source unavailable')
    return gameplay_graphs(source)['扩展玩法']


@pytest.mark.parametrize('file',['goal_black_frame_live2.png','goal_black_frame_live3.png'])
def test_native_actual_free_family_slot_needs_all_proofs(native,relay_graph,file):
    image=frame(file)
    parts=['relay_title','family_free_relay_remaining','family_free_relay_hair',
        'family_free_relay_face','family_free_relay_outline',
        'family_free_relay_level','family_free_relay_price']
    def check(reco):
        for part in parts:
            detail=reco('玩法_'+part,image,relay_graph)
            assert detail.hit,(part,getattr(detail,'all_results',None))
        assert reco('玩法_family_free_relay',image,relay_graph).hit
        for part in parts:
            x,y,w,h=relay_graph['玩法_'+part]['recognition']['param']['roi']
            masked=image.copy()
            # Black is itself the outline's positive color; erase it with white.
            masked[y:y+h,x:x+w]=255 if part=='family_free_relay_outline' else 0
            assert not reco('玩法_family_free_relay',masked,relay_graph).hit,part
    in_native_context(native,image,check)


@pytest.mark.parametrize('file',['goal_forest_unknown_diagnostic.png',
    'goal_forest_after_stop.png','expanded_arena_fix9_paused.png','shop_d_dialog.png'])
def test_native_family_selector_rejects_unrelated_actual_pages(native,relay_graph,file):
    image=frame(file)
    assert not in_native_context(native,image,lambda r:r('玩法_family_free_relay',image,relay_graph).hit)
