"""Mandatory actual r215 pending reward: original OCR, no Android gestures."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import cv2
import numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import GuardedVisualFlow, FlowStopped
from test_arena_daily_hammer_native import native, base_native, graph
from test_arena_daily_native import graph as daily_graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES=['0d13020d02904d4d81a5a449bd815a1e-'+part+'.png' for part in
       ('cae92774ee2a45f9bc2efda9448b5d4c','d121ab33f9d94fa8a7816168adf811d8')]
SHA='166fdd2df3583b623278b9f26a7849f709f1cc11641209c612f255bb8a4911ec'

def image(name):
    raw=(ROOT/'.local/expanded-gameplay-20260907'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==SHA
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    assert im.shape==(720,1280,3)
    return im


@pytest.mark.parametrize('name',FILES)
def test_actual_42_keeps_original_reward_and_proves_two_shared_negatives(native,name):
    im=image(name)
    def check(reco):
        calls=[]
        def recognize(node,frame):calls.append(node);return reco(node,frame)
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),
                           recognize,now=lambda:0.)
        f.capture()
        assert daily._reward(f)==[dict(name='铁锤',quantity=42)]
        for alternative in ('reward_reverse_coins_name','reward_reverse_hammer_name'):
            assert '玩法_arena_daily_'+alternative not in calls
            assert reco('玩法_arena_daily_'+alternative,im).hit is False
        assert not f.frame_consumed
    in_native_context(native,im,check)


@pytest.mark.parametrize('masked',['reward_single_name','reward_single_quantity','confirm',
                                  'reward_title','title','arena_shop','arena_quiz'])
def test_actual_required_fields_still_stop(native,graph,masked):
    im=image(FILES[0]).copy()
    x,y,w,h=graph['玩法_arena_daily_'+masked]['recognition']['param']['roi']
    im[y:y+h,x:x+w]=0
    def check(reco):
        f=GuardedVisualFlow(SimpleNamespace(capture=lambda:im,ready=lambda *a:None),
                           reco,now=lambda:0.)
        f.capture()
        with pytest.raises((FlowStopped,RuntimeError)):daily._reward(f)
    in_native_context(native,im,check)
