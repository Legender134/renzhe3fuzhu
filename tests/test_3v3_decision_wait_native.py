"""Mandatory real initial decision frames; identity grants no input."""
from pathlib import Path
import cv2,numpy as np
import pytest
from test_gameplay_visuals import native,in_native_context

ROOT=Path(__file__).resolve().parents[1]


def current(name):
    path=ROOT/'.local/expanded-gameplay-20260907'/('oct04_r177_'+name+'.png')
    assert path.exists(), 'mandatory actual decision frame missing'
    image=cv2.imdecode(np.frombuffer(path.read_bytes(),np.uint8),1)
    return cv2.resize(image,(1280,720),interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize('name',['decision','decision_dim'])
def test_actual_complete_panel_is_readonly_and_not_hud(native,name):
    image=current(name)
    def check(reco):
        assert reco('玩法_3v3_decision_wait',image).hit
        assert reco('玩法_map_暗之狱',image).hit
        assert not reco('玩法_map_鸦之巢',image).hit
        assert not reco('玩法_3v3_hud',image).hit
        assert not reco('玩法_3v3_settlement',image).hit
        assert not reco('玩法_3v3_result_notice',image).hit
    in_native_context(native,image,check)


def test_every_identity_and_original_confidence_are_required(native):
    image=current('decision_dim')
    graph=native.resource.get_node_data('玩法_3v3_decision_wait')['recognition']['param']
    def check(reco):
        assert reco('玩法_3v3_decision_wait',image).hit
        for part in graph['all_of']:
            p=native.resource.get_node_data(part)['recognition']['param']
            assert p['threshold']==.8 and p['only_rec'] is True
            x,y,w,h=p['roi'];masked=image.copy();masked[y:y+h,x:x+w]=0
            assert not reco('玩法_3v3_decision_wait',masked).hit,part
        blank=np.zeros_like(image)
        blank[49:82,589:693]=image[49:82,589:693]
        assert not reco('玩法_3v3_decision_wait',blank).hit
        moved=image.copy();moved[146:186,814:914]=0
        moved[230:270,814:914]=image[146:186,814:914]
        assert not reco('玩法_3v3_decision_wait',moved).hit
    in_native_context(native,image,check)


@pytest.mark.parametrize('name',['runner','relay','countdown'])
def test_actual_other_pages_do_not_renew_decision_wait(native,name):
    image=current(name)
    in_native_context(native,image,lambda reco:assert_false(reco('玩法_3v3_decision_wait',image).hit))


def assert_false(value):
    assert value is False
