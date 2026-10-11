"""Replay both live checkbox states which stopped the r140 device runs."""
import pytest
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from test_invitation_settings_native import native,settings_base,base_native,graph
from test_gameplay_visuals import frame,in_native_context

UNCHECKED='6e0ef7dc631d4b0ab5942a95b3fecec2-da0c0db820b041b9a5d3198629016480.png'
CHECKED='7e6bb3dbf9b74b4f9f553bb84a2a28cf-6ece6a6a582046f890339cfbfa7dd560.png'


@pytest.mark.parametrize('desired',[False,True])
def test_actual_checkbox_toggle_proofs(native,desired):
    unchecked=frame(UNCHECKED);checked=frame(CHECKED)
    def run(reco):
        class Session:
            def __init__(self):self.state=not desired;self.calls=[]
            def capture(self):return checked if self.state else unchecked
            def ready(self,*a):pass
            def click(self,x,y):
                assert 875<x<895 and 302<y<324
                self.calls.append((x,y));self.state=desired;return True
        s=Session();flow=GameplayFlow(s,reco,pause=lambda:None)
        ui=InvitationUI(flow);ui.opened=True;ui.set(desired)
        assert len(s.calls)==1 and flow.evidence[-1]['success']
        assert flow.evidence[-1]['frame_age_ms']<=1700
    in_native_context(native,unchecked,run)


@pytest.mark.parametrize('filename',[
    '426ff8e5e99e46bbab98ea69c02474a4-7c25cc9603174e9a92915459d27a59e1.png',
    '7cc5751507954a6ba38424eb47b4765c-39aa178db7f845f6a389f41d551a66c6.png'])
def test_actual_scroll_still_requires_fresh_full_settings_page(native,filename):
    image=frame(filename)
    def run(reco):
        calls=[]
        class Session:
            def ready(self,*a):pass
            def capture(self):return image
            def swipe(self,*args):
                assert flow.now()-flow.captured_at<=1.7
                calls.append(args);return True
        flow=GameplayFlow(Session(),reco,pause=lambda:None)
        ui=InvitationUI(flow);ui.opened=True;ui.scroll()
        assert calls==[(1120,420,1120,260,500)]
    in_native_context(native,image,run)
