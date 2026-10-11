"""Mandatory next-tier actual frames and source/row/reward masks; no input."""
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
 'd2b2b5209bd846728397d262ddeb468a-6430ac5a9efb4750b4e04697fa7bc994.png':'ca927304f1f490b11dfa470d175ca2ec3cd6a4c14b37015a21343a675b85c3b3',
 'r206_arena_watch_0711_00.png':'3379f997bbd7aeb2788b83f793b01528ec7dd467b9443ccd44761a9750045449',
 'ab9bb279c2bc49ada8d1d22d448dfedb-f6caeba69d4d445f8bb9d0393830f52d.png':'8a825eb276b10819df2eb0296d1160d3d71fcbd5f494268a96415ac2191f30f5',
 'arena-8bb74a63676c410c93f173609e8ace96.png':'a4aa6a1ffb1535e532d10c3b8ec51a3e5d2df8b7d5a774cc32ae2df3557a8206'}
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
def test_actual_next_tiers_have_complete_in_progress_identity(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
            ('coins',3489,4000,'in_progress'),('score',12103130,20000000,'in_progress'),('boss',4,6,'in_progress')]
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['score_tier2000_amount','weapon_tier16_icon','weapon_tier16_bright',
    'boss_tier6_amount','monsters_tier1500_icon','monsters_tier1500_bright',
    'score_title','score_goal','score_value','boss_title','boss_goal','boss_value','arena_quiz','arena_shop','title'])
def test_masked_next_tier_identity_cannot_authorize_rows(native,graph,leaf):
    im=image(POSITIVE[0]).copy();x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi']
    im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',list(FILES)[2:])
def test_old_tier_and_owned_reward_do_not_supply_new_state(native,name):
    im=image(name)
    def check(reco):
        for leaf in ('score_tier2000_active','boss_tier6_active'):
            assert not reco('玩法_arena_daily_'+leaf,im).hit
    in_native_context(native,im,check)
