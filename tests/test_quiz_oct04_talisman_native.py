"""Mandatory current question9; erased fields cannot infer a choice."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native, frame, in_native_context
from test_quiz_recorded import callback_context
ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('mask', [None, 'question', 'answer'])
def test_actual_talisman_question9_requires_complete_fields(native, mask):
    name = 'oct04_talisman_question9.png'
    assert (ROOT/'.local/expanded-gameplay-20260907'/name).is_file()
    image = frame(name).copy()
    if mask == 'question': image[150:225,450:1000] = 255
    if mask == 'answer': image[410:485,650:1180] = 255
    def check(reco):
        answer = make_recognition(ROOT/'vendor/mr3a')
        context = callback_context(reco)
        if mask:
            with pytest.raises(ValueError): answer.analyze(context, SimpleNamespace(image=image))
            assert not answer.answered_rounds
        else:
            result = answer.analyze(context, SimpleNamespace(image=image))
            x,y,w,h = result.box
            assert 650 <= x < 1180 and 410 <= y < 485 and w > 0 and h > 0
            assert answer.answered_rounds == {9}
    in_native_context(native, image, check)
