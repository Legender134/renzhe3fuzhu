"""The actual purple question glyph must prove both empty captain-room seats."""
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import frame,in_native_context

CURRENT='502fedeb8b3e4b50affad3c09b2d21ac-0e0a4c4afbd74b4b8d7e57e0632e6be2.png'

@pytest.mark.parametrize('file',[CURRENT,'oct02_r133_next_11.png','goal_3v3_return_team_research.png',
    'goal_3v3_fast_guards_observe_01.png'])
def test_current_and_previous_full_solo_rooms(native,file):
    img=frame(file)
    assert in_native_context(native,img,lambda r:r('玩法_3v3_solo_team',img).hit)

@pytest.mark.parametrize('slot',[1,2])
def test_current_solo_still_needs_each_complete_question(native,slot):
    img=frame(CURRENT);x=395 if slot==1 else 659;img[298:360,x:x+48]=0
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_join',img).hit)

def test_question_model_preserves_crop_confidence_and_exact_glyph(graph):
    for slot,x in ((1,395),(2,659)):
        p=graph[f'玩法_3v3_empty_question_{slot}']['recognition']['param']
        assert p==dict(roi=[x,298,48,62],expected=[r'^[?？]$'],threshold=.8,only_rec=True,model='pve_navigation')
