"""Current failed entry pixels require every complete HOME identity leaf."""
from pathlib import Path
import pytest
from test_gameplay_visuals import native,frame,in_native_context

FILE='oct04_narrow_home_entry.png'

@pytest.mark.parametrize('mask',[None,'日常试炼_home','日常试炼_home_gathering_visual','玩法_duel_icon'])
def test_actual_narrow_entry_target_requires_full_home(native,mask):
    root=Path(__file__).resolve().parents[1]
    assert (root/'.local/expanded-gameplay-20260907'/FILE).is_file()
    image=frame(FILE).copy()
    if mask:
        x,y,w,h=native.resource.get_node_data(mask)['recognition']['param']['roi']
        image[y:y+h,x:x+w]=0
    def check(reco):
        result=reco('玩法_home_duel',image)
        assert result.hit is (mask is None)
        if mask is None:assert list(result.box)==[1124,624,2,2]
    in_native_context(native,image,check)
