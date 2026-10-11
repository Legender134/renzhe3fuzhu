"""Mandatory actual early and settled family camera frames, read-only native."""
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np,pytest
from test_family_blessing_native import native,base_native
from test_gameplay_visuals import in_native_context
from ninja_daily.family_blessing import FamilyBlessingFlow
from ninja_daily.visual_flow import FlowStopped

def actual(name):
    p=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),'mandatory family camera evidence missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

def test_actual_camera_zoom_waits_for_complete_wheel_then_rechecks_new_frame(native):
    early=actual('oct04_family_wheel_early.png');stable=actual('oct04_family_wheel_stable.png')
    def check(reco):
        assert not reco('玩法_family_home',early).hit
        assert reco('玩法_family_home',stable).hit
        assert not reco('玩法_family_blessing_wheel',early).hit
        assert reco('玩法_family_blessing_wheel',stable).hit
        frames=iter((early,stable,stable,stable));calls=[]
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(frames),click=lambda *a:calls.append(a) or True)
        f=FamilyBlessingFlow(s,reco,pause=lambda:None)
        f.wait_page=lambda name,allowed:None
        f.enter_wheel()
        assert len(calls)==1 and not f.attempted
    in_native_context(native,early,check)

def test_actual_permanent_camera_zoom_never_clicks(native):
    early=actual('oct04_family_wheel_early.png')
    def check(reco):
        clock=[0.];calls=[]
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:early,click=lambda *a:calls.append(a))
        f=FamilyBlessingFlow(s,reco,pause=lambda:clock.__setitem__(0,clock[0]+.4),now=lambda:clock[0])
        with pytest.raises(FlowStopped):f.enter_wheel()
        assert not calls and not f.attempted and clock[0]<=6.4
    in_native_context(native,early,check)

@pytest.mark.parametrize('roi',[(1130,677,150,43),(1030,677,103,33)])
def test_missing_complete_family_label_during_wheel_wait_never_clicks(native,roi):
    image=actual('oct04_family_wheel_stable.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    def check(reco):
        assert not reco('玩法_family_home',image).hit
        calls=[]
        s=SimpleNamespace(ready=lambda *a:None,capture=lambda:image,click=lambda *a:calls.append(a))
        f=FamilyBlessingFlow(s,reco,pause=lambda:None)
        with pytest.raises(FlowStopped):f.enter_wheel()
        assert not calls and not f.attempted
    in_native_context(native,image,check)
