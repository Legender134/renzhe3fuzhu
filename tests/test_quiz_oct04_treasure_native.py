"""Mandatory round-three frame, no device answer or truncated-question alias."""
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native,in_native_context
from test_shop_wind_native import actual
from test_shop_flow import ROOT

@pytest.mark.parametrize('masked',[False,True])
def test_real_complete_question_matches_and_missing_tail_stops(native,masked):
    image=actual('oct04_quiz_treasure.png')
    if masked:image[160:240,1040:1240]=0
    def check(r):
        matcher=make_recognition(ROOT/'app/src/main/assets/mr3a')
        context=SimpleNamespace(run_recognition=r);argv=SimpleNamespace(image=image)
        if masked:
            with pytest.raises(ValueError,match='无法唯一精确匹配'):matcher.analyze(context,argv)
        else:
            result=matcher.analyze(context,argv)
            x,y,w,h=result.box
            assert 810<=x<=850 and 340<=y<=365 and 150<=w<=190 and 25<=h<=50
            assert matcher.analyze(context,argv) is None  # no repeated round input
    in_native_context(native,image,check)
