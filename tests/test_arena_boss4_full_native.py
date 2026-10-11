"""Mandatory actual BOSS 4/4 and explicit identity masks; no device input."""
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
 'ab9bb279c2bc49ada8d1d22d448dfedb-f6caeba69d4d445f8bb9d0393830f52d.png':'8a825eb276b10819df2eb0296d1160d3d71fcbd5f494268a96415ac2191f30f5',
 'ab9bb279c2bc49ada8d1d22d448dfedb-8ce2e311c4744e0e999de403469a8ea6.png':'97cd291cf608fcf7e3d9c5d790b8d7912f86edf16ec9bb67a90f1d98bba91503',
 'ab9bb279c2bc49ada8d1d22d448dfedb-3264acfa4f7a46709f6ebf0a3dffa8c0.png':'09473275ece447381cc6da8b7b8864b6d5c6ba8ae9b77af0926f50f81e0cbf7a',
 'r198_postclaim_4000_0512_00.png':'49e6a687b38a479d1756e617225a65969992ced9855365fa2a1978f1bdd3cd49',
 'arena-63309763f152496f953f626a8f5f2f13.png':'fc5a7c57297dbff5527df9adcfc3d5f4b889c7b63e0512f166e302230d79be5f',
 '688c9f5580e34a8c8997fdc824054b15-31da1ef01a2746bfb1c1084220c6adb3.png':'d09b36fcd5f0892db80168bd0feec92a1c8416b559f9708eb085065a5e15cb26'}
POSITIVE=list(FILES)[:3]

def image(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    return im if im.shape==(720,1280,3) else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

def flow(reco,im):
    s=SimpleNamespace(ready=lambda *a:None,capture=lambda:im,click=lambda *a:pytest.fail('read only'))
    return GuardedVisualFlow(s,reco,now=lambda:0.,pause=lambda:None)

@pytest.mark.parametrize('name',POSITIVE)
def test_actual_complete_rows_reject_old_strip_dependency(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
          ('coins',3489,4000,'in_progress'),('score',10000000,10000000,'tier_claimable'),
          ('boss',4,4,'tier_claimable')]
        assert reco('玩法_arena_daily_boss_tier4_claimable',im).hit is True
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['monsters_tier1500_icon','boss_tier4_amount','monsters_tier1500_full_bar',
    'boss_title','boss_goal','boss_value','coins_goal','coins_value','score_goal','score_value'])
def test_masked_complete_identity_never_authorizes_rows(native,graph,leaf):
    im=image(POSITIVE[2]).copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',list(FILES)[3:])
def test_actual_partial_old_tier_and_reward_are_not_full_boss4(native,name):
    im=image(name)
    in_native_context(native,im,lambda reco: assert_false(reco('玩法_arena_daily_boss_tier4_claimable',im).hit))

def assert_false(value): assert value is False
