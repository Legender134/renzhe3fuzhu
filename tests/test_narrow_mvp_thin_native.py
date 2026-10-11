"""Mandatory current MVP frames; no control permission from the badge alone."""
from pathlib import Path
import cv2
import numpy as np
import pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import in_native_context

ROOT=Path(__file__).resolve().parents[1]

def current(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/name
    assert path.exists(), 'mandatory recorded MVP frame missing: '+name
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)

@pytest.mark.parametrize('name',['oct04_narrow_mvp_boss.png','oct04_narrow_mvp_cutin.png'])
def test_current_tiny_strip_keeps_full_identity_and_bilateral_score_proofs(native,graph,name):
    image=current(name)
    def check(reco):
        if name.endswith('cutin.png'):
            assert not reco('玩法_narrow_left_bar_short',image).hit
        assert reco('玩法_narrow_left_mvp_thin',image).hit
        assert reco('玩法_narrow_scoreboard',image).hit
        for leaf in ('narrow_left_bar_thin','narrow_mvp_text','narrow_right_bar',
                     'narrow_left_score_full','narrow_right_score'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            if leaf in ('narrow_left_bar_thin','narrow_mvp_text'):
                assert not reco('玩法_narrow_left_mvp_thin',masked).hit,leaf
            else:
                assert not reco('玩法_narrow_scoreboard',masked).hit,leaf
    in_native_context(native,image,check)

def test_current_full_controls_required_and_cutin_remains_readonly(native,graph):
    boss=current('oct04_narrow_mvp_boss.png');cutin=current('oct04_narrow_mvp_cutin.png')
    def check(reco):
        assert reco('玩法_narrow_runner_hud',boss).hit
        assert not reco('玩法_narrow_hud',cutin).hit
        for leaf in ('jump_white','flip_stem'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=boss.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_runner_hud',masked).hit,leaf
    in_native_context(native,boss,check)

def test_result_screen_cannot_be_mvp_identity_or_hud(native):
    image=current('oct04_narrow_passive_defeat.png')
    def check(reco):
        assert not reco('玩法_narrow_left_mvp_thin',image).hit
        assert not reco('玩法_narrow_hud',image).hit
    in_native_context(native,image,check)
