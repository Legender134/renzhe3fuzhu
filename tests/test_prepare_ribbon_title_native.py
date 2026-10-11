"""Mandatory current top title and exact original-ROI negatives."""
import cv2,numpy as np,pytest
from test_summon_room_current import native,base_native
from test_gameplay_visuals import in_native_context,REPO

def actual():
    p=REPO/'.local/expanded-gameplay-20260907/oct04_r182_prepare_ribbon_title.png'
    assert p.exists(),'mandatory current ribbon title fixture missing'
    im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    assert im.shape==(720,1280,3)
    return im

def test_current_top_title_and_original_lobby_are_proved(native):
    im=actual()
    def check(r):
        assert r('玩法_prepare_lobby',im).hit
        assert r('玩法_prepare_title_收集礼带',im).hit
        assert not r('玩法_prepare_title_守护春日',im).hit
        assert not r('玩法_prepare_title_收集金币',im).hit
    in_native_context(native,im,check)

@pytest.mark.parametrize('x',[237,274,311,348])
def test_current_top_title_needs_each_complete_identity_character(native,x):
    im=actual();im[113:152,x:x+37]=0
    assert not in_native_context(native,im,lambda r:r('玩法_prepare_title_收集礼带',im).hit)

@pytest.mark.parametrize('target',[(200,300),(650,108),(237,400)])
def test_complete_title_outside_top_roi_cannot_prove_selected_level(native,target):
    im=actual();text=im[113:152,237:385].copy();im[108:162,235:495]=0
    x,y=target;im[y:y+39,x:x+148]=text
    assert not in_native_context(native,im,lambda r:r('玩法_prepare_title_收集礼带',im).hit)
