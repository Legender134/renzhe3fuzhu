"""Required actual round-nine split punctuation and intact semantic tail."""
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native,in_native_context
from test_shop_wind_native import actual
from test_shop_flow import ROOT

@pytest.mark.parametrize('masked',[False,True])
def test_actual_black_talent_question_rechecks_split_mark_and_matches_exact_b(native,masked):
    image=actual('oct04_quiz_black_talent.png')
    if masked:image[140:195,1035:1230]=0
    def check(r):
        matcher=make_recognition(ROOT/'app/src/main/assets/mr3a');ctx=SimpleNamespace(run_recognition=r)
        if masked:
            with pytest.raises(ValueError):matcher.analyze(ctx,SimpleNamespace(image=image))
        else:
            result=matcher.analyze(ctx,SimpleNamespace(image=image));x,y,w,h=result.box
            assert 810<=x<=850 and 415<=y<=450 and 150<=w<=185 and 25<=h<=50
            assert matcher.analyze(ctx,SimpleNamespace(image=image)) is None
    in_native_context(native,image,check)
