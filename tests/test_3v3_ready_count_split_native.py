"""Recorded fraction recognition and fresh guarded preparation; fake input only."""
from pathlib import Path
from types import SimpleNamespace
import time
import cv2
import numpy as np
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]

def current():
    path=ROOT/'.local/expanded-gameplay-20260907/oct04_3v3_ready_count.png'
    assert path.exists(), 'mandatory actual preparation frame missing'
    image=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)
    assert image.shape==(720,1280,3)
    return image

def test_recorded_count_needs_digits_separator_title_and_full_button(native,graph):
    image=current()
    def check(reco):
        assert not reco('玩法_3v3_ready_count',image).hit
        assert reco('玩法_3v3_ready_count_split',image).hit
        assert reco('玩法_3v3_ready',image).hit
        for leaf in ('3v3_ready_count_left','3v3_ready_count_slash',
                     '3v3_ready_count_total','3v3_ready_title',
                     '3v3_prepare_gold','3v3_prepare_text'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_prepare',masked).hit,leaf
        one=image.copy();one[462:494,630:652]=0
        cv2.putText(one,'1',(633,490),cv2.FONT_HERSHEY_SIMPLEX,.9,
                    (255,255,255),2,cv2.LINE_AA)
        assert not reco('玩法_3v3_ready_count_proof',one).hit
    in_native_context(native,image,check)

def test_split_count_preserves_one_fresh_button_action(native):
    from ninja_daily.duel_modes import GameplayFlow
    from ninja_daily.callbacks import GuardedContext
    image=current();calls=[]
    def check(reco):
        session=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,
            deadline=time.monotonic()+20,click=lambda x,y:calls.append((x,y)) or True,
            block_gestures=lambda reason:pytest.fail(reason))
        context=GuardedContext(SimpleNamespace(run_recognition=reco),session)
        flow=GameplayFlow(session,context.run_recognition,pause=lambda:None)
        flow._three_v_three_queue_mode='beginner_public'
        flow.queue('3v3',20)
        assert not calls
        assert flow.act('3v3_prepare',priority_guard=(flow._three_v_three_safe,'safe'))
        assert calls==[(641,603)]
    in_native_context(native,image,check)

def test_blank_cannot_be_split_confirmation(native):
    image=current();blank=np.zeros_like(image)
    def check(reco):
        assert not reco('玩法_3v3_ready_count_proof',blank).hit
        assert not reco('玩法_3v3_prepare',blank).hit
    in_native_context(native,image,check)
