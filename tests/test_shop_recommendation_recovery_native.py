"""Actual recommendation tab bar can recover HOME without touching products."""
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np
import pytest
from ninja_daily.duel_modes import GameplayFlow
from ninja_daily.visual_flow import FlowStopped
from test_gameplay_visuals import native,in_native_context

def actual(name):
    p=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),'mandatory recommendation recovery frame missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('masked',[None,(250,660,145,60),(475,660,145,60),(710,660,150,60),(870,630,245,90)])
def test_fresh_complete_recommendation_page_returns_once_and_missing_tab_never_navigates(native,masked):
    page=actual('oct04_shop_recommendation.png');home=actual('oct04_shop_recovery_home.png')
    if masked:
        x,y,w,h=masked;page[y:y+h,x:x+w]=0
    s=SimpleNamespace(calls=[],deadline=None,clock=0.)
    s.ready=lambda *a:None;s.capture=lambda:home if s.calls else page
    def click(x,y):
        assert x<125 and y<100
        s.calls.append((x,y));return True
    s.click=click
    def pause():s.clock+=.4
    def check(reco):
        f=GameplayFlow(s,reco,pause=pause,now=lambda:s.clock)
        assert f.starts==f.completed==0
        if masked:
            with pytest.raises(FlowStopped):f.home('arena')
        else:f.home('arena');assert f.hit('home')
        assert f.starts==f.completed==0
    in_native_context(native,page,check)
    assert len(s.calls)==int(masked is None) and s.deadline is None
