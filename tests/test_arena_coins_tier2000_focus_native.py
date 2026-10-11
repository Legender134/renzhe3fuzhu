"""Mandatory Android captures and fixed-glyph negative proofs; no game input."""
from pathlib import Path
import hashlib
import cv2,numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context
from test_arena_coins_tier2000_native import flow,image as old_image,AFTER,REWARD
ROOT=Path(__file__).resolve().parents[1]
FILES={
 '79ee3e00a94c4578af35dcca60450945-d36be44e0d6c416eb2db8a32b1b86a35.png':'ca86b9af01782cf9f358818b50d8896465c1a394d20d5bf14b720041751f46e7',
 '67ab3810d10a4713bb66755d87e07d97-52ca844a86d54105ad4c90d3993c3d38.png':'9ac5f472f1f9b55c3387f6614d651c0c1adb877a7e4f05674e1ab61680bf08ca'}
def image(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),p
    raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==FILES[name]
    im=cv2.imdecode(np.frombuffer(raw,np.uint8),1);assert im.shape==(720,1280,3)
    return im

@pytest.mark.parametrize('name',list(FILES))
def test_actual_android_default_detection_rejects_but_full_focused_row_passes(native,name):
    im=image(name)
    def check(reco):
        assert not reco('玩法_arena_daily_coins_tier2000_amount',im).hit
        d=reco('玩法_arena_daily_coins_tier2000_amount_focused',im)
        assert d.hit and d.raw_detail['best']['score']>=.8
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['current'],r['target'],r['state']) for r in rows]==[
            (2000,2000,'tier_claimable'),(9738306,10000000,'in_progress'),(2,2,'tier_claimable')]
        assert not f.evidence
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['coins_tier2000_amount_focused','coins_tier2500_full_bar',
 'coins_title','coins_goal','coins_value','score_goal','score_value','boss_goal','boss_value'])
def test_synthetic_missing_any_original_full_field_refuses(native,graph,leaf):
    im=image(next(iter(FILES))).copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
        assert not f.evidence
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',[AFTER,REWARD,'c8509311028740fdbf3c24abe57aec7e-3fc45172450f46088bf1206713f58b48.png'])
def test_actual_partial_and_wrong_quantity_cannot_prove_full_2000(native,name):
    im=old_image(name)
    in_native_context(native,im,lambda reco: assert_negative(reco,im))
def assert_negative(reco,im):
    assert not reco('玩法_arena_daily_coins_tier2000_claimable_focused',im).hit

def test_exact_focused_contract_does_not_change_old_amount(graph):
    assert graph['玩法_arena_daily_coins_tier2000_amount']['recognition']['param']==dict(
        roi=[1170,244,72,23],expected=[r'^[xX×]\s*27$'],threshold=.8)
    assert graph['玩法_arena_daily_coins_tier2000_amount_focused']['recognition']['param']==dict(
        roi=[1178,243,38,22],expected=[r'^[xX×]\s*27$'],threshold=.8,only_rec=True)
