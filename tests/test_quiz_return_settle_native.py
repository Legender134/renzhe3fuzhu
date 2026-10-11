"""Mandatory actual Oct8 pixels; host replay is not device navigation proof."""
import hashlib
from pathlib import Path
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context
from ninja_daily.quiz_weekly import QuizWeeklyFlow
from ninja_daily.visual_flow import FlowStopped

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'e832afb4e2b54c41be65be920d16567a-6bf450c21da5493e85a1078d639eec97.png':('eeee502dc17894ff5eb8eeb79d4cafaa45d5371bcf48b7375a4af6f30b38a4c8',False),
 'quiz_manual_duel_home_timing_oct08_0.png':('f6ab00dfbdff1c7509707ec75d5fcf23a1adfd354d3e208b88f1158c88635b1d',False),
 'quiz_manual_duel_home_timing_oct08_1.png':('7e5cf09b8d7de2b806392bdc020c9f14a49945737f27d71e15ae263877bfaa52',True)}

def actual(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),p
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name][0]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1);assert im is not None
    return cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',FILES)
def test_original_full_home_predicate_stays_strict(native,name):
    im=actual(name)
    def check(r):assert r('玩法_home',im).hit is FILES[name][1]
    in_native_context(native,im,check)

def test_actual_partial_home_after_settle_still_fails_with_zero_input(native):
    im=actual(next(iter(FILES)))
    class Session:
        def __init__(self):self.clock=0
        def ready(self,*a):pass
        def capture(self):return im.copy()
        def click(self,*a):raise AssertionError('read only')
        def pause(self):self.clock+=.4
    s=Session()
    def check(r):
        f=QuizWeeklyFlow(s,r,pause=s.pause,now=lambda:s.clock)
        with pytest.raises(FlowStopped,match='未知页面'):f.wait_return_home()
        assert not f.evidence and not f.attempted
    in_native_context(native,im,check)

def test_actual_clean_home_only_readonly_settle_can_finish(native):
    im=actual('quiz_manual_duel_home_timing_oct08_1.png')
    class Session:
        def __init__(self):self.clock=0
        def ready(self,*a):pass
        def capture(self):return im.copy()
        def click(self,*a):raise AssertionError('read only')
        def pause(self):self.clock+=.4
    s=Session()
    def check(r):
        f=QuizWeeklyFlow(s,r,pause=s.pause,now=lambda:s.clock)
        f.wait_return_home()
        assert not f.evidence and not f.attempted
    in_native_context(native,im,check)
