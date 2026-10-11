"""Stable recorded squad question; no truncated key or guessed option."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native,frame,in_native_context
from test_quiz_recorded import callback_context
ROOT=Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('masked',[None,'question_tail','correct_option'])
def test_current_squad_question_needs_full_question_and_exact_ten_option(native,masked):
    im=frame('oct03_r154_quiz_squad_stable.png').copy()
    if masked=='question_tail':im[200:248,450:910]=0
    if masked=='correct_option':im[500:560,820:1010]=0
    def check(reco):
        context=callback_context(reco)
        answer=make_recognition(ROOT/'vendor/mr3a')
        if masked:
            with pytest.raises(ValueError):answer.analyze(context,SimpleNamespace(image=im))
            assert not answer.answered_rounds
        else:
            result=answer.analyze(context,SimpleNamespace(image=im))
            x,y,w,h=result.box
            assert 820<=x<1010 and 500<=y<560 and w>0 and h>0
            assert answer.answered_rounds=={1}
    in_native_context(native,im,check)
