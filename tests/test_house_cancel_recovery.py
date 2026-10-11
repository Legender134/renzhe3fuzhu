"""A completed training claim must not start another paid training session."""
import pytest
from ninja_daily.policy import FIXED, DENIED
from test_gameplay_visuals import native, frame, in_native_context


def test_recovery_routes_only_the_proved_cancel_before_normal_house_entry():
    assert FIXED['小屋修炼entry']['next']==[
        '小屋取消继续修炼','[JumpBack]小屋修炼入口','小屋修炼任务出错']
    assert '确定继续修炼' in DENIED
    assert FIXED['小屋取消继续修炼']['action']['param']['target']==[467,526,4,4]


def test_current_house_cancel_and_missing_prompt_never_select_confirm(native):
    assert native.resource.override_pipeline(FIXED)
    im=frame('sep26_free_daily_progress1.png')
    def check(reco):
        result=reco('小屋取消继续修炼',im)
        assert result.hit,result.raw_detail
        box=result.box
        assert 420<=box.x<530 and 500<=box.y<570
        for x,y,w,h in [(420,330,440,85),(420,500,110,65)]:
            masked=im.copy();masked[y:y+h,x:x+w]=0
            assert not reco('小屋取消继续修炼',masked).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('file',['shop_d_dialog.png','sep26_daily_switch.png','duel_back_home.png'])
def test_other_pages_do_not_authorize_house_cancel(native,file):
    assert native.resource.override_pipeline(FIXED)
    im=frame(file)
    def check(reco):assert not reco('小屋取消继续修炼',im).hit
    in_native_context(native,im,check)
