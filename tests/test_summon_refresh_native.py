"""Real selected-grade refresh requires every same-frame source and filter."""
import pytest
from test_summon_room_current import native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_actual_s_refresh_accepts_only_complete_page_and_selected_grade(native):
    im=frame('sep26_summon_r50_last.png')
    def check(r):
        assert r('玩法_summon_refresh_S',im).hit
        assert not r('玩法_summon_refresh_SS+',im).hit
        for x,y,w,h in ([95,3,285,93],[1000,632,240,72],[897,151,52,42],
                        [870,163,14,14],[997,151,90,42],[970,163,14,14],[1065,140,160,60]):
            masked=im.copy();masked[y:y+h,x:x+w]=0
            assert not r('玩法_summon_refresh_S',masked).hit,(x,y,w,h)
    in_native_context(native,im,check)