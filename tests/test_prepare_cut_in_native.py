"""Mandatory recorded preparation negatives plus exact-template positives."""
from pathlib import Path
import cv2,numpy as np,pytest
from test_gameplay_visuals import native,in_native_context,REPO


def actual(name):
    p=REPO/'.local/expanded-gameplay-20260907'/name
    assert p.is_file(),'mandatory preparation image missing: '+name
    im=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    assert im is not None
    return cv2.resize(im,(1280,720),interpolation=cv2.INTER_AREA)


@pytest.mark.parametrize('name',['prepare_live.png','prepare_live2.png'])
def test_recorded_preparation_false_matches_original(native,name):
    im=actual(name)
    def check(reco):
        assert reco('玩法_cut_in',im).hit is False
        assert reco('玩法_narrow_cut_in',im).hit is False
    in_native_context(native,im,check)


@pytest.mark.parametrize('name',['极刃血影大招狂刃.png','极刃血影大招轮斩.png'])
def test_exact_fixed_template_positive_preserves_full_predicate(native,name):
    im=actual('prepare_live.png')
    p=REPO/'vendor/mr3a/resource/image'/name
    template=cv2.imdecode(np.frombuffer(p.read_bytes(),np.uint8),1)
    h,w=template.shape[:2];im[300:300+h,50:50+w]=template
    def check(reco):
        assert reco('玩法_cut_in',im).hit is True
        assert reco('玩法_narrow_cut_in',im).hit is True
    in_native_context(native,im,check)
