"""Actual S28 offer: all independent proof regions are mandatory."""
import pytest
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context


def test_recorded_offer_and_every_required_region(native):
    im=frame('sep26_3v3_r28_failure.png')
    def check(reco):
        node='玩法_3v3_daily_season_reward'
        result=reco(node,im)
        assert result.hit,result.raw_detail
        for roi in ((95,8,220,70),(455,218,350,65),(587,295,130,35),
                    (651,411,43,38),(610,363,35,40),(555,503,30,30),(588,497,108,40)):
            x,y,w,h=roi;masked=im.copy();masked[y:y+h,x:x+w]=(90,90,90)
            assert not reco(node,masked).hit,roi
            assert reco('玩法_3v3_daily_season_reward_surface',masked).hit,roi
        masked=im.copy();masked[210:510,15:395]=(90,90,90)
        assert not reco(node,masked).hit
    in_native_context(native,im,check)


@pytest.mark.parametrize('file',['shop_d_dialog.png','sep22_3v3_notice_still.png',
    'goal_day8_3v3_lobby.png','goal_day8_3v3_daily_panel.png'])
def test_other_pages_do_not_authorize_reward(native,file):
    im=frame(file)
    in_native_context(native,im,lambda reco:assert_no_offer(reco,im))


def assert_no_offer(reco,im):
    assert not reco('玩法_3v3_daily_season_reward',im).hit


def test_partial_offer_over_real_lobby_never_clicks_through(native):
    from ninja_daily.daily_objectives import read_3v3_daily
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.visual_flow import FlowStopped
    im=frame('sep26_3v3_r28_failure.png')
    im[411:449,651:694]=(90,90,90)
    def check(reco):
        class Session:
            deadline=None
            def ready(self,*args):pass
            def capture(self):return im
            def click(self,*args):pytest.fail('partial reward must not click through')
            def block_gestures(self,reason):raise RuntimeError(reason)
        flow=GameplayFlow(Session(),reco,pause=lambda:None)
        with pytest.raises(FlowStopped,match='奖励遮罩仍在'):read_3v3_daily(flow)
        assert not flow.evidence
    in_native_context(native,im,check)
