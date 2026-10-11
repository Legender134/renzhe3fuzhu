"""Read-only recorded question tests; no native action or real device."""
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
import time

import pytest

from test_gameplay_visuals import frame, in_native_context, native

ROOT = Path(__file__).resolve().parents[1]


def callback_context(reco):
    import sys
    sys.path.insert(0, str(ROOT / 'scripts'))
    from prepare_vendor import free_graphs
    graph = free_graphs(ROOT / '.local/research/MR3A-e0c17b978aa350da823721f7cbdc8b0b65620d46')['老板娘问答']
    class Context:
        def __init__(self): self.calls = []
        def run_recognition(self, name, image, override=None):
            nodes = deepcopy(graph)
            for key, value in (override or {}).items():
                nodes[key]['recognition']['param'].update(value['recognition']['param'])
            result = reco(name, image, nodes)
            self.calls.append((name, image, result))
            return result
    return Context()


def test_native_recorded_question5_full_callback_rechecks_then_selects_exact_c(native):
    from ninja_daily.quiz import make_recognition
    image = frame('goal_free9_quiz_current.png')
    def check(reco):
        context = callback_context(reco)
        answer = make_recognition(ROOT / 'vendor/mr3a')
        started = time.monotonic()
        result = answer.analyze(context, SimpleNamespace(image=image))
        elapsed = time.monotonic() - started
        assert list(result.box) == [828, 509, 165, 39]
        assert [c[0] for c in context.calls] == ['离线问答题目OCR', '离线问答孤立问号OCR', '离线问答选项OCR']
        assert all(c[1] is image for c in context.calls)
        checked = context.calls[1][2].all_results
        assert len(checked) == 1 and checked[0].text == '?' and checked[0].score >= .8
        assert elapsed < 1.7
        assert answer.answered_rounds == {5}
        print('recorded quiz callback seconds', round(elapsed, 6), 'question mark score', checked[0].score)
    in_native_context(native, image, check)


def test_native_recorded_question9_1v1_recovers_exact_c_but_never_infers_edited_punctuation(native):
    import cv2
    from ninja_daily.quiz import make_recognition, normalize
    image = frame('goal_daily_sep9_progress_0739.png')
    def check(reco):
        context = callback_context(reco)
        answer = make_recognition(ROOT / 'vendor/mr3a')
        result = answer.analyze(context, SimpleNamespace(image=image))
        assert [c[0] for c in context.calls] == [
            '离线问答题目OCR', '离线问答孤立问号OCR', '离线问答选项OCR']
        question = context.calls[0][2].all_results
        assert len(question) == 2
        head, tail = sorted(question, key=lambda v: (v.box[1] // 12, v.box[0]))
        assert head.text == '第9/10问:关于1V1切磋，哪一种说法是【正确】的'
        assert head.score >= .8 and 400 <= head.box[0] and 80 <= head.box[1]
        assert head.box[0] + head.box[2] <= 1240 and head.box[1] + head.box[3] <= 300
        assert tail.text == '~' and tail.score < .8 and list(tail.box) == [454, 209, 20, 31]
        checked = context.calls[1][2].all_results
        assert len(checked) == 1 and checked[0].text == '?' and checked[0].score >= .8
        options = context.calls[2][2].all_results
        option_c = [v for v in options if normalize(v.text).endswith('任何时间都会开启')]
        assert len(option_c) == 1 and list(result.box) == list(option_c[0].box)
        assert answer.answered_rounds == {9}

        for replacement in (None, '5'):
            edited = image.copy()
            edited[205:244, 450:478] = 255
            if replacement:
                cv2.putText(edited, replacement, (454, 236), cv2.FONT_HERSHEY_SIMPLEX,
                            .9, (0, 0, 0), 2, cv2.LINE_AA)
            rejected = make_recognition(ROOT / 'vendor/mr3a')
            with pytest.raises(ValueError):
                rejected.analyze(callback_context(reco), SimpleNamespace(image=edited))
            assert not rejected.answered_rounds
    in_native_context(native, image, check)


@pytest.mark.parametrize('defect', ['blank', 'missing_question_mark', 'digit', 'missing_answer', 'wrong_page'])
def test_native_question5_edited_or_wrong_frame_never_infers_an_answer(native, defect):
    import cv2
    from ninja_daily.quiz import make_recognition
    image = frame('goal_free9_quiz_current.png')
    if defect == 'blank': image[:] = 0
    elif defect in ('missing_question_mark', 'digit'):
        image[205:244, 450:478] = 255
        if defect == 'digit': cv2.putText(image, '5', (454, 236), cv2.FONT_HERSHEY_SIMPLEX, .9, (0, 0, 0), 2, cv2.LINE_AA)
    elif defect == 'missing_answer': image[500:554, 815:1005] = (220, 220, 220)
    else: image = frame('goal_black_frame_live2.png')
    def check(reco):
        context = callback_context(reco)
        answer = make_recognition(ROOT / 'vendor/mr3a')
        with pytest.raises(ValueError):
            answer.analyze(context, SimpleNamespace(image=image))
        assert not answer.answered_rounds
        assert sum(c[0] == '离线问答孤立问号OCR' for c in context.calls) <= 1
    in_native_context(native, image, check)
