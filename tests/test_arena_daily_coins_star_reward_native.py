"""Mandatory actual coins/star reward, masked identities, and old layout regressions."""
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
 '951d3d8aa57247149b6e5ea6bae4e857-2c1907700eee48ea9e078b2aeb5d9f4a.png':'64adc3d130109203a5d3dd9c1b659fbfdbead720f43be1a64860926b68edfbf6',
 'r205_arena_watch_0647_00.png':'213669b50a107ae675d325f51150e41cb009f13ea5a5cbae957d8cde1e728e28',
 'arena-63309763f152496f953f626a8f5f2f13.png':'fc5a7c57297dbff5527df9adcfc3d5f4b889c7b63e0512f166e302230d79be5f',
 'arena-37b19b86c1934fd3a0755680e6d1633e.png':'d3fb1af7fe6d11f1e5d22425c6b4dd0f433d7070c0b435b6f9c43faffbc9a15f',
 'ab9bb279c2bc49ada8d1d22d448dfedb-f6caeba69d4d445f8bb9d0393830f52d.png':'8a825eb276b10819df2eb0296d1160d3d71fcbd5f494268a96415ac2191f30f5'}
ITEMS=[{'name':'忍币','quantity':10000},{'name':'竞技币','quantity':375}]

def image(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1)
    return im if im.shape==(720,1280,3) else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

def read(reco,im):
    s=SimpleNamespace(capture=lambda:im,ready=lambda *a:None,click=lambda *a:pytest.fail('read only'))
    f=GuardedVisualFlow(s,reco,now=lambda:0.);f.capture();return daily._reward(f)

@pytest.mark.parametrize('name',list(FILES)[:2])
def test_actual_pair_reuses_original_leaf_proofs(native,name):
    im=image(name)
    def check(reco):
        assert reco('玩法_arena_daily_reward_coins_star',im).hit is True
        assert read(reco,im)==ITEMS
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['reward_title','reward_coins_name','reward_coins_quantity',
    'reward_hammer_star_name','reward_hammer_star_quantity','arena_quiz','arena_shop','title','confirm'])
def test_actual_pair_missing_any_identity_stops(native,graph,leaf):
    im=image(next(iter(FILES))).copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        with pytest.raises(FlowStopped):read(reco,im)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name,items',[
    (list(FILES)[2],[{'name':'忍币','quantity':7500},{'name':'铁锤','quantity':27}]),
    (list(FILES)[3],[{'name':'铁锤','quantity':44},{'name':'竞技币','quantity':425}]),
    (list(FILES)[4],None)])
def test_actual_other_layouts_cannot_become_coin_star(native,name,items):
    im=image(name)
    def check(reco):
        assert reco('玩法_arena_daily_reward_coins_star',im).hit is False
        if items is None:
            with pytest.raises(FlowStopped):read(reco,im)
        else:assert read(reco,im)==items
    in_native_context(native,im,check)
