from types import SimpleNamespace
import pytest
from ninja_daily.resource_actions import ResourceFlow


def flow(frames):
    pending=iter(frames);calls=[]
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:next(pending),
                      click=lambda *p:calls.append(p) or True,block_gestures=lambda *a:None)
    def reco(n,im):
        hit=n=='预算_'+im or n=='预算_spirit_back' and im=='spirit'
        return SimpleNamespace(hit=hit,box=[20,20,10,10] if hit else None)
    return ResourceFlow(s,None,reco,pause=lambda:None),calls


@pytest.mark.parametrize('name',['house_back','village_back','hall_back','spirit_back'])
def test_arrived_home_between_scan_and_fresh_capture_never_backs_again(name):
    f,calls=flow(['home']);f._navigate(name)
    assert calls==[]


def test_house_arrival_between_scan_and_capture_does_not_click_or_spend():
    f,calls=flow(['house_page']);f._navigate('enter_house')
    assert calls==[] and not f.evidence


def test_return_scan_departing_frame_then_new_home_completes_without_duplicate_input():
    f,calls=flow(['spirit','home','home']);f._return_home()
    assert calls==[]


def test_last_allowed_return_click_gets_an_arrival_capture():
    f,calls=flow(['spirit']*6+['home']);f._return_home()
    assert len(calls)==3


def test_last_arrival_capture_does_not_allow_a_fourth_navigation_click():
    f,calls=flow(['spirit']*7)
    with pytest.raises(RuntimeError,match='未能确认返回主页'):f._return_home()
    assert len(calls)==3


def test_departure_animation_after_acknowledged_back_is_only_read_until_home():
    f,calls=flow(['spirit','spirit','unknown','home']);f._return_home()
    assert len(calls)==1


def test_unrecognized_return_frames_are_bounded_and_never_clicked():
    f,calls=flow(['unknown']*4)
    with pytest.raises(RuntimeError,match='未能确认返回主页'):f._return_home()
    assert calls==[]


@pytest.mark.parametrize('name,image',[('spirit_back','unknown'),('enter_spirit','home'),('village_receipt','home')])
def test_unrecognized_or_nonreturn_navigation_still_stops(name,image):
    f,calls=flow([image])
    with pytest.raises(RuntimeError,match='资源入口画面已变化'):f._navigate(name)
    assert calls==[]
