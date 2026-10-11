"""Mandatory actual 4000/4000 x42 and masked identity; no device input."""
from pathlib import Path
from types import SimpleNamespace
import hashlib
import cv2,numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import GuardedVisualFlow,FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]
FILES={
 'e3b90eb7586d435e90f09cc83abfbc94-de136bfaeddf427295ad8236ad26c9b5.png':'c3157df6ce4a5c2f92b9369a96ee078ab9f840f989c1ee63ce133d517376c7b6',
 'r211_arena_watch_1009_02.png':'47c46080293376e3b617e82a1768fdbe53159c1da1457f07ffe9146dd1e5f9b2',
 'r198_postclaim_4000_0512_00.png':'49e6a687b38a479d1756e617225a65969992ced9855365fa2a1978f1bdd3cd49',
 'r206_arena_watch_0711_00.png':'3379f997bbd7aeb2788b83f793b01528ec7dd467b9443ccd44761a9750045449',
 'arena-63309763f152496f953f626a8f5f2f13.png':'fc5a7c57297dbff5527df9adcfc3d5f4b889c7b63e0512f166e302230d79be5f'}
POSITIVE=list(FILES)[:2]

def image(name):
    raw=(ROOT/'.local/expanded-gameplay-20260907'/name).read_bytes()
    assert hashlib.sha256(raw).hexdigest()==FILES[name]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    return im if im.shape==(720,1280,3) else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

def flow(reco,im):
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,click=lambda *a:pytest.fail('read only'))
    return GuardedVisualFlow(s,reco,now=lambda:0.,pause=lambda:None)

@pytest.mark.parametrize('name',POSITIVE)
def test_actual_full_coins_keeps_exact_three_rows(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
            ('coins',4000,4000,'tier_claimable'),('score',15055675,20000000,'in_progress'),
            ('boss',5,6,'in_progress')]
        assert reco('玩法_arena_daily_coins_tier4000_claimable',im).hit is True
        assert not f.evidence
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['coins_tier4000_amount','coins_tier2500_full_bar',
    'coins_title','coins_goal','coins_value','score_goal','score_value','boss_goal','boss_value'])
def test_masked_identity_never_authorizes_full_rows(native,graph,leaf):
    im=image(POSITIVE[0]).copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',list(FILES)[2:])
def test_actual_partial_and_old_reward_reject_full_coins(native,name):
    im=image(name)
    def check(reco):assert reco('玩法_arena_daily_coins_tier4000_claimable',im).hit is False
    in_native_context(native,im,check)
