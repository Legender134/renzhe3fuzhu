"""Mandatory actual stopped 300-coin modal and independent missing leaves."""
from pathlib import Path
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native as base_native,in_native_context
from test_quiz_weekly_native import native

def actual(name):
    path=Path(__file__).resolve().parents[1]/'.local/expanded-gameplay-20260907'/name
    assert path.is_file(), 'mandatory current reward evidence missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',['oct04_quiz_300_save_failure.png','oct04_quiz_300_stable.png'])
def test_actual_300_dim_reward_has_complete_exclusive_proof(native,name):
    image=actual(name)
    def check(reco):
        assert reco('玩法_quiz_weekly_reward',image).hit
        assert reco('玩法_quiz_weekly_reward_confirm',image).hit
        assert not reco('离线问答奖励确认',image).hit
        for slot in range(3):assert not reco('玩法_quiz_weekly_claim_'+str(slot),image).hit
    in_native_context(native,image,check)

@pytest.mark.parametrize('roi',[(590,225,450,65),(350,65,580,150),(580,420,130,48),
                              (618,352,90,36),(533,604,211,79)])
def test_actual_300_missing_same_frame_component_never_confirms(native,roi):
    image=actual('oct04_quiz_300_save_failure.png');x,y,w,h=roi;image[y:y+h,x:x+w]=0
    assert not in_native_context(native,image,lambda r:r('玩法_quiz_weekly_reward_confirm',image).hit)
