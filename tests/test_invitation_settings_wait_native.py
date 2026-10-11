"""The actual settings page must not exhaust its wait on large OCR guards."""
import time
from types import SimpleNamespace

import pytest

from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.invite_settings import InvitationUI
from ninja_daily.visual_flow import FlowStopped
from test_invitation_settings_native import native,settings_base,base_native,graph
from test_gameplay_visuals import frame,in_native_context

FILE='3852853b7f0d4996b1b3a1e53db48e9d-25252639c20040dcb2acb033d9465b7d.png'


def test_actual_home_to_settings_wait_retains_scope_and_six_second_bound(native):
    home=frame('oct03_r139_rank_a_03.png');settings=frame(FILE)
    def run(reco):
        class Session:
            def __init__(self):self.image=home;self.calls=[]
            def ready(self,*args):pass
            def capture(self):return self.image
            def click(self,x,y):
                assert 1200<x<1280 and 0<y<80
                self.calls.append((x,y));self.image=settings;return True
        s=Session();f=GameplayFlow(s,reco,pause=lambda:None)
        original=f.recognize;wait=f.wait;times=[]
        def timed(*a,**kw):
            start=time.monotonic();result=wait(*a,**kw);times.append(time.monotonic()-start)
            return result
        f.wait=timed
        ui=InvitationUI(f);ui.enter()
        assert ui.opened and len(s.calls)==1 and len(times)==1 and times[0]<6
        assert f.recognize is original
    in_native_context(native,home,run)


@pytest.mark.parametrize('guard',['pause_dialog','unknown_dialog','navigation_revive'])
def test_scoped_settings_wait_still_stops_on_danger(native,guard):
    image=frame(FILE)
    mapped='玩法_pve_navigation_'+('pve_revive' if guard=='navigation_revive' else guard)
    def run(reco):
        def recognize(name,value):
            if name==mapped:return SimpleNamespace(hit=True,box=None)
            return reco(name,value)
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:image)
        f=GameplayFlow(s,recognize,pause=lambda:None)
        with pytest.raises(FlowStopped,match='弹窗'):
            f._arena_menu_call(lambda:f.wait('dnd_page',6,allowed=('home',)))
        assert f.recognize is recognize
    in_native_context(native,image,run)
