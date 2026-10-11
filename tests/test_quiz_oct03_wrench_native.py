"""Mandatory actual question5 replay, including erased question and option."""
from pathlib import Path
from types import SimpleNamespace
import pytest
from ninja_daily.quiz import make_recognition
from test_gameplay_visuals import native, frame, in_native_context
from test_quiz_recorded import callback_context
ROOT = Path(__file__).resolve().parents[1]

@pytest.mark.parametrize('masked', [None, 'question', 'answer'])
def test_actual_wrench_question_exact_answer_native(native, masked):
    name = 'oct03_wrench_question5.png'
    assert (ROOT/'.local/expanded-gameplay-20260907'/name).is_file()
    image = frame(name).copy()
    if masked == 'question': image[150:225, 450:1000] = 255
    if masked == 'answer': image[335:405, 650:1180] = 255
    def check(reco):
        answer = make_recognition(ROOT/'vendor/mr3a')
        context = callback_context(reco)
        if masked:
            with pytest.raises(ValueError): answer.analyze(context, SimpleNamespace(image=image))
            assert not answer.answered_rounds
        else:
            result = answer.analyze(context, SimpleNamespace(image=image))
            x, y, w, h = result.box
            assert 650 <= x < 1180 and 335 <= y < 405 and w > 0 and h > 0
            assert answer.answered_rounds == {5}
    in_native_context(native, image, check)
