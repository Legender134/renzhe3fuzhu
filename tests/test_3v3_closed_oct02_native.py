"""The complete closed message must survive the S29 outlined text."""
import pytest
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context

CURRENT='6b9f031e797f4b158b2ff57b9e62e266-c0bf821d7e0a4486948cc877e6d18a85.png'

def test_current_closed_lobby(native):
    img=frame(CURRENT)
    assert in_native_context(native,img,lambda r:r('玩法_3v3_daily_closed',img).hit)

@pytest.mark.parametrize('roi',[(95,8,220,70),(849,77,76,24),(923,460,29,29),(910,449,175,40)])
def test_closed_status_needs_page_task_label_and_entire_closed_message(native,roi):
    img=frame(CURRENT);x,y,w,h=roi;img[y:y+h,x:x+w]=0
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_closed',img).hit)

@pytest.mark.parametrize('file',['oct02_r123_3v3_s29.png','shop_d_dialog.png','oct02_r132_claim_current.png'])
def test_open_or_overlaid_page_is_not_closed(native,file):
    img=frame(file)
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_closed',img).hit)
