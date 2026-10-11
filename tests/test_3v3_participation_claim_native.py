"""Observed completed participation row; host gestures below are stubs."""
import pytest
from types import SimpleNamespace
from test_duel_daily_objectives import native,base_native
from test_gameplay_visuals import frame,in_native_context
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from ninja_daily.daily_objectives import read_3v3_daily


def test_completed_row_retains_s29_page_identity_without_a_fraction(native):
    img=frame('oct02_r130_daily_probe.png')
    def check(reco):
        for name in ('s29_top_participate_claimable','s29_top','top'):
            result=reco('玩法_3v3_daily_'+name,img)
            assert result.hit,(name,result.raw_detail)
        assert not reco('玩法_3v3_daily_s29_top_participate_value',img).hit
    in_native_context(native,img,check)


@pytest.mark.parametrize('roi',[(535,212,270,38),(1007,211,78,35),(989,216,16,24),
                               (565,125,155,42),(535,585,220,38),(1125,95,75,70)])
def test_missing_row_identity_button_or_panel_never_authorizes_claim(native,roi):
    img=frame('oct02_r130_daily_probe.png');x,y,w,h=roi;img[y:y+h,x:x+w]=0
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_s29_top_participate_claimable',img).hit)


@pytest.mark.parametrize('file',['oct02_r124_s29_daily_probe.png','shop_d_dialog.png','oct02_manual_3v3_result_stable3.png'])
def test_incomplete_row_or_other_screen_cannot_claim(native,file):
    img=frame(file)
    assert not in_native_context(native,img,lambda r:r('玩法_3v3_daily_s29_top_participate_claimable',img).hit)


def test_actual_full_panel_reader_dispatches_only_the_observed_row_then_preserves_unknown_result(native):
    images={k:frame(v) for k,v in {'lobby':'oct02_r129_manual_lobby_stable.png',
        'top':'oct02_r130_daily_probe.png','bottom':'oct02_r131_daily_bottom.png'}.items()}
    class Session:
        deadline=None
        scene='lobby'
        def __init__(self):self.calls=[]
        def ready(self,*a):pass
        def capture(self):return images[self.scene]
        def click(self,x,y):
            if self.scene=='lobby':
                assert 850<=x<=935 and 74<=y<=99
                self.calls.append('open');self.scene='top'
            else:
                assert self.scene=='top' and 1007<=x<=1085 and 211<=y<=246
                self.calls.append('claim')
            return True
        def swipe(self,x,y,x2,y2,duration):
            self.calls.append('scroll');self.scene='bottom' if y2<y else 'top';return True
    session=Session();diagnostics=[]
    journal=SimpleNamespace(record_diagnostic=lambda image:diagnostics.append(image) or {'path':'private.png'})
    def check(reco):
        f=GameplayFlow(session,reco,journal=journal,pause=lambda:None)
        with pytest.raises(FlowStopped):read_3v3_daily(f)
        attempts=[e for e in f.evidence if e.get('kind')=='daily_claim_attempt']
        assert len(attempts)==1 and attempts[0]['acknowledged'] and not attempts[0]['claimed']
        assert f.starts==f.completed==0 and len(diagnostics)==1
    in_native_context(native,images['lobby'],check)
    assert session.calls==['open','scroll','scroll','claim']
