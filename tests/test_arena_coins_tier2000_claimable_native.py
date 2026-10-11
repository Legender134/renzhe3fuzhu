"""Mandatory actual full tier and actual negatives; no device input."""
from pathlib import Path
import hashlib
import cv2,numpy as np
import pytest
from ninja_daily import arena_daily as daily
from ninja_daily.visual_flow import FlowStopped
from test_arena_daily_native import native,base_native,graph
from test_gameplay_visuals import in_native_context
from test_arena_coins_tier2000_native import flow,image as prior_image,AFTER,REWARD

ROOT=Path(__file__).resolve().parents[1]
FILES={'67ab3810d10a4713bb66755d87e07d97-52ca844a86d54105ad4c90d3993c3d38.png': '9ac5f472f1f9b55c3387f6614d651c0c1adb877a7e4f05674e1ab61680bf08ca', 'r196_stopped_0411_00.png': '1dc806b24f9e1ae9f9e67e15495ebe361f33bf550e07ccdf3ea0fe1e6faa7e47', 'r197_full_tier_readonly_0420_00.png': 'c5f575da2da32533fea497bb3356a0878f9257a66abd2a350304cebd28155c26'}

def image(name):
    p=ROOT/'.local/expanded-gameplay-20260907'/name; assert p.is_file(),p
    data=p.read_bytes(); assert hashlib.sha256(data).hexdigest()==FILES[name]
    im=cv2.imdecode(np.frombuffer(data,np.uint8),1)
    assert im.shape in ((720,1280,3),(1440,2560,3))
    return im if im.shape[0]==720 else cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',[n for n in FILES if not n.startswith('67ab')])
def test_actual_full_27_boss2_and_score_remain_distinct(native,name):
    im=image(name)
    def check(reco):
        f=flow(reco,im);f.capture();rows=daily._rows(f)
        assert [(r['id'],r['current'],r['target'],r['state']) for r in rows]==[
            ('coins',2000,2000,'tier_claimable'),('score',9738306,10000000,'in_progress'),
            ('boss',2,2,'tier_claimable')]
        assert f.details['arena_daily_coins_tier2000_claimable'].hit
        assert not f.evidence
    in_native_context(native,im,check)

@pytest.mark.parametrize('leaf',['coins_tier2000_amount','coins_tier2500_full_bar','coins_title',
                               'coins_goal','coins_value','score_goal','score_value','boss_goal','boss_value'])
def test_synthetic_mask_of_complete_rows_refuses_claimable_read(native,graph,leaf):
    im=image('r196_stopped_0411_00.png').copy()
    x,y,w,h=graph['玩法_arena_daily_'+leaf]['recognition']['param']['roi'];im[y:y+h,x:x+w]=0
    def check(reco):
        f=flow(reco,im);f.capture()
        with pytest.raises(FlowStopped):daily._rows(f)
    in_native_context(native,im,check)

@pytest.mark.parametrize('name',[AFTER,REWARD,'c8509311028740fdbf3c24abe57aec7e-3fc45172450f46088bf1206713f58b48.png'])
def test_actual_partial_reward_and_old_tier_are_not_full_2000(native,name):
    im=prior_image(name)
    in_native_context(native,im,lambda reco: _negative(reco,im))

def _negative(reco,im):
    assert not reco('玩法_arena_daily_coins_tier2000_claimable',im).hit

def test_actual_animated_27_original_point8_rejects_but_complete_focus_proves_row(native):
    im=image('67ab3810d10a4713bb66755d87e07d97-52ca844a86d54105ad4c90d3993c3d38.png')
    def check(reco):
        assert not reco('玩法_arena_daily_coins_tier2000_amount',im).hit
        f=flow(reco,im);f.capture()
        assert daily._rows(f)[0]['state']=='tier_claimable'
        assert f.details['arena_daily_coins_tier2000_claimable_focused'].hit
        assert not f.evidence
    in_native_context(native,im,check)
