"""Recorded fully covered blue strip requires the complete purple MVP badge."""
from pathlib import Path
from types import SimpleNamespace
import cv2,numpy as np,pytest
from test_narrow_result_visuals import native,base_native,graph
from test_gameplay_visuals import in_native_context
from ninja_daily.combat import BattleFlow
from ninja_daily.visual_flow import GuardedVisualFlow

ROOT=Path(__file__).resolve().parents[1]
def current():
    p=ROOT/'.local/expanded-gameplay-20260907/oct04_r172_narrow_live.png'
    assert p.exists(),'mandatory recorded fully covered MVP frame missing'
    return cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)

def test_actual_badge_requires_scores_and_controls_before_one_fresh_action(native,graph):
    image=current();calls=[]
    def check(reco):
        for old in ('narrow_left_bar','narrow_left_bar_short','narrow_left_bar_thin'):
            assert not reco('玩法_'+old,image).hit
        assert reco('玩法_narrow_left_mvp_badge',image).hit
        assert reco('玩法_narrow_runner_hud',image).hit
        for leaf in ('narrow_mvp_badge','narrow_mvp_text','narrow_right_bar',
                     'narrow_left_score_full','narrow_right_score','flip_stem','jump_white'):
            x,y,w,h=graph['玩法_'+leaf]['recognition']['param']['roi']
            masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_narrow_hud',masked).hit,leaf
        s=SimpleNamespace(capture=lambda:image,ready=lambda *a:None,
            click=lambda x,y:calls.append((x,y)) or True,block_gestures=lambda reason:pytest.fail(reason))
        f=GuardedVisualFlow(s,reco,pause=lambda:None);b=BattleFlow(f)
        def run(*a):
            f.capture();assert b.priority('narrow')=='combat'
            assert f._act_battle_frame('drop',f.frame_epoch,lambda:b.priority('narrow'))
        b._run=run;b.run('narrow');assert len(calls)==1
    in_native_context(native,image,check)

def test_mvp_word_without_entire_badge_cannot_authorize(native):
    image=current();image[38:57,17:71]=0
    def check(reco):
        assert reco('玩法_narrow_mvp_text',image).hit
        assert not reco('玩法_narrow_mvp_badge',image).hit
        assert not reco('玩法_narrow_hud',image).hit
    in_native_context(native,image,check)

def test_full_badge_alone_cannot_authorize_blank_page(native):
    image=np.zeros_like(current());image[5:57,17:71]=current()[5:57,17:71]
    def check(reco):
        assert reco('玩法_narrow_left_mvp_badge',image).hit
        assert not reco('玩法_narrow_hud',image).hit
    in_native_context(native,image,check)
