"""Mandatory Q10 frame; complete negation and isolated '?' remain required."""
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native,in_native_context
from test_shop_wind_native import actual
from test_shop_flow import ROOT

@pytest.mark.parametrize('mask',[None,'negation','tail','answer'])
def test_actual_scarf_question_rechecks_same_mark_and_matches_only_visible_green(native,mask):
    image=actual('oct04_quiz_scarf.png')
    if mask=='negation':image[140:190,815:935]=255
    elif mask=='tail':image[200:250,445:485]=255
    elif mask=='answer':image[495:565,820:990]=255
    def check(reco):
        m=make_recognition(ROOT/'app/src/main/assets/mr3a')
        ctx=SimpleNamespace(run_recognition=reco)
        if mask:
            with pytest.raises(ValueError):m.analyze(ctx,SimpleNamespace(image=image))
            assert not m.answered_rounds
        else:
            result=m.analyze(ctx,SimpleNamespace(image=image));x,y,w,h=result.box
            assert 830<=x<=895 and 495<=y<=530 and 65<=w<=130 and 25<=h<=50
            assert m.answered_rounds=={10}
            assert m.analyze(ctx,SimpleNamespace(image=image)) is None
    in_native_context(native,image,check)
