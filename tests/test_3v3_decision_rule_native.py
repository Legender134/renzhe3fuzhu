"""Mandatory actual full rule and spatial/identity negatives."""
from pathlib import Path
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context

ROOT=Path(__file__).resolve().parents[1]


def actual():
    path=ROOT/'.local/expanded-gameplay-20260907/oct04_r180_decision_no_relay.png'
    assert path.exists(),'mandatory actual no-relay decision frame missing'
    return cv2.resize(cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1),(1280,720),interpolation=cv2.INTER_AREA)


def test_full_actual_rule_with_original_broad_stop(native):
    image=actual()
    def check(reco):
        assert reco('玩法_3v3_decision_wait',image).hit
        assert reco('玩法_map_暗之狱',image).hit
        assert reco('玩法_3v3_decision_no_relay_effect',image).hit
        detail=reco('玩法_narrow_fast_revive',image)
        assert detail.hit and len(detail.filtered_results)==1
        value=detail.filtered_results[0];x,y,w,h=value.box
        assert value.text.startswith('接力禁止') and x>=759 and y>=195 and x+w<=1091 and y+h<=235
        assert not reco('玩法_3v3_hud',image).hit
    in_native_context(native,image,check)


def test_rule_fixed_roi_and_full_text_are_required(native):
    image=actual();x,y,w,h=[759,195,332,40]
    def check(reco):
        assert reco('玩法_3v3_decision_no_relay_effect',image).hit
        for cut in [(759,195,65,40),(827,195,88,40),(980,195,111,40)]:
            a,b,c,d=cut;masked=image.copy();masked[b:b+d,a:a+c]=0
            assert not reco('玩法_3v3_decision_no_relay_effect',masked).hit
        moved=image.copy();moved[y:y+h,x:x+w]=0
        moved[400:440,x:x+w]=image[y:y+h,x:x+w]
        assert not reco('玩法_3v3_decision_no_relay_effect',moved).hit
    in_native_context(native,image,check)


def test_second_stop_hit_outside_rule_is_not_metadata(native):
    image=actual()
    # Repeat the real stop text elsewhere inside the original broad scan.
    extra=image.copy();extra[400:440,400:732]=image[195:235,759:1091]
    def check(reco):
        assert reco('玩法_3v3_decision_wait',extra).hit
        assert reco('玩法_3v3_decision_no_relay_effect',extra).hit
        detail=reco('玩法_narrow_fast_revive',extra)
        assert detail.hit and len(detail.filtered_results)>=2
    in_native_context(native,extra,check)
