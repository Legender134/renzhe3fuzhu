"""Actual Oct3 classic button: fixed words remove detector-box jitter."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

FILE='oct03_classic_timeout.png'

@pytest.mark.parametrize('masked',[None,'classic_right_green','classic_right_text','classic_right_mode'])
def test_actual_classic_identity_uses_fixed_word_crop_and_all_positive_proofs(native,graph,masked):
    image=frame(FILE).copy()
    if masked:
        x,y,w,h=graph['玩法_'+masked]['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        result=reco('玩法_classic_right',image)
        assert result.hit is (masked is None)
        if masked is None:
            assert list(result.box)==[990,584,148,85]
            assert list(reco('玩法_arena_classic',image).box)==list(result.box)
    in_native_context(native,image,check)
